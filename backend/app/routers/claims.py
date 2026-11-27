"""Claims (docs/04 §2): intimation, documents, assessment (WF-07A), lodging, gate 8, settlement, and the claim's conversations."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from pydantic import BaseModel, Field

from app.core import ApiError, Forbidden, iso_now, ok
from app.services import claim_service, document_service, notification_service
from app.services.auth_service import current_user, require_role
from app.services.scope import is_broker, is_customer, is_underwriter
from app.store.json_store import get_store
from app.workflows import runner
from app.workflows.wf07_claim import ASSESS_STEPS
from app.workflows.wf08_payment import STEPS as PAY_STEPS

router = APIRouter(prefix="/api", tags=["claims"])
Rec = dict[str, Any]
broker_only = require_role("broker_admin")


class PrecheckBody(BaseModel):
    policyId: str
    incidentDate: str | None = None
    claimType: str
    estimatedLoss: int = 0


class IntimateBody(BaseModel):
    policyId: str
    incidentDate: str
    incidentTime: str | None = None
    incidentLocation: str
    description: str
    estimatedLoss: int = 0
    claimType: str
    registerNow: bool = True


class RequestDocsBody(BaseModel):
    items: list[str] = Field(default_factory=list)
    message: str | None = None


class AssessmentBody(BaseModel):
    assessorName: str | None = None
    assessedAmount: int | None = None
    notes: str | None = None
    salvage: int | None = None


class LodgeBody(BaseModel):
    recommendation: str = "settle"
    comment: str | None = None


class DecisionBody(BaseModel):
    decision: str
    comment: str | None = None


class ModifyBody(BaseModel):
    changes: list[dict[str, Any]] = Field(default_factory=list)


class SettleBody(BaseModel):
    method: str = "bank_transfer"
    methodDetail: dict[str, Any] = Field(default_factory=dict)


class MessageBody(BaseModel):
    body: str
    channel: str = "customer"
    kind: str | None = None


def _steps(defs: list[Rec]) -> list[Rec]:
    return [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in defs]


@router.get("/claims")
async def list_claims(status: str | None = Query(None), user: Rec = Depends(current_user)) -> Rec:
    return ok(await claim_service.list_claims(user, status))


@router.post("/claims/precheck")
async def precheck(body: PrecheckBody, user: Rec = Depends(current_user)) -> Rec:
    return ok(await claim_service.precheck(user, body.policyId, body.incidentDate, body.claimType, body.estimatedLoss))


@router.post("/claims")
async def intimate(body: IntimateBody, user: Rec = Depends(current_user)) -> Rec:
    return ok(await claim_service.intimate(user, body.model_dump()))


@router.post("/claims/{claim_id}/register")
async def register(claim_id: str, user: Rec = Depends(current_user)) -> Rec:
    return ok(await claim_service.register(user, claim_id))


@router.get("/claims/{claim_id}")
async def get_claim(claim_id: str, user: Rec = Depends(current_user)) -> Rec:
    return ok(await claim_service.get_claim(user, claim_id))


@router.post("/claims/{claim_id}/documents")
async def upload(claim_id: str, key: str | None = Form(None), files: list[UploadFile] = File(...), user: Rec = Depends(current_user)) -> Rec:
    await claim_service.scoped_claim(user, claim_id)
    saved: list[Rec] = []
    rejected: list[Rec] = []
    for f in files:
        try:
            saved.append(await document_service.save_upload(f, user=user, claim_id=claim_id))
        except ApiError as e:
            rejected.append({"filename": document_service.display_name(f.filename), "code": e.code, "message": e.message})
    if not saved and rejected:
        raise ApiError(rejected[0]["code"], rejected[0]["message"], 422)
    view = await claim_service.add_documents(user, claim_id, saved, key)
    return ok({"claim": view, "rejected": rejected})


@router.post("/claims/{claim_id}/request-documents")
async def request_documents(claim_id: str, body: RequestDocsBody, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await claim_service.request_documents(user, claim_id, body.items, body.message))


@router.post("/claims/{claim_id}/assess")
async def assess(claim_id: str, user: Rec = Depends(broker_only)) -> Rec:
    claim = await claim_service.scoped_claim(user, claim_id)
    if claim["status"] != "under_assessment":
        raise ApiError("NOT_READY", "A claim is assessed once every required document is in.", 409)
    missing = claim_service.missing_required(claim.get("requiredDocuments", []))
    if missing:
        raise ApiError("DOCUMENTS_MISSING", "Still missing: " + ", ".join(m["label"] for m in missing) + ". Request them first.", 409)
    n = len([r for r in await get_store().read("workflow_runs") if r["entityId"] == claim_id and r["workflowId"] == "WF-07A"])
    run = await runner.start("WF-07A", entity_type="claim", entity_id=claim_id, payload={"claimId": claim_id}, user_id=user["id"],
                             idempotency_key=f"{claim_id}:assess:{n}")
    async with get_store().transaction(["claims"]) as tx:
        tx.update("claims", claim_id, {"lastAssessRunId": run["id"]})
    return ok({"requestId": run["id"], "correlationId": run["correlationId"], "workflowId": "WF-07A", "steps": _steps(ASSESS_STEPS)})


@router.patch("/claims/{claim_id}/assessment")
async def edit_assessment(claim_id: str, body: AssessmentBody, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await claim_service.edit_assessment(user, claim_id, body.model_dump(exclude_none=True)))


@router.post("/claims/{claim_id}/lodge")
async def lodge(claim_id: str, body: LodgeBody, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await claim_service.lodge(user, claim_id, body.recommendation, body.comment))


@router.post("/claims/{claim_id}/gates/8/decision")
async def decide(claim_id: str, body: DecisionBody, user: Rec = Depends(require_role("underwriter"))) -> Rec:
    await claim_service.decide(user, claim_id, body.decision, body.comment)
    view = await claim_service.get_claim(user, claim_id)
    return ok({"decision": body.decision, "stage": 8, "claim": view, "gates": None})


@router.post("/claims/{claim_id}/gates/8/modify")
async def modify(claim_id: str, body: ModifyBody, user: Rec = Depends(require_role("underwriter"))) -> Rec:
    return ok(await claim_service.modify_settlement(user, claim_id, body.changes))


@router.post("/claims/{claim_id}/settle")
async def settle(claim_id: str, body: SettleBody, user: Rec = Depends(broker_only)) -> Rec:
    r = await claim_service.start_settlement(user, claim_id, body.method, body.methodDetail)
    return ok({**r, "steps": _steps(PAY_STEPS)})


# ---------------------------------------------------------------------------
# The claim's conversations: customer <-> broker ("customer"), broker <-> APA ("insurer")
# ---------------------------------------------------------------------------

def _channels(user: Rec) -> set[str]:
    if is_customer(user) and not is_broker(user):
        return {"customer"}
    if is_underwriter(user) and not is_broker(user):
        return {"insurer"}
    return {"customer", "insurer"}


@router.get("/claims/{claim_id}/messages")
async def list_messages(claim_id: str, channel: str = "customer", user: Rec = Depends(current_user)) -> Rec:
    await claim_service.scoped_claim(user, claim_id)
    if channel not in _channels(user):
        raise Forbidden("That conversation is not yours to read.")
    store = get_store()
    names = {u["id"]: u["displayName"] for u in await store.read("users")}
    rows = [m for m in await store.read("messages") if m["threadId"] == claim_id and m.get("channel", "customer") == channel]
    rows.sort(key=lambda m: m["sentAt"])
    return ok([{**m, "fromName": names.get(m["fromUserId"], "Someone")} for m in rows])


@router.post("/claims/{claim_id}/messages")
async def send_message(claim_id: str, body: MessageBody, user: Rec = Depends(current_user)) -> Rec:
    text = body.body.strip()
    if not text:
        raise ApiError("EMPTY_MESSAGE", "Write something to send.", 422)
    if len(text) > 4000:
        raise ApiError("MESSAGE_TOO_LONG", "Keep it under 4,000 characters.", 422)
    if body.channel not in _channels(user):
        raise Forbidden("You cannot write in that conversation.")
    store = get_store()
    persona = claim_service.actor_role(user) if not (is_underwriter(user) and not is_broker(user)) else "underwriter"
    async with store.transaction(["messages", "claims", "customers", "organisations", "users", "notifications"]) as tx:
        claim = tx.get("claims", claim_id)
        claim_service.assert_can_see(user, claim)
        query = body.kind == "decision_query"
        msg = {"id": f"MSG-{uuid.uuid4().hex[:8]}", "threadType": "claim", "threadId": claim_id, "channel": body.channel, "fromUserId": user["id"],
               "fromRole": persona, "toUserId": None, "body": text, "attachmentDocumentIds": [], "requestType": "decision_query" if query else None,
               "requestedItems": [], "resolved": False, "sentAt": iso_now(), "readAt": None}
        tx.insert("messages", msg, action="message.send", summary=f"Message on {claim_id} ({body.channel})")
        customer = tx.get("customers", claim["customerId"])
        org = tx.get("organisations", claim["organisationId"])
        users = tx.read("users")
        preview = ("Query on the decision: " if query else "") + (text if len(text) <= 80 else text[:77] + "...")
        base = dict(ref=claim_id, customer_name=customer["fullName"], broker=org["name"], preview=preview)
        if body.channel == "customer":
            if persona == "customer":
                notification_service.notify(tx, "message_received", customer=None, broker_user_ids=claim_service.broker_ids(users, claim["organisationId"]),
                                            href_customer=None, href_broker=f"/broker/claims/{claim_id}?tab=messages", related=("claim", claim_id), **base)
            else:
                notification_service.notify(tx, "message_received", customer=customer, broker_user_ids=[], href_customer=f"/customer/claims/{claim_id}",
                                            href_broker=None, related=("claim", claim_id), **base)
        elif persona == "underwriter":
            notification_service.notify(tx, "message_received", customer=None, broker_user_ids=claim_service.broker_ids(users, claim["organisationId"]),
                                        href_customer=None, href_broker=f"/broker/claims/{claim_id}?tab=messages", related=("claim", claim_id), **base)
        else:
            notification_service.notify(tx, "message_received", customer=None, broker_user_ids=claim_service.uw_ids(users), href_customer=None,
                                        href_broker=f"/underwriter/claims/{claim_id}", related=("claim", claim_id), **base)
    return ok(msg)

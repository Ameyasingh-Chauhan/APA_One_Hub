from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.core import ApiError, iso_now, ok
from app.services import case_service, case_state
from app.services.auth_service import current_user, require_role
from app.store.json_store import get_store
from app.workflows import runner
from app.workflows.wf02_extract import idempotency_key

router = APIRouter(prefix="/api", tags=["cases"])
broker_only = require_role("broker_admin")
Rec = dict[str, Any]

EXTRACTABLE = {"draft", "submitted_to_broker", "awaiting_customer_docs", "ocr_review", "extracting"}


class CaseCreate(BaseModel):
    product: str = "MOTOR_PRIVATE"
    businessType: str = "new_business"
    customerId: str | None = None
    renewalOfPolicyId: str | None = None
    requestedCover: dict[str, Any] | None = None
    vehicle: dict[str, Any] | None = None
    life: dict[str, Any] | None = None


class CasePatch(BaseModel):
    vehicle: dict[str, Any] | None = None
    requestedCover: dict[str, Any] | None = None
    drivers: list[dict[str, Any]] | None = None
    priority: str | None = None


class WithdrawBody(BaseModel):
    reason: str | None = None


class ReplyBody(BaseModel):
    message: str


class ExtractBody(BaseModel):
    force: bool = False


@router.get("/cases/summary/kpis")
async def kpis(user: Rec = Depends(current_user)) -> Rec:
    return ok(await case_service.kpis(user))


@router.get("/cases")
async def list_cases(status: str | None = None, businessType: str | None = None, product: str | None = None,  # noqa: N803
                     q: str | None = None,
                     frm: str | None = Query(None, alias="from"), to: str | None = None, page: int = 1,
                     pageSize: int = 25, sort: str = "updatedAt:desc",  # noqa: N803
                     user: Rec = Depends(current_user)) -> Rec:
    return ok(await case_service.list_cases(user, status=status, business_type=businessType, product=product, q=q, date_from=frm, date_to=to,
                                            page=page, page_size=pageSize, sort=sort))


@router.post("/cases")
async def create_case(body: CaseCreate, user: Rec = Depends(current_user)) -> Rec:
    return ok(await case_service.create_case(user, body.model_dump()))


@router.get("/cases/{case_id}")
async def get_case(case_id: str, user: Rec = Depends(current_user)) -> Rec:
    return ok(await case_service.case_detail(user, case_id))


@router.patch("/cases/{case_id}")
async def patch_case(case_id: str, body: CasePatch, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await case_service.patch_case(user, case_id, body.model_dump(exclude_none=True)))


@router.post("/cases/{case_id}/submit")
async def submit_case(case_id: str, user: Rec = Depends(current_user)) -> Rec:
    return ok(await case_service.submit_case(user, case_id))


@router.post("/cases/{case_id}/reply")
async def reply_to_request(case_id: str, body: ReplyBody, user: Rec = Depends(current_user)) -> Rec:
    """The customer answers the broker's request in words (no document needed): the case goes back to the broker."""
    return ok(await case_service.reply_to_request(user, case_id, body.message))


@router.post("/cases/{case_id}/withdraw")
async def withdraw_case(case_id: str, body: WithdrawBody, user: Rec = Depends(current_user)) -> Rec:
    return ok(await case_service.withdraw_case(user, case_id, body.reason))


@router.post("/cases/{case_id}/assign")
async def assign(case_id: str, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await case_service.assign_to_me(user, case_id))


@router.get("/cases/{case_id}/timeline")
async def timeline(case_id: str, user: Rec = Depends(current_user)) -> Rec:
    detail = await case_service.case_detail(user, case_id)
    if "timeline" in detail:                                   # customer-safe view
        return ok(detail["timeline"])
    return ok(detail["case"]["timeline"])


@router.get("/cases/{case_id}/audit")
async def audit(case_id: str, user: Rec = Depends(broker_only)) -> Rec:
    await case_service.scoped_case(user, case_id)
    rows = [a for a in await get_store().read("audit") if a["entityId"] == case_id]
    return ok(sorted(rows, key=lambda a: a["at"], reverse=True))


@router.get("/cases/{case_id}/extraction")
async def extraction(case_id: str, user: Rec = Depends(broker_only)) -> Rec:
    case = await case_service.scoped_case(user, case_id)
    ex = case_service.latest_extraction(await get_store().read("extractions"), case)
    if not ex:
        raise ApiError("NO_EXTRACTION", "This case has not been extracted yet.", 404)
    return ok(ex)


@router.post("/cases/{case_id}/extract")
async def start_extraction(case_id: str, body: ExtractBody, user: Rec = Depends(broker_only)) -> Rec:
    """Start WF-02. Returns immediately with the run; progress arrives over SSE."""
    return ok(await begin_extraction(user, case_id, body.force))


async def begin_extraction(user: Rec, case_id: str, force: bool) -> Rec:
    """Move the case to `extracting` and start WF-02. Starting it is approving the intake gate (gate 1)."""
    store = get_store()
    case = await case_service.scoped_case(user, case_id)
    docs = [d for d in await store.read("documents") if d.get("caseId") == case_id and not d.get("superseded")]
    if not docs:
        raise ApiError("NO_DOCUMENTS", "Upload at least one document before extracting.", 422)
    if case["status"] not in EXTRACTABLE:
        raise ApiError("INVALID_STATE", "Documents can only be extracted while the case is with the broker.", 409)
    previous = case["status"]
    async with store.transaction(["cases", "audit"]) as tx:
        cfg = tx.read("config") if "config" in tx._data else await store.read("config")
        if tx.get("cases", case_id)["status"] == "draft":
            case_state.transition(tx, case_id, "submitted_to_broker", actor_user_id=user["id"], actor_role="broker",
                                  event="case_submitted", label="Submission created by broker",
                                  patch={"sla": {"startedAt": case["createdAt"], "targetMinutes": cfg["sla"]["quoteMinutes"],
                                                 "breached": False, "pausedForBrokerInput": False}})
            previous = "submitted_to_broker"
        if tx.get("cases", case_id)["status"] != "extracting":
            current = tx.get("cases", case_id)
            gates = dict(current.get("gates") or {})
            if (gates.get("1") or {}).get("status") != "approved" and current["status"] == "submitted_to_broker":
                gates["1"] = {"status": "approved", "by": user["id"], "at": iso_now(), "comment": None, "modifications": [], "history": []}
                tx.write_audit(action="gate.approve", entity_type="case", entity_id=case_id, summary="Document set approved",
                               before={"status": current["status"]}, after={"gate1": "approved"})
            case_state.transition(tx, case_id, "extracting", actor_user_id=user["id"], actor_role="broker",
                                  event="extraction_started", label="Extraction started", patch={"gates": gates, "stage": 1})
    n = len([e for e in await store.read("extractions") if e["caseId"] == case_id])
    run = await runner.start("WF-02", entity_type="case", entity_id=case_id, user_id=user["id"],
                             payload={"caseId": case_id, "force": force, "previousStatus": previous},
                             idempotency_key=idempotency_key(case_id, [d["id"] for d in docs], force, n))
    return _started(run)


@router.post("/cases/{case_id}/validate")
async def start_validation(case_id: str, user: Rec = Depends(broker_only)) -> Rec:
    await case_service.scoped_case(user, case_id)
    run = await runner.start("WF-03", entity_type="case", entity_id=case_id, user_id=user["id"], payload={"caseId": case_id})
    return ok(_started(run))


def _started(run: Rec) -> Rec:
    return {"requestId": run["id"], "correlationId": run["correlationId"], "workflowId": run["workflowId"],
            "steps": [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in run["steps"]], "run": run}

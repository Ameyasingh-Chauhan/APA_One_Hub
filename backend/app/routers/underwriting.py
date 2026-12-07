"""The insurer's side of the case: the pool, picking up, the signals, the AI briefing; quotes and the customer's decision;
core registration retry; the case message threads (docs/04 section 2)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.ai import pricing_ai
from app.ai.context import load_rules
from app.core import ApiError, Forbidden, iso_now, ok
from app.products import product_of
from app.services import case_service, notification_service, quote_service, underwriting_service
from app.services.auth_service import current_user, require_role
from app.services.scope import is_broker, is_customer
from app.store.json_store import get_store
from app.workflows import runner

router = APIRouter(prefix="/api", tags=["underwriting"])
uw_only = require_role("underwriter")
staff = require_role("broker_admin", "underwriter")
Rec = dict[str, Any]

CUSTOMER_QUOTE_STATUSES = {"sent_to_customer", "customer_approved", "customer_declined"}


# ---------------------------------------------------------------------------
# The pool and the case
# ---------------------------------------------------------------------------

@router.get("/underwriting/pool")
async def get_pool(view: str = "pool", sort: str = "newest", user: Rec = Depends(uw_only)) -> Rec:
    return ok(await underwriting_service.pool(user, view, sort))


@router.get("/underwriting/underwriters")
async def get_underwriters(user: Rec = Depends(uw_only)) -> Rec:
    return ok(await underwriting_service.underwriters(user))


@router.post("/cases/{case_id}/pickup")
async def pickup(case_id: str, user: Rec = Depends(uw_only)) -> Rec:
    return ok(await underwriting_service.pickup(user, case_id))


class ReassignBody(BaseModel):
    userId: str


@router.post("/cases/{case_id}/reassign")
async def reassign(case_id: str, body: ReassignBody, user: Rec = Depends(uw_only)) -> Rec:
    return ok(await underwriting_service.reassign(user, case_id, body.userId))


@router.get("/cases/{case_id}/underwriting")
async def overview(case_id: str, user: Rec = Depends(uw_only)) -> Rec:
    return ok(await underwriting_service.overview(user, case_id))


@router.post("/cases/{case_id}/quotes/generate")
async def generate_quotes(case_id: str, user: Rec = Depends(uw_only)) -> Rec:
    return ok(await underwriting_service.generate_quotes(user, case_id))


@router.post("/cases/{case_id}/risk-summary")
async def risk_summary(case_id: str, user: Rec = Depends(uw_only)) -> Rec:
    """Write (or rewrite) the AI briefing for this case. It informs the decision and never makes it."""
    store = get_store()
    case = await case_service.scoped_case(user, case_id)
    customer = await store.get("customers", case["customerId"])
    ext = case_service.latest_extraction(await store.read("extractions"), case)
    prev = await quote_service.preview(case)
    brief = await pricing_ai.risk(case, customer, ext, prev)
    brief = {**brief, "generatedAt": iso_now(), "extractionId": (ext or {}).get("id"), "by": user["id"]}
    async with store.transaction(["cases", "audit"]) as tx:
        tx.update("cases", case_id, {"riskSummary": brief}, action="case.risk_summary", summary=f"Risk briefing written ({brief['source']})")
    return ok(brief)


# ---------------------------------------------------------------------------
# Quotes
# ---------------------------------------------------------------------------

def _customer_quote(q: Rec) -> Rec:
    """What the customer may see of a quote: the options, the words, the validity; none of the internal working."""
    return {"id": q["id"], "caseId": q["caseId"], "product": q.get("product"), "status": q["status"], "validUntil": q.get("validUntil"),
            "sentAt": q.get("sentAt"), "coveringNote": q.get("coveringNote"), "customerDecision": q.get("customerDecision"),
            "explanation": q.get("explanation"),
            "options": [{k: o[k] for k in ("id", "name", "coverType", "sumInsured", "recommended", "breakdown", "limits", "excesses", "extrasKeys")}
                        | ({"clauses": o["clauses"]} if o.get("clauses") else {}) for o in q["options"]]}


async def _quote_for(user: Rec, quote_id: str) -> tuple[Rec, Rec]:
    store = get_store()
    q = await store.get("quotes", quote_id)
    case = await case_service.scoped_case(user, q["caseId"])
    if is_customer(user) and q["status"] not in CUSTOMER_QUOTE_STATUSES:
        raise Forbidden("This quote has not been sent to you.")
    return q, case


@router.get("/quotes/{quote_id}")
async def get_quote(quote_id: str, user: Rec = Depends(current_user)) -> Rec:
    q, _ = await _quote_for(user, quote_id)
    return ok(_customer_quote(q) if is_customer(user) else q)


class DecideBody(BaseModel):
    decision: str
    optionId: str | None = None
    comment: str | None = None


@router.post("/quotes/{quote_id}/decide")
async def decide(quote_id: str, body: DecideBody, user: Rec = Depends(current_user)) -> Rec:
    """Gate 5b: the customer accepts an option (which starts the core registration) or declines with a reason."""
    res = await underwriting_service.customer_decide(user, quote_id, body.decision, body.optionId, body.comment)
    if res.pop("startCorePush", False):
        run = await runner.start("WF-04", entity_type="case", entity_id=res["caseId"], user_id=user["id"],
                                 payload={"caseId": res["caseId"]}, idempotency_key=f"{res['caseId']}:corepush:{res['optionId']}")
        res["requestId"] = run["id"]
    return ok(res)


@router.post("/quotes/{quote_id}/explain")
async def explain(quote_id: str, force: bool = Query(False), user: Rec = Depends(current_user)) -> Rec:
    """The customer's plain-language version of the options (cached on the quote)."""
    store = get_store()
    q, case = await _quote_for(user, quote_id)
    if q.get("explanation") and not force:
        return ok(q["explanation"])
    customer = await store.get("customers", case["customerId"])
    out = {**await pricing_ai.explain(case, q, customer), "generatedAt": iso_now()}
    async with store.transaction(["quotes", "audit"]) as tx:
        tx.update("quotes", quote_id, {"explanation": out}, action="quote.explained", summary=f"Quote wording written ({out['source']})")
    return ok(out)


@router.post("/quotes/{quote_id}/options/{option_id}/rationale")
async def option_rationale(quote_id: str, option_id: str, force: bool = Query(False), user: Rec = Depends(staff)) -> Rec:
    """Why this premium? The model's independent derivation, reconciled with the engine to the shilling."""
    store = get_store()
    q, case = await _quote_for(user, quote_id)
    cached = (q.get("rationale") or {}).get(option_id)
    if cached and not force and cached.get("status") != "unavailable":
        return ok(cached)
    ext = case_service.latest_extraction(await store.read("extractions"), case)
    out = {**await pricing_ai.rationale(case, q, option_id, ext), "generatedAt": iso_now()}
    async with store.transaction(["quotes", "audit"]) as tx:
        cur = tx.get("quotes", quote_id)
        tx.update("quotes", quote_id, {"rationale": {**(cur.get("rationale") or {}), option_id: out}}, action="quote.rationale",
                  summary=f"Premium check for {option_id}: {out['status']}")
    return ok(out)


@router.get("/rules/lookup")
async def rules_lookup(ids: str, product: str = "MOTOR_PRIVATE", user: Rec = Depends(current_user)) -> Rec:
    """The statement and source of each rule an AI answer cites, so a citation can be read, not just seen."""
    wanted = {i.strip() for i in ids.split(",") if i.strip()}
    book, rules = await load_rules(None, product)
    return ok({"version": book.get("version"), "rules": [{k: r.get(k) for k in ("id", "category", "statement", "basis", "source")}
                                                          for r in rules if r["id"] in wanted]})


# ---------------------------------------------------------------------------
# The core: retry a registration that failed
# ---------------------------------------------------------------------------

@router.post("/cases/{case_id}/core/retry")
async def core_retry(case_id: str, user: Rec = Depends(staff)) -> Rec:
    store = get_store()
    case = await case_service.scoped_case(user, case_id)
    if case["status"] != "core_error":
        raise ApiError("NOT_FAILED", "The core registration has not failed for this case.", 409)
    n = len([r for r in await store.read("workflow_runs") if r["entityId"] == case_id and r["workflowId"] == "WF-04"])
    run = await runner.start("WF-04", entity_type="case", entity_id=case_id, user_id=user["id"], payload={"caseId": case_id},
                             idempotency_key=f"{case_id}:corepush:retry:{n}")
    return ok({"requestId": run["id"], "correlationId": run["correlationId"], "workflowId": "WF-04",
               "steps": [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in run["steps"]]})


# ---------------------------------------------------------------------------
# Case message threads: customer with broker, broker with the insurer
# ---------------------------------------------------------------------------

class MessageBody(BaseModel):
    body: str
    channel: str = "customer"


def _channels_for(user: Rec) -> set[str]:
    if is_customer(user):
        return {"customer"}
    if is_broker(user):
        return {"customer", "insurer"}
    return {"insurer"}


@router.get("/cases/{case_id}/messages")
async def list_messages(case_id: str, channel: str = "customer", user: Rec = Depends(current_user)) -> Rec:
    await case_service.scoped_case(user, case_id)
    if channel not in _channels_for(user):
        raise Forbidden("That conversation is not yours to read.")
    store = get_store()
    names = {u["id"]: u["displayName"] for u in await store.read("users")}
    rows = [m for m in await store.read("messages") if m["threadId"] == case_id and m.get("channel", "customer") == channel]
    rows.sort(key=lambda m: m["sentAt"])
    return ok([{**m, "fromName": names.get(m["fromUserId"], "Customer" if m.get("fromRole") == "customer" else "Someone")} for m in rows])


@router.post("/cases/{case_id}/messages")
async def send_message(case_id: str, body: MessageBody, user: Rec = Depends(current_user)) -> Rec:
    text = body.body.strip()
    if not text:
        raise ApiError("EMPTY_MESSAGE", "Write something to send.", 422)
    if len(text) > 4000:
        raise ApiError("MESSAGE_TOO_LONG", "Keep it under 4,000 characters.", 422)
    if body.channel not in _channels_for(user):
        raise Forbidden("You cannot write in that conversation.")
    store = get_store()
    persona = user.get("actingAs") or ("customer" if is_customer(user) else "broker" if is_broker(user) else "underwriter")
    async with store.transaction(["messages", "cases", "customers", "organisations", "users", "notifications"]) as tx:
        case = tx.get("cases", case_id)
        case_service.assert_can_see(user, case)
        import uuid
        msg = {"id": f"MSG-{uuid.uuid4().hex[:8]}", "threadType": "case", "threadId": case_id, "channel": body.channel, "fromUserId": user["id"],
               "fromRole": persona, "toUserId": None, "body": text, "attachmentDocumentIds": [], "requestType": None, "requestedItems": [],
               "resolved": False, "sentAt": iso_now(), "readAt": None}
        tx.insert("messages", msg, action="message.send", summary=f"Message on {case_id} ({body.channel})")
        customer = tx.get("customers", case["customerId"])
        org = tx.get("organisations", case["organisationId"])
        users = tx.read("users")
        preview = text if len(text) <= 80 else text[:77] + "..."
        base = dict(ref=case_id, customer_name=customer["fullName"], broker=org["name"], preview=preview)
        brokers = [u["id"] for u in users if "broker_admin" in u.get("roles", []) and "system_admin" not in u.get("roles", [])
                   and u.get("organisationId") == case["organisationId"]]
        if body.channel == "customer":
            if persona == "customer":
                notification_service.notify(tx, "message_received", customer=None, broker_user_ids=brokers, href_customer=None,
                                            href_broker=f"/broker/submissions/{case_id}?tab=messages", related=("case", case_id), **base)
            else:
                notification_service.notify(tx, "message_received", customer=customer, broker_user_ids=[],
                                            href_customer=f"/customer/applications/{case_id}", href_broker=None, related=("case", case_id), **base)
        else:
            uw = [u for u in [case.get("assignedUnderwriterUserId")] if u] or [u["id"] for u in users if "underwriter" in u.get("roles", [])
                                                                                 and "system_admin" not in u.get("roles", [])]
            if persona == "underwriter":
                notification_service.notify(tx, "message_received", customer=None, broker_user_ids=brokers, href_customer=None,
                                            href_broker=f"/broker/submissions/{case_id}?tab=messages", related=("case", case_id), **base)
            else:
                notification_service.notify(tx, "message_received", customer=None, broker_user_ids=uw, href_customer=None,
                                            href_broker=f"/underwriter/cases/{case_id}", related=("case", case_id), **base)
    return ok(msg)


def product_label(case: Rec) -> str:
    return "Life" if product_of(case) == "LIFE" else "Motor"

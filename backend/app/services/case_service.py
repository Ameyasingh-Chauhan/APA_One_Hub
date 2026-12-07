"""Cases: creation, scoping, checklist, listing, detail and the customer-safe projection.

Scoping is enforced here, in the service layer, not only by hiding menu items (docs/01 §5):
a customer sees only their own cases; a broker sees every case in their organisation. Asking
for someone else's case is `403 FORBIDDEN`.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from app.ai import field_sets as fs
from app.ai.field_sets import CATEGORY_LABEL, CHECKLIST_KEY
from app.core import ApiError, Forbidden, iso_now, utc_now
from app.products import DEFAULT_PRODUCT, LIFE, LIFE_PLAN_LABEL, PRODUCTS, VEHICLE_TYPE_IDS, product_of, subject_label
from app.services import case_state, notification_service
from app.services.scope import UW_VISIBLE_STATUSES, is_admin, is_broker, is_customer, is_underwriter
from app.store.counters import next_ref
from app.store.json_store import get_store
from app.money import inr

Rec = dict[str, Any]

KRA_PIN_RE = re.compile(r"^[A-Z]\d{9}[A-Z]$")
SLA_AT_RISK = 0.8
PAUSED = {"awaiting_customer_docs", "awaiting_customer_quote"}

# Timeline events a customer may see (plain language, no internal vocabulary).
CUSTOMER_EVENTS = {"case_created", "case_submitted", "documents_added", "documents_requested", "quote_sent", "quote_accepted",
                   "case_withdrawn", "policy_issued", "payment_confirmed", "core_pushed"}


def _role(user: Rec) -> str:
    return "customer" if is_customer(user) else "broker" if is_broker(user) else "underwriter"


# ---------------------------------------------------------------------------
# Scoping
# ---------------------------------------------------------------------------

def assert_can_see(user: Rec, case: Rec) -> None:
    if is_admin(user) and user.get("actingAs", "admin") == "admin":
        return
    if is_customer(user):
        if case.get("customerId") != user.get("customerId"):
            raise Forbidden("This application belongs to another account.")
    elif is_broker(user):
        if case.get("organisationId") != user.get("organisationId"):
            raise Forbidden("This case belongs to another broker.")
    elif is_underwriter(user):
        if case.get("status") not in UW_VISIBLE_STATUSES:
            raise Forbidden("This case has not been submitted to underwriting yet.")
    else:
        raise Forbidden()


async def scoped_case(user: Rec, case_id: str) -> Rec:
    case = await get_store().get("cases", case_id)       # raises CASE_NOT_FOUND
    assert_can_see(user, case)
    return case


async def broker_user_ids(org_id: str) -> list[str]:
    return [u["id"] for u in await get_store().read("users")
            if "broker_admin" in u.get("roles", []) and u.get("organisationId") == org_id and u.get("active", True)]


# ---------------------------------------------------------------------------
# Checklist (docs/03 `checklist`, config.checklists)
# ---------------------------------------------------------------------------

def _facts_value(case: Rec, fields: dict[str, Any] | None, path: str) -> Any:
    if fields and fields.get(path) is not None:
        return fields[path]
    head, _, tail = path.partition(".")
    if head == "vehicle":
        return (case.get("vehicle") or {}).get(tail)
    if head == "cover":
        return (case.get("requestedCover") or {}).get(tail)
    if head == "life":
        return (case.get("life") or {}).get(tail)
    return None


def _cond_met(case: Rec, fields: dict[str, Any] | None, cond: Rec) -> bool | None:
    """True/False when decidable; None when the underlying fact is not known yet."""
    field = {"vehicle.estimatedValue": "cover.sumInsured"}.get(cond["field"], cond["field"])
    v = _facts_value(case, fields, field)
    if v is None and cond["field"] == "vehicle.estimatedValue":
        v = _facts_value(case, fields, "vehicle.estimatedValue")
    if v is None:
        return None
    if cond["op"] == "in":
        return str(v) in [str(x) for x in cond["value"]]
    try:
        v, target = float(v), float(cond["value"])
    except (TypeError, ValueError):
        return None
    return {">": v > target, ">=": v >= target, "<": v < target, "<=": v <= target, "==": v == target}.get(cond["op"])


def _cond_text(cond: Rec, required: bool) -> str:
    if cond.get("op") == "in":
        return f"Required if the {cond.get('what', 'vehicle type')}" if required else f"Not needed: the {cond.get('what', 'vehicle type')} does not apply"
    what = cond.get("what", "sum insured")
    return f"Required if the {what} is over {inr(int(cond['value']))}" if required else f"The {what} is not over {inr(int(cond['value']))}"


def compute_checklist(cfg: Rec, business_type: str, docs: list[Rec], case: Rec, fields: dict[str, Any] | None = None) -> list[Rec]:
    """Statuses: present · missing · conditional (required only if a condition we cannot evaluate yet
    turns out true) · not_applicable."""
    book = cfg["checklists"][product_of(case)]
    items = book.get(business_type) or book["new_business"]
    live = [d for d in docs if not d.get("superseded")]
    out: list[Rec] = []
    for it in items:
        have = next((d for d in live if CHECKLIST_KEY.get(d.get("classifiedAs") or "") == it["key"]), None)
        entry: Rec = {"key": it["key"], "label": it["label"], "required": bool(it["required"])}
        cond = it.get("requiredWhen")
        met = _cond_met(case, fields, cond) if cond else None
        if cond:
            entry["required"] = bool(met)
        if have:
            entry.update(status="present", documentId=have["id"])
        elif cond and met is None:
            entry.update(status="conditional", note=_cond_text(cond, True))
        elif cond and met is False:
            entry.update(status="not_applicable", note=_cond_text(cond, False))
        elif entry["required"]:
            entry.update(status="missing")
        else:
            entry.update(status="not_applicable", note="Optional")
        out.append(entry)
    return out


def missing_required(checklist: list[Rec]) -> list[str]:
    return [c["key"] for c in checklist if c["required"] and c["status"] == "missing"]


# ---------------------------------------------------------------------------
# SLA
# ---------------------------------------------------------------------------

def sla_info(case: Rec, now: datetime | None = None) -> Rec:
    sla = case.get("sla")
    if not sla:
        return {"state": "none", "remainingMinutes": None}
    if case["status"] in PAUSED:
        return {"state": "paused", "remainingMinutes": None}
    if case["status"] in ("policy_active", "withdrawn", "uw_rejected", "expired"):
        return {"state": "closed", "remainingMinutes": None}
    now = now or utc_now()
    started = datetime.fromisoformat(sla["startedAt"].replace("Z", "+00:00"))
    elapsed = (now - started).total_seconds() / 60
    target = float(sla["targetMinutes"])
    remaining = int(round(target - elapsed))
    state = "breached" if elapsed >= target else "at_risk" if elapsed >= target * SLA_AT_RISK else "ok"
    return {"state": state, "remainingMinutes": remaining, "targetMinutes": int(target)}


# ---------------------------------------------------------------------------
# Create / submit / withdraw / patch
# ---------------------------------------------------------------------------

_BLANK_COVER = {"type": None, "periodFrom": None, "periodTo": None, "sumInsured": None, "extras": []}
VEHICLE_KEYS = {"vehicleType", "registrationNo", "make", "model", "bodyType", "yearOfManufacture", "estimatedValue", "chassisNo", "engineNo"}
COVER_KEYS = {"type", "periodFrom", "periodTo", "sumInsured", "extras"}
LIFE_KEYS = {"planType", "sumAssured", "termYears", "premiumFrequency"}
COVER_TYPES = {"comprehensive", "own_damage", "third_party"}


def _validated_intake(product: str, business: str, body: Rec) -> tuple[Rec, Rec, Rec]:
    """What the applicant tells us before any document is read: the class of vehicle and the cover wanted (Motor), or the
    plan and the sum assured (Life). These feed the checklist (a commercial vehicle needs a permit) and the price."""
    vehicle = {k: v for k, v in (body.get("vehicle") or {}).items() if k in VEHICLE_KEYS and v not in (None, "")}
    cover = {**_BLANK_COVER, **{k: v for k, v in (body.get("requestedCover") or {}).items() if k in COVER_KEYS}}
    life = {k: v for k, v in (body.get("life") or {}).items() if k in LIFE_KEYS and v not in (None, "")}
    if business != "new_business":
        return vehicle, cover, life
    if product == LIFE:
        if life.get("planType") not in LIFE_PLAN_LABEL:
            raise ApiError("PLAN_REQUIRED", "Choose the type of life plan.", 422)
        try:
            life["sumAssured"] = int(life.get("sumAssured") or 0)
        except (TypeError, ValueError):
            life["sumAssured"] = 0
        if life["sumAssured"] < 100000:
            raise ApiError("SUM_ASSURED_REQUIRED", "Enter the sum assured (at least ₹1,00,000).", 422)
        # How many years the plan runs (term, endowment and education plans) and how often premiums are paid.
        # Whole life and funeral cover have no fixed term. The rating engine checks age + term against LF-UW-02.
        if life["planType"] in ("whole_life", "funeral"):
            life.pop("termYears", None)
        elif "termYears" in life:
            try:
                life["termYears"] = int(life["termYears"])
            except (TypeError, ValueError):
                raise ApiError("BAD_TERM", "The term must be a whole number of years.", 422)
            if not 5 <= life["termYears"] <= 40:
                raise ApiError("BAD_TERM", "Choose a term between 5 and 40 years.", 422)
        if life.get("premiumFrequency") not in (None, "annual", "half_yearly", "quarterly", "monthly"):
            raise ApiError("BAD_FREQUENCY", "Premiums are paid annually, half-yearly, quarterly or monthly.", 422)
        cover = {**cover, "sumInsured": life["sumAssured"]}
        return vehicle, cover, life
    if vehicle.get("vehicleType") not in VEHICLE_TYPE_IDS:
        raise ApiError("VEHICLE_TYPE_REQUIRED", "Choose the type of vehicle.", 422)
    if cover.get("type") not in COVER_TYPES:
        raise ApiError("COVER_TYPE_REQUIRED", "Choose the type of cover.", 422)
    if cover["type"] != "third_party":
        try:
            cover["sumInsured"] = int(cover.get("sumInsured") or 0)
        except (TypeError, ValueError):
            cover["sumInsured"] = 0
        if cover["sumInsured"] < 20000:
            raise ApiError("SUM_INSURED_REQUIRED", "Enter the ex-showroom price of the vehicle (at least ₹20,000).", 422)
        vehicle["estimatedValue"] = cover["sumInsured"]
    else:
        cover["sumInsured"] = None
    start = date.today()
    try:
        start = date.fromisoformat(str(cover.get("periodFrom"))[:10]) if cover.get("periodFrom") else start
    except ValueError:
        raise ApiError("BAD_START_DATE", "The start date is not a valid date.", 422)
    cover["periodFrom"] = start.isoformat()
    cover["periodTo"] = (start.replace(year=start.year + 1) - timedelta(days=1)).isoformat() if not (start.month == 2 and start.day == 29) else date(start.year + 1, 2, 28).isoformat()
    return vehicle, cover, life


async def create_case(user: Rec, body: Rec) -> Rec:
    if not (is_customer(user) or is_broker(user)):
        raise Forbidden("Only a customer or a broker can start a submission.")
    store = get_store()
    business = body.get("businessType", "new_business")
    if business not in ("new_business", "renewal"):
        raise ApiError("BAD_BUSINESS_TYPE", "Business type must be new business or renewal.", 422)
    product = body.get("product") or DEFAULT_PRODUCT
    if product not in PRODUCTS:
        raise ApiError("BAD_PRODUCT", "Choose Motor or Life insurance.", 422)
    renewal_of: Rec | None = None
    if business == "renewal":
        if not body.get("renewalOfPolicyId"):
            raise ApiError("POLICY_REQUIRED", "Choose the policy that is being renewed.", 422)
        renewal_of = await store.get("policies", body["renewalOfPolicyId"])
        if product_of(renewal_of) != product:
            raise ApiError("PRODUCT_MISMATCH", "That policy is not a policy of the chosen product.", 422)
        if is_customer(user) and renewal_of["customerId"] != user.get("customerId"):
            raise Forbidden("That policy belongs to another account.")
        if body.get("customerId") and body["customerId"] != renewal_of["customerId"]:
            raise ApiError("CUSTOMER_MISMATCH", "That policy belongs to a different customer.", 422)
        body = {**body, "customerId": renewal_of["customerId"]}
    customer_id = user.get("customerId") if is_customer(user) else body.get("customerId")
    if not customer_id:
        raise ApiError("CUSTOMER_REQUIRED", "Choose the customer this submission is for.", 422)
    customer = await store.get("customers", customer_id)
    org_id = customer["brokerOrganisationId"]
    if is_broker(user) and org_id != user.get("organisationId"):
        raise Forbidden("That customer belongs to another broker.")
    cfg = await store.read("config")
    now = iso_now()
    vehicle, cover, life = _validated_intake(product, business, body)
    if renewal_of is not None:
        life = {}
        # A renewal starts from what the expiring policy already says.
        if product == LIFE:
            life = dict(renewal_of.get("life") or {})
        else:
            vehicle = {k: v for k, v in (renewal_of.get("vehicle") or {}).items() if k in VEHICLE_KEYS and v not in (None, "")}
            vehicle.setdefault("vehicleType", "four_wheeler")
        cover = {**cover, "type": renewal_of.get("coverType"), "sumInsured": renewal_of.get("sumInsured")}
    async with store.transaction(["cases", "counters", "customers"]) as tx:
        case_id = next_ref(tx, "case")
        assigned = user["id"] if is_broker(user) else (await broker_user_ids(org_id) or [None])[0]
        case: Rec = {
            "id": case_id, "channel": "customer_portal" if is_customer(user) else "broker_upload",
            "businessType": business, "product": product, "insurerCode": "APAG", "renewalOfPolicyId": body.get("renewalOfPolicyId"),
            "customerId": customer_id, "organisationId": org_id, "assignedBrokerUserId": assigned,
            "assignedUnderwriterUserId": None, "status": "draft", "stage": 1, "priority": "normal",
            "requestedCover": cover, "vehicle": vehicle, "life": life, "drivers": [], "documentIds": [], "extractionId": None,
            "quoteIds": [], "selectedQuoteOptionId": None, "policyId": None, "debitNoteId": None,
            "checklist": [], "validation": None, "gates": {}, "sla": None,
            "timeline": [{"at": now, "actor": user["id"], "actorRole": _role(user), "event": "case_created",
                          "label": "Application started" if is_customer(user) else "Submission started by broker", "meta": {}}],
        }
        case["checklist"] = compute_checklist(cfg, business, [], case)
        tx.insert("cases", case, action="case.create", summary=f"Case created for {customer['fullName']}")
    return await store.get("cases", case_id)


def _vehicle_label(case: Rec) -> str:
    """What the insured subject is called in a notification: the registration, or the plan for Life."""
    if product_of(case) == LIFE:
        return subject_label(case) or "your life cover"
    v = case.get("vehicle") or {}
    return v.get("registrationNo") or "your vehicle"


async def submit_case(user: Rec, case_id: str) -> Rec:
    """draft → submitted_to_broker. Starts the SLA clock and notifies both sides."""
    store = get_store()
    cfg = await store.read("config")
    brokers = None
    async with store.transaction(["cases", "customers", "notifications", "organisations", "documents"]) as tx:
        case = tx.get("cases", case_id)
        assert_can_see(user, case)
        if case["status"] != "draft":
            raise ApiError("ALREADY_SUBMITTED", "This application has already been submitted.", 409)
        if not any(d.get("caseId") == case_id and not d.get("superseded") for d in tx.read("documents")):
            raise ApiError("NO_DOCUMENTS", "Upload at least one document before submitting.", 422)
        customer = tx.get("customers", case["customerId"])
        org = tx.get("organisations", case["organisationId"])
        case_state.transition(
            tx, case_id, "submitted_to_broker", actor_user_id=user["id"], actor_role=_role(user), event="case_submitted",
            label="Application submitted to broker" if is_customer(user) else "Submission created by broker",
            patch={"sla": {"startedAt": iso_now(), "targetMinutes": cfg["sla"]["quoteMinutes"], "breached": False,
                           "pausedForBrokerInput": False}})
        # The customer is only told about applications they started themselves.
        brokers = await broker_user_ids(case["organisationId"])
        notification_service.notify(
            tx, "application_submitted", customer=customer if is_customer(user) else None, broker_user_ids=brokers,
            href_customer=f"/customer/applications/{case_id}", href_broker=f"/broker/submissions/{case_id}",
            related=("case", case_id), ref=case_id, vehicle=_vehicle_label(case), customer_name=customer["fullName"],
            broker=org["name"])
    return await store.get("cases", case_id)


async def withdraw_case(user: Rec, case_id: str, reason: str | None) -> Rec:
    store = get_store()
    async with store.transaction(["cases"]) as tx:
        case = tx.get("cases", case_id)
        assert_can_see(user, case)
        if case["status"] in ("underwriting_pool", "underwriting_review", "awaiting_checker", "quote_review",
                              "pushing_to_core", "generating_policy", "issuance_review", "payment_pending", "policy_active"):
            raise ApiError("CANNOT_WITHDRAW", "It is too late to withdraw. This application is already with the insurer.", 409)
        case_state.transition(tx, case_id, "withdrawn", actor_user_id=user["id"], actor_role=_role(user), event="case_withdrawn",
                              label="Application withdrawn", meta={"reason": reason})
    return await store.get("cases", case_id)


async def reply_to_request(user: Rec, case_id: str, message: str) -> Rec:
    """The customer answers a broker's request in words (e.g. "the vehicle was made in 2026") instead of with a file.

    The reply lands in the case's customer thread and the case goes back to the broker at the gate that asked:
    the proposal (gate 3) or OCR review (gate 2) keep the extraction; an intake request (gate 1) goes back to intake."""
    import uuid
    if not is_customer(user):
        raise Forbidden("Only the customer answers their broker's request.")
    text = (message or "").strip()
    if len(text) < 2:
        raise ApiError("EMPTY_MESSAGE", "Write your answer for the broker.", 422)
    if len(text) > 4000:
        raise ApiError("MESSAGE_TOO_LONG", "Keep it under 4,000 characters.", 422)
    store = get_store()
    async with store.transaction(["cases", "messages", "customers", "organisations", "notifications", "audit"]) as tx:
        case = tx.get("cases", case_id)
        assert_can_see(user, case)
        if case["status"] != "awaiting_customer_docs":
            raise ApiError("NO_OPEN_REQUEST", "Your broker is not waiting on anything from you for this application.", 409)
        from_stage = case.get("requestFromStage") or (2 if case.get("extractionId") else 1)
        target, stage = {3: ("proposal_review", 3), 2: ("ocr_review", 2)}.get(from_stage, ("submitted_to_broker", 1))
        if target != "submitted_to_broker" and not case.get("extractionId"):
            target, stage = "submitted_to_broker", 1
        gates = dict(case.get("gates") or {})
        g = gates.get(str(stage))
        if g and g.get("status") in ("rejected", "approved"):
            gates[str(stage)] = {"status": "pending", "by": None, "at": None, "comment": None, "modifications": [], "requestedItems": [],
                                 "history": [*g.get("history", []), {x: g.get(x) for x in ("status", "by", "at", "comment")}]}
        now = iso_now()
        tx.insert("messages", {"id": f"MSG-{uuid.uuid4().hex[:8]}", "threadType": "case", "threadId": case_id, "channel": "customer",
                               "fromUserId": user["id"], "fromRole": "customer", "toUserId": None, "body": text, "attachmentDocumentIds": [],
                               "requestType": "reply_to_request", "requestedItems": [], "resolved": False, "sentAt": now, "readAt": None},
                  action="message.send", summary=f"Customer answered the request on {case_id}")
        case_state.transition(tx, case_id, target, actor_user_id=user["id"], actor_role="customer", event="request_answered",
                              label="Customer answered the broker's request", meta={"stage": stage, "reply": text[:200]},
                              patch={"gates": gates, "requestedItems": [], "requestComment": None, "requestFromStage": None, "stage": stage})
        customer = tx.get("customers", case["customerId"])
        org = tx.get("organisations", case["organisationId"])
        preview = text if len(text) <= 80 else text[:77] + "..."
        notification_service.notify(tx, "message_received", customer=None, broker_user_ids=await broker_user_ids(case["organisationId"]),
                                    href_customer=None, href_broker=f"/broker/submissions/{case_id}?tab=messages", related=("case", case_id),
                                    ref=case_id, customer_name=customer["fullName"], broker=org["name"], preview=preview)
    return {"caseId": case_id, "status": target}


async def patch_case(user: Rec, case_id: str, body: Rec) -> Rec:
    """Broker edits to header fields (cover, vehicle, drivers)."""
    store = get_store()
    async with store.transaction(["cases"]) as tx:
        case = tx.get("cases", case_id)
        assert_can_see(user, case)
        patch: Rec = {}
        if "vehicle" in body:
            patch["vehicle"] = {**(case.get("vehicle") or {}), **{k: v for k, v in body["vehicle"].items() if k in VEHICLE_KEYS}}
        if "requestedCover" in body:
            allowed = {k: v for k, v in body["requestedCover"].items() if k in COVER_KEYS}
            patch["requestedCover"] = {**case.get("requestedCover", {}), **allowed}
        if "drivers" in body:
            patch["drivers"] = body["drivers"]
        if "priority" in body and body["priority"] in ("normal", "high"):
            patch["priority"] = body["priority"]
        if patch:
            tx.update("cases", case_id, patch, action="case.update", summary="Case details edited")
    return await store.get("cases", case_id)


async def assign_to_me(user: Rec, case_id: str) -> Rec:
    store = get_store()
    async with store.transaction(["cases"]) as tx:
        case = tx.get("cases", case_id)
        assert_can_see(user, case)
        tx.update("cases", case_id, {"assignedBrokerUserId": user["id"]}, action="case.assign", summary="Assigned to broker")
    return await store.get("cases", case_id)


# ---------------------------------------------------------------------------
# Listing and detail
# ---------------------------------------------------------------------------

def latest_extraction(extractions: list[Rec], case: Rec) -> Rec | None:
    if case.get("extractionId"):
        return next((e for e in extractions if e["id"] == case["extractionId"]), None)
    mine = [e for e in extractions if e["caseId"] == case["id"]]
    return max(mine, key=lambda e: e["runAt"]) if mine else None


async def list_cases(user: Rec, *, status: str | None, business_type: str | None, product: str | None = None, q: str | None, date_from: str | None,
                     date_to: str | None, page: int, page_size: int, sort: str) -> Rec:
    store = get_store()
    cases = [c for c in await store.read("cases") if _visible(user, c)]
    customers = {c["id"]: c for c in await store.read("customers")}
    extractions = await store.read("extractions")
    if status:
        wanted = set(status.split(","))
        cases = [c for c in cases if c["status"] in wanted]
    if business_type:
        cases = [c for c in cases if c["businessType"] == business_type]
    if product:
        cases = [c for c in cases if product_of(c) == product]
    if date_from:
        cases = [c for c in cases if c["createdAt"][:10] >= date_from]
    if date_to:
        cases = [c for c in cases if c["createdAt"][:10] <= date_to]
    if q:
        nq = re.sub(r"[\s\-/]", "", q).casefold()
        def haystack(c: Rec) -> str:
            name = customers.get(c["customerId"], {}).get("fullName", "")
            reg = subject_label(c) or ""
            return re.sub(r"[\s\-/]", "", f"{c['id']} {name} {reg}").casefold()

        cases = [c for c in cases if nq in haystack(c)]
    key, _, direction = sort.partition(":")
    rev = direction != "asc"
    keyfn = {"createdAt": lambda c: c["createdAt"], "updatedAt": lambda c: c["updatedAt"], "status": lambda c: c["status"],
             "id": lambda c: c["id"]}.get(key or "updatedAt", lambda c: c["updatedAt"])
    cases.sort(key=keyfn, reverse=rev)
    total = len(cases)
    page = max(1, page)
    page_size = max(1, min(100, page_size))
    chunk = cases[(page - 1) * page_size: page * page_size]
    items = []
    for c in chunk:
        ex = latest_extraction(extractions, c)
        cust = customers.get(c["customerId"], {})
        v = c.get("vehicle") or {}
        items.append({
            "id": c["id"], "customerId": c["customerId"], "customerName": cust.get("fullName"),
            "registrationNo": v.get("registrationNo"), "vehicle": " ".join(filter(None, [v.get("make"), v.get("model")])) or None,
            "product": product_of(c), "subject": subject_label(c),
            "businessType": c["businessType"], "status": c["status"], "stage": c["stage"], "channel": c["channel"],
            "confidence": ex["overallConfidence"] if ex else None, "extractionSource": ex["source"] if ex else None,
            "sla": sla_info(c), "documentCount": len(c.get("documentIds", [])),
            "createdAt": c["createdAt"], "updatedAt": c["updatedAt"], "priority": c["priority"],
        })
    if is_customer(user):
        # A customer sees where their application is in plain steps, never an internal status, a confidence or an SLA timer.
        for it in items:
            raw = it["status"]
            step = case_state.customer_step(raw)
            outcome = "completed" if raw == "policy_active" else "declined" if raw in ("uw_rejected", "withdrawn", "expired") else "in_progress"
            action = ("Upload document" if raw == "awaiting_customer_docs" else "Review quote" if raw == "awaiting_customer_quote" else
                      "Pay now" if raw == "payment_pending" else None)
            it.update(status=step["key"], customerStep=step, outcome=outcome, customerAction=action, stepCount=len(case_state.CUSTOMER_STEPS), confidence=None, extractionSource=None, sla={"state": "none", "remainingMinutes": None},
                      priority="normal", channel="")
    return {"items": items, "total": total, "page": page, "pageSize": page_size}


def _visible(user: Rec, case: Rec) -> bool:
    try:
        assert_can_see(user, case)
        return True
    except Forbidden:
        return False


async def case_detail(user: Rec, case_id: str) -> Rec:
    store = get_store()
    case = await scoped_case(user, case_id)
    docs = [d for d in await store.read("documents") if d.get("caseId") == case_id]
    customer = await store.get("customers", case["customerId"])
    org = next((o for o in await store.read("organisations") if o["id"] == case["organisationId"]), None)
    if is_customer(user):
        return customer_view(case, docs, org, await store.read("quotes"), await store.read("debit_notes"))
    ex = latest_extraction(await store.read("extractions"), case)
    quotes = [q for q in await store.read("quotes") if q["caseId"] == case_id]
    runs = sorted((r for r in await store.read("workflow_runs") if r["entityId"] == case_id),
                  key=lambda r: r["startedAt"], reverse=True)[:8]
    missing = [{"path": p, "label": fs.CANON[p].label, "group": fs.CANON[p].group, "kind": fs.CANON[p].kind}
               for p in ((case.get("validation") or {}).get("mandatoryFieldsMissing") or []) if p in fs.CANON]
    return {
        "case": case, "customer": customer, "organisation": org, "missingFields": missing,
        "documents": sorted(docs, key=lambda d: d["uploadedAt"]), "extraction": ex, "quotes": quotes,
        "sla": sla_info(case), "runs": [{k: r.get(k) for k in ("id", "workflowId", "workflowName", "status", "startedAt",
                                                                "durationMs", "correlationId", "retryCount")} for r in runs],
    }


def customer_view(case: Rec, docs: list[Rec], org: Rec | None, quotes: list[Rec] | None = None, notes: list[Rec] | None = None) -> Rec:
    """What the customer may see: never an internal status, a confidence score, an SLA timer or
    an underwriter's comment (docs/07 §5)."""
    v = case.get("vehicle") or {}
    return {
        "id": case["id"], "step": case_state.customer_step(case["status"]), "steps": case_state.CUSTOMER_STEPS,
        "product": product_of(case), "subject": subject_label(case), "businessType": case["businessType"], "createdAt": case["createdAt"], "updatedAt": case["updatedAt"],
        "vehicle": {k: v.get(k) for k in ("registrationNo", "make", "model", "yearOfManufacture")},
        "requestedCover": case.get("requestedCover"),
        "broker": {"name": org["name"]} if org else None,
        "documents": [{"id": d["id"], "originalFilename": d["originalFilename"], "uploadedAt": d["uploadedAt"],
                       "sizeBytes": d.get("sizeBytes", 0), "classifiedAs": d.get("classifiedAs"),
                       "label": CATEGORY_LABEL.get(d.get("classifiedAs") or "", "Document")} for d in docs if not d.get("superseded")],
        "checklist": [{"key": c["key"], "label": c["label"], "required": c["required"],
                       "status": "present" if c["status"] == "present" else "missing" if c["status"] == "missing" else "optional"}
                      for c in case.get("checklist", [])],
        "timeline": [{"at": t["at"], "label": t["label"]} for t in case.get("timeline", []) if t["event"] in CUSTOMER_EVENTS],
        "policyId": case.get("policyId") if case["status"] in ("payment_pending", "policy_active") else None,
        "paymentRequest": _payment_request_of(case, notes or []),
        "quote": _customer_quote_of(case, quotes or []),
        "request": ({"items": [{"key": k, "label": next((c["label"] for c in case.get("checklist", []) if c["key"] == k), k.replace("_", " "))}
                               for k in case.get("requestedItems", [])],
                     "comment": case.get("requestComment")} if case["status"] == "awaiting_customer_docs" else None),
        # Documents can be added until the broker has confirmed the extracted data (see routers/documents.UPLOADABLE).
        "canAddDocuments": case["status"] in ("draft", "submitted_to_broker", "awaiting_customer_docs", "ocr_review", "extracting"),
    }


def _payment_request_of(case: Rec, notes: list[Rec]) -> Rec | None:
    """The payment request the broker has sent: what to pay, by when, and for which policy. Nothing about commission."""
    n = next((x for x in notes if x["id"] == case.get("debitNoteId")), None)
    link = (n or {}).get("paymentLink")
    if not n or not link:
        return None
    return {"debitNoteId": n["id"], "policyId": case.get("policyId"), "amount": link["amount"], "dueDate": link["dueDate"], "message": link.get("message"),
            "sentAt": link["sentAt"], "status": "paid" if (n.get("customerLeg") or {}).get("status") == "paid" else "due", "narration": n.get("narration")}


def _customer_quote_of(case: Rec, quotes: list[Rec]) -> Rec | None:
    """The quote the customer may see: one the broker has sent (or one they have already decided on)."""
    q = max((q for q in quotes if q["caseId"] == case["id"] and q["status"] in ("sent_to_customer", "customer_approved", "customer_declined")),
            key=lambda q: q.get("generatedAt", ""), default=None)
    if q is None:
        return None
    return {"id": q["id"], "status": q["status"], "validUntil": q.get("validUntil"), "sentAt": q.get("sentAt"),
            "coveringNote": q.get("coveringNote"), "customerDecision": q.get("customerDecision"), "explanation": q.get("explanation"),
            "options": [{k: o[k] for k in ("id", "name", "coverType", "sumInsured", "recommended", "breakdown", "limits", "excesses", "extrasKeys")}
                        for o in q["options"]]}


async def kpis(user: Rec) -> Rec:
    cases = [c for c in await get_store().read("cases") if _visible(user, c)]
    by = lambda *s: sum(1 for c in cases if c["status"] in s)  # noqa: E731
    return {"open": sum(1 for c in cases if c["status"] not in ("policy_active", "withdrawn", "uw_rejected", "expired")),
            "needsBroker": by("submitted_to_broker", "ocr_review", "proposal_review", "quote_review", "issuance_review"),
            "withCustomer": by("awaiting_customer_docs", "awaiting_customer_quote"),
            "withUnderwriter": by("underwriting_pool", "underwriting_review", "awaiting_checker"),
            "issued": by("policy_active"), "total": len(cases)}

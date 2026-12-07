"""The underwriter's side: the pool, picking a case up, handing it to a colleague, the signals on the case, and the customer's
decision on the final quote (gate 5b).
"""

from __future__ import annotations

from typing import Any

from app.core import ApiError, Forbidden, iso_now
from app.money import inr
from app.products import product_of, subject_label
from app.services import case_service, case_state, gate_service, notification_service, quote_service
from app.services.scope import UW_VISIBLE_STATUSES, is_admin, is_customer
from app.store.json_store import get_store

Rec = dict[str, Any]

POOL_STATUSES = {"underwriting_pool"}
WORKING_STATUSES = {"underwriting_review", "awaiting_checker"}
SORTS = {"newest", "sla", "confidence", "value", "age"}


def _is_underwriter(user: Rec) -> bool:
    return "underwriter" in user.get("roles", [])


def _value(case: Rec) -> int:
    cover = case.get("requestedCover") or {}
    return int(cover.get("sumInsured") or (case.get("vehicle") or {}).get("estimatedValue") or (case.get("life") or {}).get("sumAssured") or 0)


async def pool(user: Rec, view: str = "pool", sort: str = "sla") -> Rec:
    """The queue. `pool`: waiting to be picked up. `mine`: picked up by me (or, for the admin, by anyone) and not yet issued.
    `all`: everything the insurer has been sent."""
    if not _is_underwriter(user):
        raise Forbidden("The underwriting queue is for the insurer.")
    store = get_store()
    cfg = await store.read("config")
    customers = {c["id"]: c for c in await store.read("customers")}
    users = {u["id"]: u["displayName"] for u in await store.read("users")}
    extractions = await store.read("extractions")
    rows = []
    cases = [c for c in await store.read("cases") if case_service._visible(user, c)]  # noqa: SLF001 — the same scoping the case list uses
    counts = {"pool": 0, "mine": 0, "all": len(cases)}
    for c in cases:
        mine = c["status"] in WORKING_STATUSES and (is_admin(user) or c.get("assignedUnderwriterUserId") == user["id"])
        counts["pool"] += c["status"] in POOL_STATUSES
        counts["mine"] += mine
        if view == "pool" and c["status"] not in POOL_STATUSES:
            continue
        if view == "mine" and not mine:
            continue
        ex = case_service.latest_extraction(extractions, c)
        sla = case_service.sla_info(c)
        value = _value(c)
        life = product_of(c) == "LIFE"
        flags = []
        limit = cfg["thresholds"].get("makerCheckerSumAssuredAbove" if life else "makerCheckerSumInsuredAbove", 3_000_000)
        if value > limit:
            flags.append("High value")
        if ((c.get("validation") or {}).get("duplicateCheck") or {}).get("duplicateFound"):
            flags.append("Duplicate")
        if ex and ex.get("overallConfidence", 1) < cfg["thresholds"]["makerCheckerConfidenceBelow"] and ex.get("source") != "seeded":
            flags.append("Low confidence")
        started = (c.get("sla") or {}).get("startedAt") or c["updatedAt"]
        rows.append({
            "id": c["id"], "customerName": customers.get(c["customerId"], {}).get("fullName"), "product": product_of(c),
            "subject": subject_label(c), "businessType": c["businessType"], "status": c["status"], "sla": sla,
            "confidence": ex["overallConfidence"] if ex else None, "value": value, "flags": flags, "since": started,
            "assignedTo": users.get(c.get("assignedUnderwriterUserId") or ""), "assignedToId": c.get("assignedUnderwriterUserId"),
            "updatedAt": c["updatedAt"], "priority": c.get("priority", "normal"),
        })
    if sort == "newest" or sort not in SORTS:
        # Newest first: whatever reached the insurer (or changed) most recently is on top.
        rows.sort(key=lambda r: r["updatedAt"] or "", reverse=True)
        return {"view": view, "sort": "newest", "items": rows, "counts": counts}
    key = {
        "sla": lambda r: (r["sla"].get("remainingMinutes") if r["sla"].get("remainingMinutes") is not None else 10**9),
        "confidence": lambda r: (r["confidence"] if r["confidence"] is not None else 2),
        "value": lambda r: -r["value"],
        "age": lambda r: r["since"],
    }[sort if sort in SORTS else "sla"]
    rows.sort(key=key)
    return {"view": view, "sort": sort, "items": rows, "counts": counts}


async def pickup(user: Rec, case_id: str) -> Rec:
    if not _is_underwriter(user):
        raise Forbidden("Only the insurer's underwriters pick cases up.")
    store = get_store()
    async with store.transaction(["cases", "audit"]) as tx:
        case = tx.get("cases", case_id)
        case_service.assert_can_see(user, case)
        if case["status"] != "underwriting_pool":
            if case["status"] in WORKING_STATUSES and case.get("assignedUnderwriterUserId") == user["id"]:
                return {"caseId": case_id, "status": case["status"], "alreadyYours": True}
            raise ApiError("NOT_IN_POOL", "This case is not waiting in the pool.", 409)
        gates = dict(case.get("gates", {}))
        gates["4"] = gate_service._pending()  # noqa: SLF001
        case_state.transition(tx, case_id, "underwriting_review", actor_user_id=user["id"], actor_role=gate_service._persona(user),  # noqa: SLF001
                              event="picked_up", label="Picked up by the underwriter", patch={"assignedUnderwriterUserId": user["id"], "gates": gates})
    return {"caseId": case_id, "status": "underwriting_review"}


async def reassign(user: Rec, case_id: str, to_user_id: str) -> Rec:
    if not _is_underwriter(user):
        raise Forbidden("Only the insurer's underwriters reassign cases.")
    store = get_store()
    async with store.transaction(["cases", "users", "audit"]) as tx:
        case = tx.get("cases", case_id)
        case_service.assert_can_see(user, case)
        if case["status"] not in WORKING_STATUSES:
            raise ApiError("NOT_REASSIGNABLE", "Only a case being underwritten can be handed to someone else.", 409)
        target = tx.try_get("users", to_user_id)
        if not target or "underwriter" not in target.get("roles", []) or "system_admin" in target.get("roles", []):
            raise ApiError("BAD_ASSIGNEE", "Choose an underwriter at the insurer.", 422)
        tx.update("cases", case_id, {"assignedUnderwriterUserId": to_user_id}, action="case.reassign", summary=f"Reassigned to {target['displayName']}")
        tx.write_audit(action="case.reassign", entity_type="case", entity_id=case_id, summary=f"Reassigned to {target['displayName']}",
                       before={"assignedUnderwriterUserId": case.get("assignedUnderwriterUserId")}, after={"assignedUnderwriterUserId": to_user_id})
    return {"caseId": case_id, "assignedUnderwriterUserId": to_user_id}


async def underwriters(user: Rec) -> list[Rec]:
    if not _is_underwriter(user):
        raise Forbidden("The insurer's underwriters only.")
    return [{"id": u["id"], "displayName": u["displayName"], "jobTitle": u.get("jobTitle")} for u in await get_store().read("users")
            if "underwriter" in u.get("roles", []) and "system_admin" not in u.get("roles", []) and u.get("active", True)]


def _signals(case: Rec, preview: Rec, ext: Rec | None) -> list[Rec]:
    v = case.get("validation") or {}
    out: list[Rec] = []
    dup = v.get("duplicateCheck") or {}
    if dup.get("run"):
        out.append({"tone": "danger" if dup.get("duplicateFound") else "ok", "title": "Duplicate check", "detail": dup.get("note") or ""})
    mc = preview.get("makerChecker") or {}
    if mc.get("required"):
        out.append({"tone": "warn", "title": "Flag: second pair of eyes needed", "detail": "; ".join(mc["reasons"])})
    for r in v.get("businessRules", []):
        if r.get("pass") is False:
            out.append({"tone": "danger" if r["severity"] == "blocker" else "warn", "title": r["label"], "detail": r.get("detail") or "",
                        "ruleIds": r.get("ruleIds", [])})
    if ext and ext.get("source") == "fallback":
        out.append({"tone": "warn", "title": "Read in fallback mode", "detail": "AI extraction was unavailable, so the values were not read by AI."})
    return out


async def overview(user: Rec, case_id: str) -> Rec:
    """What the underwriter sees on top of the pack: the tariff price, the flags, the amendments so far, the last quote, any
    referral or re-quote request, and the cached AI briefing."""
    store = get_store()
    case = await case_service.scoped_case(user, case_id)
    if is_customer(user):
        raise Forbidden()
    ext = case_service.latest_extraction(await store.read("extractions"), case)
    prev = await quote_service.preview(case)
    names = {u["id"]: u["displayName"] for u in await store.read("users")}
    quote = quote_service.latest_quote(await store.read("quotes"), case)
    cfg = await store.read("config")
    draft = case.get("quoteDraft")
    draft_view = None
    if draft:
        draft_view = {**draft, **quote_service.draft_state(case, ext), "generatedByName": names.get(draft.get("generatedBy") or "")}
    return {
        "draft": draft_view,
        "preview": prev, "signals": _signals(case, prev, ext), "amendments": quote_service.amendments_of(case),
        "quote": quote, "risk": case.get("riskSummary"), "requote": case.get("requoteRequest"), "referral": case.get("referral"),
        "assignedTo": names.get(case.get("assignedUnderwriterUserId") or ""), "assignedToId": case.get("assignedUnderwriterUserId"),
        "thresholds": {k: cfg["thresholds"][k] for k in ("makerCheckerSumInsuredAbove", "makerCheckerSumAssuredAbove",
                                                       "makerCheckerPremiumAbove", "makerCheckerConfidenceBelow") if k in cfg["thresholds"]},
        "demoSameUserChecker": cfg.get("demo", {}).get("allowSameUserChecker", True),
    }


async def generate_quotes(user: Rec, case_id: str) -> Rec:
    """The underwriter has read the proposal, the documents and the data: rate the risk and show the options. Nothing is issued
    until gate 4 is approved; amending the terms afterwards makes these stale and they are generated again."""
    if not _is_underwriter(user):
        raise Forbidden("Only the insurer's underwriters generate quotes.")
    store = get_store()
    case = await case_service.scoped_case(user, case_id)
    if case["status"] != "underwriting_review":
        raise ApiError("NOT_UNDERWRITING", "Quotes are generated while the case is being underwritten. Pick it up first.", 409)
    if not is_admin(user) and case.get("assignedUnderwriterUserId") not in (None, user["id"]):
        raise Forbidden("This case is assigned to another underwriter.")
    ext = case_service.latest_extraction(await store.read("extractions"), case)
    draft = await quote_service.generate_draft(case, ext)
    now = iso_now()
    record = {**draft, "generatedAt": now, "generatedBy": user["id"]}
    rec = next((o for o in draft["options"] if o.get("recommended")), draft["options"][0] if draft["options"] else None)
    async with store.transaction(["cases", "audit"]) as tx:
        case_state.append_timeline(tx, case_id, actor_user_id=user["id"], actor_role=gate_service._persona(user),  # noqa: SLF001
                                   event="quotes_generated", label=f"Quotes generated by the underwriter ({len(draft['options'])} options)",
                                   meta={"fingerprint": draft["fingerprint"]}, patch={"quoteDraft": record})
        summary = f"{len(draft['options'])} quote options generated"
        if rec:
            summary += f", recommended {inr(rec['breakdown']['totalPayable'])}"
        tx.write_audit(action="quote.generate", entity_type="case", entity_id=case_id, summary=summary,
                       before={}, after={"options": [o["id"] for o in draft["options"]], "fingerprint": draft["fingerprint"]})
    return await overview(user, case_id)


# ---------------------------------------------------------------------------
# Gate 5b: the customer's decision on the final quote
# ---------------------------------------------------------------------------

async def customer_decide(user: Rec, quote_id: str, decision: str, option_id: str | None, comment: str | None) -> Rec:
    if not is_customer(user):
        raise Forbidden("Only the customer accepts or declines a quote.")
    if decision not in ("approve", "reject"):
        raise ApiError("BAD_DECISION", "Accept an option, or decline with a reason.", 422)
    comment = (comment or "").strip() or None
    if decision == "reject" and not comment:
        raise ApiError("COMMENT_REQUIRED", "Tell your broker why, so they can help.", 422)
    store = get_store()
    result: Rec = {}
    async with store.transaction(["cases", "customers", "organisations", "users", "notifications", "quotes", "audit"]) as tx:
        quote = tx.get("quotes", quote_id)
        case = tx.get("cases", quote["caseId"])
        case_service.assert_can_see(user, case)
        if case["status"] != "awaiting_customer_quote" or quote["status"] != "sent_to_customer":
            raise ApiError("QUOTE_NOT_OPEN", "This quote is not waiting for your decision.", 409)
        if quote.get("validUntil") and quote["validUntil"] < iso_now()[:10]:
            raise ApiError("QUOTE_EXPIRED", "This quote has expired. Ask your broker for a new one.", 409)
        now = iso_now()
        gates = dict(case.get("gates", {}))
        g = gates.get("5") or gate_service._pending()  # noqa: SLF001
        customer = tx.get("customers", case["customerId"])
        org = tx.get("organisations", case["organisationId"])
        users = tx.read("users")
        staff = gate_service.broker_ids(users, case) + [u for u in [case.get("assignedUnderwriterUserId")] if u]
        base = dict(ref=case["id"], customer_name=customer["fullName"], broker=org["name"], subject=subject_label(case) or "")
        if decision == "approve":
            option = next((o for o in quote["options"] if o["id"] == option_id), None)
            if option is None:
                raise ApiError("BAD_OPTION", "Choose one of the options on this quote.", 422)
            tx.update("quotes", quote_id, {"status": "customer_approved", "customerDecision": {"optionId": option_id, "at": now, "comment": comment},
                                           "updatedAt": now}, action="quote.accepted", summary=f"{quote_id}: {option['name']} accepted")
            gates["5"] = {**g, "status": "approved", "by": user["id"], "at": now, "comment": comment, "optionId": option_id}
            case_state.transition(tx, case["id"], "pushing_to_core", actor_user_id=user["id"], actor_role="customer", event="quote_accepted",
                                  label=f"Customer accepted {option['name']}", meta={"stage": 5, "quoteId": quote_id, "optionId": option_id},
                                  patch={"gates": gates, "selectedQuoteOptionId": option_id})
            notification_service.notify(tx, "quote_accepted", customer=customer, broker_user_ids=staff,
                                        href_customer=f"/customer/applications/{case['id']}", href_broker=f"/broker/submissions/{case['id']}",
                                        related=("case", case["id"]), option=option["name"], **base)
            tx.write_audit(action="gate.approve", entity_type="case", entity_id=case["id"], summary=f"Customer accepted {option['name']}",
                           before={"status": "awaiting_customer_quote"}, after={"status": "pushing_to_core", "optionId": option_id})
            result = {"startCorePush": True, "caseId": case["id"], "optionId": option_id}
        else:
            tx.update("quotes", quote_id, {"status": "customer_declined", "customerDecision": {"optionId": None, "at": now, "comment": comment},
                                           "updatedAt": now}, action="quote.declined", summary=f"{quote_id} declined")
            gates["5"] = {**gate_service._pending(), "history": [*g.get("history", []), {"status": "declined_by_customer", "by": user["id"], "at": now, "comment": comment}]}  # noqa: SLF001
            case_state.transition(tx, case["id"], "quote_review", actor_user_id=user["id"], actor_role="customer", event="quote_declined",
                                  label="Customer declined the quote", meta={"stage": 5, "quoteId": quote_id, "comment": comment},
                                  patch={"gates": gates})
            notification_service.notify(tx, "quote_declined", customer=None, broker_user_ids=gate_service.broker_ids(users, case),
                                        href_customer=None, href_broker=f"/broker/submissions/{case['id']}", related=("case", case["id"]),
                                        comment=comment, **base)
            tx.write_audit(action="gate.reject", entity_type="case", entity_id=case["id"], summary=f"Customer declined the quote: {comment}",
                           before={"status": "awaiting_customer_quote"}, after={"status": "quote_review"})
            result = {"startCorePush": False, "caseId": case["id"]}
    return {**result, "decision": decision}


def in_underwriting_scope(status: str) -> bool:
    return status in UW_VISIBLE_STATUSES

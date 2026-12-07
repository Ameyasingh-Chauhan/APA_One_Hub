"""The human-in-the-loop gates (docs/07).

Every gate has the same three decisions: Approve, Reject, Modify. This module is the one place a gate decision is taken: it
checks the person may decide, that the gate is open and in sequence, computes the blockers (the server's word, never the
screen's), writes the gate record, the timeline, the audit entry, the notification, and moves the case through `case_state`.

Gates in the order they happen (flow B: the underwriter prices the risk, so the quote comes after underwriting):

    1 Intake            broker       submitted_to_broker               approve -> extraction starts       reject -> awaiting_customer_docs
    2 OCR review        broker       ocr_review                        approve -> proposal_review         reject -> awaiting_customer_docs
    3 Proposal          broker       proposal_review                   approve -> underwriting_pool       reject -> ocr_review
    4 Underwriting      underwriter  underwriting_review, awaiting_checker
                                     accept -> the final quote is produced; quote_review, or awaiting_checker when flagged
                                     reject -> declined (uw_rejected) or referred back (proposal_review)
    5 Final quote       broker, then customer
                                     5a quote_review          send -> awaiting_customer_quote   reject -> re-quote (underwriting_review)
                                     5b awaiting_customer_quote  the customer accepts -> pushing_to_core, or declines -> quote_review
    6 Issuance          underwriter  issuance_review   approve -> payment_pending            reject -> regenerate the documents
    7 Payment link      broker       payment_pending       approve -> the payment request goes to the customer (Phase 7 takes the money)
    8 Claim approval    underwriter  (Phase 8)

"Modify" is not a decision: it records changes on the open gate and leaves it open.
"""

from __future__ import annotations

import copy
import uuid
from datetime import date
from typing import Any

from app.ai import field_sets as fs
from app.core import ApiError, Forbidden, iso_now
from app.money import inr
from app.products import product_of, subject_label
from app.services import case_service, case_state, notification_service, proposal_service, quote_service
from app.services import rating_rules as rr
from app.services.scope import is_admin, is_broker
from app.store.json_store import get_store

Rec = dict[str, Any]

GATES: dict[int, Rec] = {
    1: {"name": "Intake", "subtitle": "Is the document set complete enough to read?", "statuses": ["submitted_to_broker"], "actor": "broker"},
    2: {"name": "OCR review", "subtitle": "Confirm the extracted data before it goes into the proposal", "statuses": ["ocr_review"], "actor": "broker"},
    3: {"name": "Proposal", "subtitle": "Approve the proposal pack that goes to the insurer", "statuses": ["proposal_review"], "actor": "broker"},
    4: {"name": "Underwriting", "subtitle": "Accept the risk and price it, refer it back, or decline it",
        "statuses": ["underwriting_review", "awaiting_checker"], "actor": "underwriter"},
    5: {"name": "Final quote", "subtitle": "Send the insurer's quote to the customer; the customer accepts it",
        "statuses": ["quote_review", "awaiting_customer_quote"], "actor": "broker"},
    6: {"name": "Issuance", "subtitle": "The insurer issues the policy", "statuses": ["issuance_review"], "actor": "underwriter"},
    7: {"name": "Payment link", "subtitle": "Send the payment request to the customer", "statuses": ["payment_pending"], "actor": "broker"},
    8: {"name": "Claim approval", "subtitle": "Approve the settlement", "statuses": [], "actor": "underwriter"},
}
IMPLEMENTED = {1, 2, 3, 4, 5, 6, 7}

# Gate stage -> (status the case is in once the gate is approved, status a reopen returns to)
REOPEN: dict[int, tuple[str, str]] = {2: ("proposal_review", "ocr_review"), 3: ("underwriting_pool", "proposal_review")}


def _pending() -> Rec:
    return {"status": "pending", "by": None, "at": None, "comment": None, "modifications": [], "history": []}


def gate_record(case: Rec, stage: int) -> Rec:
    return case.get("gates", {}).get(str(stage)) or _pending()


def _open_stage(case: Rec) -> int | None:
    for stage, g in GATES.items():
        if case["status"] in g["statuses"]:
            return stage
    return None


def _persona(user: Rec) -> str:
    if user.get("actingAs"):
        return user["actingAs"]
    roles = user.get("roles", [])
    return "underwriter" if "underwriter" in roles and "broker_admin" not in roles else "broker"


def _is_underwriter(user: Rec) -> bool:
    return "underwriter" in user.get("roles", [])


def _reset(g: Rec, *, keep: list[Rec] | None = None) -> Rec:
    """A gate taken back to pending, its earlier decision kept in its history."""
    decided = g.get("status") in ("approved", "rejected", "awaiting_checker")
    hist = [*g.get("history", []), {k: g.get(k) for k in ("status", "by", "at", "comment")}] if decided else g.get("history", [])
    return {**_pending(), "history": hist, "modifications": keep if keep is not None else []}


def _staff_ids(users: list[Rec], role: str, *, exclude: str | None = None) -> list[str]:
    """Real accounts for a role (the admin acts as every role but is not a recipient)."""
    return [u["id"] for u in users if role in u.get("roles", []) and "system_admin" not in u.get("roles", []) and u.get("active", True)
            and u["id"] != exclude]


def broker_ids(users: list[Rec], case: Rec) -> list[str]:
    return [u["id"] for u in users if "broker_admin" in u.get("roles", []) and "system_admin" not in u.get("roles", [])
            and u.get("organisationId") == case["organisationId"] and u.get("active", True)]


# ---------------------------------------------------------------------------
# Blockers: what stops Approve (authoritative, shown beside the button)
# ---------------------------------------------------------------------------

def blockers_for(case: Rec, stage: int, docs: list[Rec], extraction: Rec | None, quote: Rec | None = None) -> list[str]:
    v = case.get("validation") or {}
    if stage == 1:
        out = []
        if not any(d.get("classifiedAs") for d in docs if not d.get("superseded")):
            out.append("Add at least one document and let it be recognised")
        return out
    if stage in (6, 7):
        return []
    if stage == 5:
        if case["status"] != "quote_review":
            return []
        if quote is None or quote["status"] != "issued":
            return ["There is no quote from the underwriter to send"]
        return []
    if extraction is None:
        return ["Extraction has not finished yet"]
    fields = {f["path"]: f for f in extraction.get("fields", [])}
    out = []
    open_mismatches = [m for m in extraction.get("mismatches", []) if not m.get("resolved")]
    for m in open_mismatches:
        out.append(f"{m['label']} differs between documents: choose the right one")
    untouched = [p for p in (v.get("lowConfidence") or {}).get("block", [])
                 if not (fields.get(p) or {}).get("corrected") and not (fields.get(p) or {}).get("confirmed")]
    for p in untouched:
        out.append(f"{fields[p]['label'] if p in fields else p} is below the confidence floor: confirm or correct it")
    if stage == 2:
        # The cross-document blocker is already spelled out field by field above.
        out += [b for b in v.get("blockers", []) if not b.startswith("Cross-document fields match")]
    if stage == 3:
        missing = [fs.CANON[p].label if p in fs.CANON else p for p in v.get("mandatoryFieldsMissing", [])]
        if missing:
            out.append("Required by the insurer and not filled in: " + ", ".join(missing))
        out += [b for b in v.get("blockers", []) if b.startswith(("Declaration", "Proposal form signed", "Entry age", "Beneficiary"))]
        if not missing:
            pb = proposal_service.blocker(case, extraction)
            if pb:
                out.append(pb)
    if stage == 4 and case["status"] == "underwriting_review":
        # The underwriter cannot fix the data, so anything the broker was meant to clear is a reason to send it back.
        if (v.get("duplicateCheck") or {}).get("duplicateFound"):
            out.append("An active policy already exists for this risk: refer it back or decline it")
        out += [b for b in v.get("blockers", []) if not b.startswith("Cross-document fields match")]
        try:
            quote_service.pricing_input(case, quote_service.vals_of(extraction), quote_service.amendments_of(case))
        except rr.RatingError as e:
            out.append(f"It cannot be priced yet: {e.message}")
        else:
            ds = quote_service.draft_state(case, extraction)
            if not ds["generated"]:
                out.append("Generate the quotes first, so you can see what is issued")
            elif ds["stale"]:
                out.append("The terms or the data changed after the quotes were generated: generate them again")
    return list(dict.fromkeys(out))


def _can_decide(user: Rec, case: Rec, stage: int) -> bool:
    actor = GATES[stage]["actor"]
    if stage == 4:
        if not _is_underwriter(user):
            return False
        # The case is the picker-up's to decide; the admin may act for anyone.
        assigned = case.get("assignedUnderwriterUserId")
        return is_admin(user) or assigned in (None, user["id"]) or case["status"] == "awaiting_checker"
    if actor == "broker":
        return is_broker(user)
    return is_admin(user) or _is_underwriter(user)


def _mc_view(mc: Rec | None, names: dict[str, str]) -> Rec | None:
    if not mc:
        return None
    return {**mc, "makerName": names.get(((mc.get("maker") or {}).get("by")) or ""), "checkerName": names.get(((mc.get("checker") or {}).get("by")) or "")}


async def gates_view(user: Rec, case_id: str) -> Rec:
    store = get_store()
    case = await case_service.scoped_case(user, case_id)
    docs = [d for d in await store.read("documents") if d.get("caseId") == case_id]
    ext = case_service.latest_extraction(await store.read("extractions"), case)
    quote = quote_service.latest_quote(await store.read("quotes"), case)
    open_stage = _open_stage(case)
    names = {u["id"]: u["displayName"] for u in await store.read("users")}
    rows = []
    for stage, meta in GATES.items():
        g = gate_record(case, stage)
        is_open = stage == open_stage and stage in IMPLEMENTED and not (stage == 7 and g.get("status") == "approved")
        phase = None
        if stage == 4:
            phase = "checker" if case["status"] == "awaiting_checker" else "maker"
        if stage == 5:
            phase = "customer" if case["status"] == "awaiting_customer_quote" else "broker"
        can = is_open and _can_decide(user, case, stage) and not (stage == 5 and phase == "customer")
        rows.append({
            "stage": stage, "name": meta["name"], "subtitle": meta["subtitle"], "actor": meta["actor"], "phase": phase,
            "status": g.get("status", "pending"), "by": g.get("by"), "byName": names.get(g.get("by") or ""), "at": g.get("at"),
            "comment": g.get("comment"),
            "modifications": g.get("modifications", []), "requestedItems": g.get("requestedItems", []),
            "history": g.get("history", []), "open": is_open, "canDecide": can,
            "blockers": blockers_for(case, stage, docs, ext, quote) if is_open else [],
            "makerChecker": _mc_view(g.get("makerChecker"), names),
            "canReopen": stage in REOPEN and g.get("status") == "approved" and case["status"] == REOPEN[stage][0] and is_broker(user),
        })
    return {"caseId": case_id, "status": case["status"], "openStage": open_stage, "gates": rows,
            "assignedUnderwriterUserId": case.get("assignedUnderwriterUserId"),
            "assignedUnderwriterName": names.get(case.get("assignedUnderwriterUserId") or "")}


# ---------------------------------------------------------------------------
# Decisions
# ---------------------------------------------------------------------------

async def decide(user: Rec, case_id: str, stage: int, decision: str, *, comment: str | None = None,
                 requested_items: list[str] | None = None, outcome: str | None = None) -> Rec:
    if stage not in GATES:
        raise ApiError("UNKNOWN_GATE", f"There is no gate {stage}.", 404)
    if stage not in IMPLEMENTED:
        raise ApiError("GATE_NOT_BUILT", f"{GATES[stage]['name']} arrives in a later build phase.", 501)
    if decision not in ("approve", "reject"):
        raise ApiError("BAD_DECISION", "A gate decision is approve or reject. Modify is recorded separately.", 422)
    comment = (comment or "").strip() or None
    if decision == "reject" and not comment:
        raise ApiError("COMMENT_REQUIRED", "Say why you are rejecting. The reason goes to whoever has to act on it.", 422)
    if stage == 4 and decision == "reject" and outcome not in (None, "decline", "refer", "return"):
        raise ApiError("BAD_OUTCOME", "Decline, refer back to the broker, or (for the checker) return to the maker.", 422)
    if stage == 3 and decision == "reject" and outcome not in (None, "return", "ask_customer"):
        raise ApiError("BAD_OUTCOME", "Send the proposal back to OCR review, or ask the customer for a document or information.", 422)

    store = get_store()
    cfg = await store.read("config")
    rcfg = await quote_service.rated_config()
    result: Rec = {}
    async with store.transaction(["cases", "customers", "organisations", "documents", "extractions", "users", "notifications",
                                  "quotes", "counters", "policies", "debit_notes", "audit"]) as tx:
        case = tx.get("cases", case_id)
        case_service.assert_can_see(user, case)
        if stage == 5 and case["status"] == "awaiting_customer_quote":
            raise ApiError("WAITING_FOR_CUSTOMER", "The quote has been sent. It is the customer's decision now.", 409)
        if not _can_decide(user, case, stage):
            if stage == 4 and _is_underwriter(user):
                raise Forbidden("This case is assigned to another underwriter.")
            raise Forbidden(f"The {GATES[stage]['name'].lower()} gate is decided by the {GATES[stage]['actor']}.")
        # --- the gate must be open, and every earlier gate must be approved -------------------------------------------
        if case["status"] not in GATES[stage]["statuses"]:
            behind = [s for s in range(1, stage) if gate_record(case, s).get("status") != "approved"]
            if behind and (_open_stage(case) or 0) < stage:
                raise ApiError("GATE_OUT_OF_SEQUENCE", f"Gate {behind[0]} ({GATES[behind[0]]['name']}) has to be decided first.", 409)
            raise ApiError("GATE_NOT_OPEN", f"The {GATES[stage]['name'].lower()} gate is not open for this case "
                           f"(it is {case_state.STATES[case['status']]['label'].lower()}).", 409)
        docs = [d for d in tx.read("documents") if d.get("caseId") == case_id]
        ext = case_service.latest_extraction(tx.read("extractions"), case)
        quote = quote_service.latest_quote(tx.read("quotes"), case)
        g = gate_record(case, stage)
        now = iso_now()
        role = _persona(user)
        users = tx.read("users")
        customer = tx.get("customers", case["customerId"])
        org = tx.get("organisations", case["organisationId"])
        subject = subject_label(case) or ""
        base = dict(ref=case_id, customer_name=customer["fullName"], broker=org["name"], subject=subject)

        if decision == "approve":
            blockers = blockers_for(case, stage, docs, ext, quote)
            if blockers:
                raise ApiError("GATE_BLOCKED", "Approve is blocked: " + blockers[0], 409)

        if stage == 4:
            _decide_underwriting(tx, user, case, g, decision, comment, outcome, ext, cfg, rcfg, users, role, now, base)

        elif stage == 5:
            _decide_quote_broker(tx, user, case, g, decision, comment, quote, users, role, now, base)

        elif stage == 6:
            result = _decide_issuance(tx, user, case, g, decision, comment, users, role, now, base)

        elif stage == 7:
            _decide_payment_link(tx, user, case, g, decision, comment, customer, role, now, base)

        elif decision == "approve":
            record = {**g, "status": "approved", "by": user["id"], "at": now, "comment": comment, "requestedItems": []}
            gates = {**case.get("gates", {}), str(stage): record}
            if stage == 1:
                # Approving the document set is what starts the reading. The router starts the run once this commits.
                tx.update("cases", case_id, {"gates": gates}, action="gate.approve", summary="Intake approved")
                tx.write_audit(action="gate.approve", entity_type="case", entity_id=case_id, summary="Document set approved",
                               before={"status": case["status"]}, after={"gate1": "approved"})
                result = {"startExtraction": True}
            elif stage == 2:
                case_state.transition(tx, case_id, "proposal_review", actor_user_id=user["id"], actor_role=role,
                                      event="gate_approved", label="Extracted data confirmed", meta={"stage": 2, "comment": comment},
                                      patch={"gates": gates, "stage": 3})
            elif stage == 3:
                sla = {"startedAt": now, "targetMinutes": cfg["sla"]["underwritingMinutes"], "breached": False, "pausedForBrokerInput": False}
                case_state.transition(tx, case_id, "underwriting_pool", actor_user_id=user["id"], actor_role=role,
                                      event="gate_approved", label="Proposal pack submitted to underwriting",
                                      meta={"stage": 3, "comment": comment},
                                      patch={"gates": gates, "sla": sla, "stage": 4,
                                             "proposal": proposal_service.mark_submitted(case, now)})
                notification_service.notify(
                    tx, "proposal_submitted", customer=None, broker_user_ids=_staff_ids(users, "underwriter"), href_customer=None,
                    href_broker=f"/underwriter/cases/{case_id}", related=("case", case_id), **base)
            if stage in (2, 3):
                tx.write_audit(action="gate.approve", entity_type="case", entity_id=case_id, summary=f"{GATES[stage]['name']} approved",
                               before={"status": case["status"]}, after={"gate": stage, "decision": "approved"})
        else:
            record = {**g, "status": "rejected", "by": user["id"], "at": now, "comment": comment, "requestedItems": requested_items or []}
            gates = {**case.get("gates", {}), str(stage): record}
            # Intake and OCR review always go back to the customer; at the proposal the broker chooses (outcome "ask_customer").
            if stage in (1, 2) or outcome == "ask_customer":
                items = requested_items or []
                case_state.transition(tx, case_id, "awaiting_customer_docs", actor_user_id=user["id"], actor_role=role,
                                      event="documents_requested", label="Documents requested from the customer",
                                      meta={"stage": stage, "items": items, "comment": comment},
                                      patch={"gates": gates, "requestedItems": items, "requestComment": comment, "requestFromStage": stage})
                notification_service.notify(
                    tx, "documents_requested", customer=customer, broker_user_ids=[], href_customer=f"/customer/applications/{case_id}",
                    href_broker=None, related=("case", case_id), ref=case_id, broker=org["name"],
                    items=", ".join(_item_label(case, k) for k in items) or comment or "more information", subject=subject)
            else:
                case_state.transition(tx, case_id, "ocr_review", actor_user_id=user["id"], actor_role=role,
                                      event="gate_rejected", label="Proposal returned to OCR review",
                                      meta={"stage": 3, "comment": comment}, patch={"gates": gates, "stage": 2})
            tx.write_audit(action="gate.reject", entity_type="case", entity_id=case_id, summary=f"{GATES[stage]['name']} rejected: {comment}",
                           before={"status": case["status"]}, after={"gate": stage, "decision": "rejected"})
    if result.get("rerender"):
        from app.services import policy_service
        await policy_service.rerender(result.pop("rerender"))
    try:
        view = await gates_view(user, case_id)
    except Forbidden:
        # The decision moved the case out of this person's sight (an underwriter referring it back to the broker).
        view = {"caseId": case_id, "status": (await store.get("cases", case_id))["status"], "openStage": None, "gates": [],
                "assignedUnderwriterUserId": None, "assignedUnderwriterName": None}
    return {**result, "decision": decision, "stage": stage, "gates": view}


def _decide_issuance(tx: Any, user: Rec, case: Rec, g: Rec, decision: str, comment: str | None, users: list[Rec], role: str, now: str, base: Rec) -> Rec:
    """Gate 6: the insurer issues the policy (the documents go to the broker), or asks for them to be regenerated."""
    case_id = case["id"]
    policy = tx.get("policies", case["policyId"])
    note = tx.get("debit_notes", policy["debitNoteId"])
    if decision == "approve":
        record = {**g, "status": "approved", "by": user["id"], "at": now, "comment": comment}
        tx.update("policies", policy["id"], {"status": "pending_payment", "issuedAt": now, "issuedBy": user["id"], "updatedAt": now},
                  action="policy.issued", summary=f"{policy['id']} issued")
        # APA's own payment link (the payee is the insurer: Insurance Act s.64VB). The broker forwards it to the customer at gate 7.
        insurer_link = {"token": uuid.uuid4().hex[:12], "url": f"/customer/pay/{note['id']}", "payee": "ACMA Insurance", "gateway": "APA payment gateway",
                        "amount": note["grossAmount"], "dueDate": note["dueDate"], "createdAt": now, "createdBy": user["id"]}
        tx.update("debit_notes", note["id"], {"status": "issued", "issuedAt": now, "insurerLink": insurer_link, "payee": "ACMA Insurance"},
                  action="debit_note.issued", summary=f"{note['id']} issued with APA's payment link")
        case_state.transition(tx, case_id, "payment_pending", actor_user_id=user["id"], actor_role=role, event="gate_approved",
                              label=f"Policy {policy['id']} issued by the insurer; APA's payment link is ready for the broker to forward",
                              meta={"stage": 6, "policyId": policy["id"], "debitNoteId": note["id"], "comment": comment},
                              patch={"gates": {**case.get("gates", {}), "6": record}, "stage": 7})
        notification_service.notify(tx, "policy_issued", customer=None, broker_user_ids=broker_ids(users, case), href_customer=None,
                                    href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), policy=policy["id"], debit_note=note["id"], **base)
        tx.write_audit(action="gate.approve", entity_type="case", entity_id=case_id, summary=f"Policy {policy['id']} issued",
                       before={"status": "issuance_review"}, after={"status": "payment_pending", "policyId": policy["id"], "debitNoteId": note["id"]})
        return {"rerender": policy["id"]}
    history = [*g.get("history", []), {"status": "rejected", "by": user["id"], "at": now, "comment": comment}]
    gates = {**case.get("gates", {}), "6": {**_pending(), "history": history}}
    case_state.transition(tx, case_id, "generating_policy", actor_user_id=user["id"], actor_role=role, event="gate_rejected",
                          label=f"Documents sent back for regeneration: {comment}", meta={"stage": 6, "comment": comment}, patch={"gates": gates, "stage": 6})
    notification_service.notify(tx, "policy_reissue", customer=None, broker_user_ids=broker_ids(users, case), href_customer=None,
                                href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), comment=comment, **base)
    tx.write_audit(action="gate.reject", entity_type="case", entity_id=case_id, summary=f"Policy documents regeneration requested: {comment}",
                   before={"status": "issuance_review"}, after={"status": "generating_policy"})
    return {"startIssue": True}


def _decide_payment_link(tx: Any, user: Rec, case: Rec, g: Rec, decision: str, comment: str | None, customer: Rec, role: str, now: str, base: Rec) -> None:
    """Gate 7: the broker forwards APA's payment link to the customer (the customer pays APA directly), or holds it back."""
    case_id = case["id"]
    policy = tx.get("policies", case["policyId"])
    note = tx.get("debit_notes", policy["debitNoteId"])
    if decision == "approve":
        if g.get("status") == "approved":
            raise ApiError("ALREADY_SENT", "The payment link has already been sent.", 409)
        il = note.get("insurerLink") or {}
        link = {"token": il.get("token") or uuid.uuid4().hex[:12], "url": il.get("url") or f"/customer/pay/{note['id']}", "payee": "ACMA Insurance",
                "sentAt": now, "sentBy": user["id"], "amount": note["grossAmount"], "dueDate": note["dueDate"],
                "message": note.get("linkMessage") or comment}
        tx.update("debit_notes", note["id"], {"paymentLink": link, "status": "awaiting_payment"}, action="debit_note.link_sent", summary=f"APA's payment link forwarded for {note['id']}")
        record = {**g, "status": "approved", "by": user["id"], "at": now, "comment": comment}
        tx.update("cases", case_id, {"gates": {**case.get("gates", {}), "7": record}}, action="gate.approve", summary="Payment link sent")
        notification_service.notify(
            tx, "payment_link_sent", customer=customer, broker_user_ids=[user["id"]], href_customer=f"/customer/pay/{note['id']}",
            href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), policy=policy["id"], amount=inr(note["grossAmount"]),
            due=f"{date.fromisoformat(note['dueDate']):%d %b %Y}", message=link["message"] or "", **{k: v for k, v in base.items() if k != "customer_name"},
            customer_name=base["customer_name"])
        tx.write_audit(action="gate.approve", entity_type="case", entity_id=case_id, summary=f"Payment link sent for {note['id']}",
                       before={"gate7": g.get("status")}, after={"gate7": "approved", "amount": note["grossAmount"]})
        return
    record = {**g, "status": "rejected", "by": user["id"], "at": now, "comment": comment}
    tx.update("cases", case_id, {"gates": {**case.get("gates", {}), "7": record}}, action="gate.reject", summary=f"Payment link held: {comment}")
    tx.write_audit(action="gate.reject", entity_type="case", entity_id=case_id, summary=f"Payment link held back: {comment}",
                   before={"gate7": g.get("status")}, after={"gate7": "rejected"})


def _decide_underwriting(tx: Any, user: Rec, case: Rec, g: Rec, decision: str, comment: str | None, outcome: str | None, ext: Rec | None,
                         cfg: Rec, rcfg: Rec, users: list[Rec], role: str, now: str, base: Rec) -> None:
    case_id = case["id"]
    gates = dict(case.get("gates", {}))
    bids = broker_ids(users, case)

    # ---- the checker ------------------------------------------------------------------------------------------------
    if case["status"] == "awaiting_checker":
        mc = g.get("makerChecker") or {}
        maker = (mc.get("maker") or {}).get("by")
        same = maker == user["id"]
        if same and not cfg.get("demo", {}).get("allowSameUserChecker", True):
            raise Forbidden("A different person has to check this decision.")
        quote = next((q for q in tx.read("quotes") if q["id"] == g.get("quoteId")), None)
        checker = {"by": user["id"], "at": now, "decision": decision, "comment": comment, "sameAsMaker": same}
        if decision == "approve":
            gates["4"] = {**g, "status": "approved", "by": user["id"], "at": now, "comment": comment, "makerChecker": {**mc, "checker": checker}}
            if quote:
                tx.update("quotes", quote["id"], {"status": "issued", "updatedAt": now}, action="quote.issued", summary=f"{quote['id']} issued")
            case_state.transition(tx, case_id, "quote_review", actor_user_id=user["id"], actor_role=role, event="gate_approved",
                                  label="Underwriting approved by the checker; quote issued",
                                  meta={"stage": 4, "checker": True, "comment": comment, "quoteId": g.get("quoteId")}, patch={"gates": gates, "stage": 5})
            notification_service.notify(tx, "quote_issued", customer=None, broker_user_ids=bids, href_customer=None,
                                        href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), **base)
            tx.write_audit(action="gate.approve", entity_type="case", entity_id=case_id, summary="Underwriting approved by the checker",
                           before={"status": "awaiting_checker"}, after={"status": "quote_review", "checker": user["id"]})
        else:
            if quote:
                tx.update("quotes", quote["id"], {"status": "superseded", "updatedAt": now}, action="quote.superseded",
                          summary=f"{quote['id']} withdrawn by the checker")
            m = mc.get("maker") or {}
            history = [*g.get("history", []), {"status": "returned_by_checker", "by": m.get("by"), "at": m.get("at"), "comment": m.get("comment"),
                                               "checkerComment": comment, "checkerBy": user["id"]}]
            gates["4"] = {**_pending(), "history": history, "modifications": g.get("modifications", [])}
            case_state.transition(tx, case_id, "underwriting_review", actor_user_id=user["id"], actor_role=role, event="gate_rejected",
                                  label="Checker returned the decision to the maker", meta={"stage": 4, "comment": comment}, patch={"gates": gates})
            tx.write_audit(action="gate.reject", entity_type="case", entity_id=case_id, summary=f"Checker returned it: {comment}",
                           before={"status": "awaiting_checker"}, after={"status": "underwriting_review"})
        return

    # ---- the underwriter (maker) -----------------------------------------------------------------------------------
    if decision == "approve":
        amendments = quote_service.amendments_from_mods(g.get("modifications", []))
        draft = case.get("quoteDraft") or {}
        if draft.get("options") and not quote_service.draft_state(case, ext)["stale"]:
            # Issue exactly the options the underwriter generated and looked at.
            options = copy.deepcopy(draft["options"])
        else:
            try:
                inp = quote_service.pricing_input(case, quote_service.vals_of(ext), amendments)
                options = quote_service.options_for(case, rcfg, inp)
            except (rr.RatingError, ValueError) as e:
                raise ApiError("CANNOT_PRICE", f"It cannot be priced: {getattr(e, 'message', str(e))}", 409) from e
            quote_service.apply_amendments(options, amendments)
        mc = quote_service.maker_checker(case, options, case.get("validation"), ext, cfg, quote_service.is_amended(amendments))
        maker = {"by": user["id"], "at": now, "decision": "approve", "comment": comment}
        if mc["required"]:
            quote = quote_service.new_quote(tx, case, user, options, amendments, rcfg, cfg, "pending_checker", mc)
            gates["4"] = {**g, "status": "awaiting_checker", "by": user["id"], "at": now, "comment": comment, "quoteId": quote["id"],
                          "makerChecker": {"required": True, "reasons": mc["reasons"], "maker": maker, "checker": None}}
            case_state.transition(tx, case_id, "awaiting_checker", actor_user_id=user["id"], actor_role=role, event="maker_accepted",
                                  label="Risk accepted by the underwriter; waiting for a checker",
                                  meta={"stage": 4, "reasons": mc["reasons"], "quoteId": quote["id"]},
                                  patch={"gates": gates, "uwAmendments": amendments})
            notification_service.notify(tx, "checker_needed", customer=None,
                                        broker_user_ids=_staff_ids(users, "underwriter", exclude=user["id"]), href_customer=None,
                                        href_broker=f"/underwriter/cases/{case_id}", related=("case", case_id),
                                        reasons="; ".join(mc["reasons"]), **base)
        else:
            quote = quote_service.new_quote(tx, case, user, options, amendments, rcfg, cfg, "issued", mc)
            gates["4"] = {**g, "status": "approved", "by": user["id"], "at": now, "comment": comment, "quoteId": quote["id"],
                          "makerChecker": {"required": False, "reasons": [], "maker": maker, "checker": None}}
            case_state.transition(tx, case_id, "quote_review", actor_user_id=user["id"], actor_role=role, event="gate_approved",
                                  label="Risk accepted by the underwriter; quote issued", meta={"stage": 4, "comment": comment, "quoteId": quote["id"]},
                                  patch={"gates": gates, "stage": 5, "uwAmendments": amendments})
            notification_service.notify(tx, "quote_issued", customer=None, broker_user_ids=bids, href_customer=None,
                                        href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), **base)
        tx.write_audit(action="gate.approve", entity_type="case", entity_id=case_id, summary="Underwriting accepted",
                       before={"status": case["status"]}, after={"gate": 4, "quoteId": quote["id"], "makerChecker": mc["required"]})
        return

    # reject: decline, or refer back to the broker
    if outcome == "refer":
        gates["4"] = _reset(g)
        gates["3"] = _reset(gate_record(case, 3))
        case_state.transition(tx, case_id, "proposal_review", actor_user_id=user["id"], actor_role=role, event="gate_rejected",
                              label=f"Underwriter needs more: {comment}", meta={"stage": 4, "outcome": "refer", "comment": comment},
                              patch={"gates": gates, "stage": 3, "assignedUnderwriterUserId": None,
                                     "referral": {"comment": comment, "by": user["id"], "at": now}})
        notification_service.notify(tx, "uw_referred", customer=None, broker_user_ids=bids, href_customer=None,
                                    href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), comment=comment, **base)
    else:
        gates["4"] = {**g, "status": "rejected", "by": user["id"], "at": now, "comment": comment}
        case_state.transition(tx, case_id, "uw_rejected", actor_user_id=user["id"], actor_role=role, event="gate_rejected",
                              label=f"Declined by the underwriter: {comment}", meta={"stage": 4, "outcome": "decline", "comment": comment},
                              patch={"gates": gates})
        notification_service.notify(tx, "uw_declined", customer=None, broker_user_ids=bids, href_customer=None,
                                    href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), comment=comment, **base)
    tx.write_audit(action="gate.reject", entity_type="case", entity_id=case_id, summary=f"Underwriting {outcome or 'decline'}: {comment}",
                   before={"status": case["status"]}, after={"gate": 4, "outcome": outcome or "decline"})


def apply_requested_changes(case: Rec, changes: list[Rec]) -> Rec:
    """The broker's requested changes at the quote gate land on the case so the underwriter re-prices from them."""
    cover = dict(case.get("requestedCover") or {})
    life = dict(case.get("life") or {})
    for c in changes:
        p, after = c.get("path"), c.get("after")
        if p in ("cover.sumInsured", "life.sumAssured") and after not in (None, ""):
            n = int(float(str(after).replace(",", "")))
            if product_of(case) == "LIFE":
                life["sumAssured"] = n
            cover["sumInsured"] = n
        elif p in ("cover.extras", "life.riders") and isinstance(after, list):
            cover["extras"] = after
            if product_of(case) == "LIFE":
                life["riders"] = after
    patch: Rec = {"requestedCover": cover}
    if life:
        patch["life"] = life
    return patch


def _decide_quote_broker(tx: Any, user: Rec, case: Rec, g: Rec, decision: str, comment: str | None, quote: Rec | None, users: list[Rec],
                         role: str, now: str, base: Rec) -> None:
    case_id = case["id"]
    gates = dict(case.get("gates", {}))
    if decision == "approve":
        assert quote is not None
        n = len(quote["options"])
        tx.update("quotes", quote["id"], {"status": "sent_to_customer", "sentAt": now, "coveringNote": comment, "updatedAt": now,
                                          "sentBy": user["id"]}, action="quote.sent", summary=f"{quote['id']} sent to the customer")
        gates["5"] = {**g, "status": "awaiting_customer", "by": None, "at": None, "comment": None, "quoteId": quote["id"],
                      "brokerApproval": {"by": user["id"], "at": now, "note": comment}}
        case_state.transition(tx, case_id, "awaiting_customer_quote", actor_user_id=user["id"], actor_role=role, event="quote_sent",
                              label="Quote sent to the customer", meta={"stage": 5, "quoteId": quote["id"], "note": comment},
                              patch={"gates": gates, "stage": 5})
        customer = tx.get("customers", case["customerId"])
        notification_service.notify(tx, "quote_sent", customer=customer, broker_user_ids=[], href_customer=f"/customer/applications/{case_id}",
                                    href_broker=None, related=("case", case_id), options=f"{n} option{'s' if n != 1 else ''}",
                                    valid_until=quote["validUntil"], **{k: v for k, v in base.items() if k != "customer_name"})
        tx.write_audit(action="gate.approve", entity_type="case", entity_id=case_id, summary="Final quote sent to the customer",
                       before={"status": "quote_review"}, after={"status": "awaiting_customer_quote", "quoteId": quote["id"]})
        return
    # reject: ask the underwriter to re-quote
    changes = [m for m in g.get("modifications", []) if m.get("path")]
    if quote:
        tx.update("quotes", quote["id"], {"status": "superseded", "updatedAt": now}, action="quote.superseded", summary=f"{quote['id']} withdrawn for a re-quote")
    gates["5"] = {**_pending(), "history": [*g.get("history", []), {"status": "requote_requested", "by": user["id"], "at": now, "comment": comment}]}
    gates["4"] = _reset(gate_record(case, 4), keep=gate_record(case, 4).get("modifications", []))
    patch = {"gates": gates, "stage": 4, "requoteRequest": {"comment": comment, "changes": changes, "by": user["id"], "at": now},
             **apply_requested_changes(case, changes)}
    case_state.transition(tx, case_id, "underwriting_review", actor_user_id=user["id"], actor_role=role, event="gate_rejected",
                          label=f"Re-quote requested: {comment}", meta={"stage": 5, "comment": comment, "changes": len(changes)}, patch=patch)
    uw = [case.get("assignedUnderwriterUserId")] if case.get("assignedUnderwriterUserId") else _staff_ids(users, "underwriter")
    notification_service.notify(tx, "requote_requested", customer=None, broker_user_ids=[u for u in uw if u], href_customer=None,
                                href_broker=f"/underwriter/cases/{case_id}", related=("case", case_id), comment=comment, **base)
    tx.write_audit(action="gate.reject", entity_type="case", entity_id=case_id, summary=f"Re-quote requested: {comment}",
                   before={"status": "quote_review"}, after={"status": "underwriting_review"})


def _item_label(case: Rec, key: str) -> str:
    for c in case.get("checklist", []):
        if c["key"] == key:
            return c["label"]
    return key.replace("_", " ")


async def record_modification(user: Rec, case_id: str, stage: int, changes: list[Rec]) -> Rec:
    """Modify: record changes on the open gate. It is preparation for a decision, not a decision."""
    if stage not in IMPLEMENTED:
        raise ApiError("GATE_NOT_BUILT", f"{GATES[stage]['name']} arrives in a later build phase.", 501)
    if stage == 6:
        from app.services import policy_service
        await policy_service.edit_wording(user, case_id, changes)
        return await gates_view(user, case_id)
    store = get_store()
    async with store.transaction(["cases", "policies", "debit_notes", "audit"]) as tx:
        case = tx.get("cases", case_id)
        case_service.assert_can_see(user, case)
        if not _can_decide(user, case, stage):
            raise Forbidden("Only the person who decides this gate can modify it.")
        if stage == 7:
            if case["status"] != "payment_pending":
                raise ApiError("GATE_NOT_OPEN", "That gate is not open.", 409)
            from app.services import policy_service
            mods = await policy_service.update_payment_terms(tx, case, user, changes)
            g7 = gate_record(case, 7)
            tx.update("cases", case_id, {"gates": {**case.get("gates", {}), "7": {**g7, "modifications": [*g7.get("modifications", []), *mods]}}},
                      action="gate.modify", summary=f"{len(mods)} change(s) recorded on Payment link")
            tx.write_audit(action="gate.modify", entity_type="case", entity_id=case_id, summary=f"Payment link: {len(mods)} change(s)", before={}, after={"changes": mods})
            return await gates_view(user, case_id)
        if case["status"] not in GATES[stage]["statuses"] or (stage == 5 and case["status"] != "quote_review") \
                or (stage == 4 and case["status"] != "underwriting_review"):
            raise ApiError("GATE_NOT_OPEN", "That gate is not open.", 409)
        if stage in (4, 5):
            for c in changes:
                if not (c.get("reason") or "").strip():
                    raise ApiError("REASON_REQUIRED", "Every change needs a reason. It is recorded with the change.", 422)
        g = gate_record(case, stage)
        now = iso_now()
        added = [{"path": c.get("path"), "before": c.get("before"), "after": c.get("after"), "reason": c.get("reason"),
                  "by": user["id"], "at": now} for c in changes]
        mods = [*g.get("modifications", []), *added]
        extra: Rec = {}
        if stage == 4:
            extra["uwAmendments"] = quote_service.amendments_from_mods(mods)    # validates the loading before anything is stored
        record = {**g, "modifications": mods}
        tx.update("cases", case_id, {"gates": {**case.get("gates", {}), str(stage): record}, **extra}, action="gate.modify",
                  summary=f"{len(added)} change(s) recorded on {GATES[stage]['name']}")
        tx.write_audit(action="gate.modify", entity_type="case", entity_id=case_id,
                       summary=f"{GATES[stage]['name']}: {len(added)} change(s) recorded", before={}, after={"changes": added})
    return await gates_view(user, case_id)


async def reopen(user: Rec, case_id: str, stage: int, comment: str | None) -> Rec:
    """Take a decided gate back, while the next party has not picked the case up. Audited."""
    if stage not in REOPEN:
        raise ApiError("NOT_REOPENABLE", f"{GATES.get(stage, {}).get('name', 'That gate')} cannot be reopened.", 409)
    if not is_broker(user):
        raise Forbidden("Only the broker reopens a gate.")
    if not (comment or "").strip():
        raise ApiError("COMMENT_REQUIRED", "Say why you are reopening it.", 422)
    store = get_store()
    async with store.transaction(["cases", "audit"]) as tx:
        case = tx.get("cases", case_id)
        case_service.assert_can_see(user, case)
        frm, to = REOPEN[stage]
        g = gate_record(case, stage)
        if g.get("status") != "approved" or case["status"] != frm:
            raise ApiError("NOT_REOPENABLE", "It is too late to reopen this gate: the case has moved on.", 409)
        history = [*g.get("history", []), {k: g.get(k) for k in ("status", "by", "at", "comment")} | {"reopenedBy": user["id"], "reopenedAt": iso_now(),
                                                                                                    "reopenReason": comment.strip()}]
        record = {**_pending(), "history": history, "modifications": g.get("modifications", [])}
        case_state.transition(tx, case_id, to, actor_user_id=user["id"], actor_role=_persona(user), event="gate_reopened",
                              label=f"{GATES[stage]['name']} reopened: {comment.strip()}", meta={"stage": stage},
                              patch={"gates": {**case.get("gates", {}), str(stage): record}, "stage": stage})
        tx.write_audit(action="gate.reopen", entity_type="case", entity_id=case_id, summary=f"{GATES[stage]['name']} reopened: {comment.strip()}",
                       before={"status": frm}, after={"status": to})
    return await gates_view(user, case_id)


def product_label(case: Rec) -> str:
    return "Life" if product_of(case) == "LIFE" else "Motor"

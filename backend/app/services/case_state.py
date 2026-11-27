"""The case state machine (docs/07 §3) — the ONLY place a case's status may change.

`STATES` is a plain dict of `{ status: { next: [...], gate: n|None, actor: ... } }`; it is
exported to the frontend (`GET /api/admin/state-machine`) so the flow diagram is generated
from it instead of duplicated. Every move goes through `transition()`, which validates the
move and writes the timeline and audit entries in the caller's transaction.
"""

from __future__ import annotations

from typing import Any

from app.core import ApiError, get_context, iso_now
from app.store.json_store import Tx

Rec = dict[str, Any]

STATES: dict[str, dict[str, Any]] = {
    "draft": {"next": ["submitted_to_broker", "withdrawn"], "gate": None, "actor": "customer",
              "label": "Draft"},
    "submitted_to_broker": {"next": ["extracting", "awaiting_customer_docs", "withdrawn"], "gate": 1, "actor": "broker",
                            "label": "Submitted to broker"},
    "extracting": {"next": ["ocr_review", "submitted_to_broker", "awaiting_customer_docs"], "gate": None, "actor": "system",
                   "label": "Extracting"},
    "ocr_review": {"next": ["proposal_review", "awaiting_customer_docs", "extracting", "withdrawn"], "gate": 2,
                   "actor": "broker", "label": "OCR review"},
    "awaiting_customer_docs": {"next": ["extracting", "submitted_to_broker", "ocr_review", "proposal_review", "withdrawn"], "gate": None, "actor": "customer",
                               "label": "Awaiting customer documents"},
    # Flow B: the broker completes the proposal pack and submits it BEFORE any quote; the insurer prices it.
    "proposal_review": {"next": ["underwriting_pool", "ocr_review", "awaiting_customer_docs", "withdrawn"], "gate": 3, "actor": "broker",
                        "label": "Proposal review"},
    "underwriting_pool": {"next": ["underwriting_review", "proposal_review", "withdrawn"], "gate": None, "actor": "underwriter",
                          "label": "Underwriting pool"},
    # Gate 4: accept (with the final quote options), refer back to the broker, or decline.
    "underwriting_review": {"next": ["awaiting_checker", "quote_review", "proposal_review", "uw_rejected"], "gate": 4,
                            "actor": "underwriter", "label": "Underwriting review"},
    "awaiting_checker": {"next": ["quote_review", "underwriting_review"], "gate": 4, "actor": "underwriter",
                         "label": "Awaiting checker"},
    # Gate 5a: the broker reviews the insurer's final quote and sends it; 5b: the customer accepts it.
    "quote_review": {"next": ["awaiting_customer_quote", "underwriting_review", "withdrawn"], "gate": 5, "actor": "broker",
                     "label": "Final quote review"},
    "awaiting_customer_quote": {"next": ["pushing_to_core", "quote_review", "withdrawn"], "gate": 5, "actor": "customer",
                                "label": "Awaiting customer quote decision"},
    "pushing_to_core": {"next": ["generating_policy", "core_error"], "gate": None, "actor": "system",
                        "label": "Pushing to core"},
    "core_error": {"next": ["pushing_to_core", "quote_review"], "gate": None, "actor": "system",
                   "label": "Core error"},
    "generating_policy": {"next": ["issuance_review"], "gate": None, "actor": "system", "label": "Generating policy"},
    "issuance_review": {"next": ["payment_pending", "generating_policy"], "gate": 6, "actor": "underwriter",
                        "label": "Issuance review"},
    "payment_pending": {"next": ["policy_active", "expired"], "gate": 7, "actor": "broker", "label": "Payment pending"},
    "policy_active": {"next": [], "gate": None, "actor": "system", "label": "Policy active"},
    # terminal (uw_rejected can be reworked by the broker and resubmitted)
    "withdrawn": {"next": [], "gate": None, "actor": "system", "label": "Withdrawn"},
    "uw_rejected": {"next": ["proposal_review"], "gate": None, "actor": "broker", "label": "Declined by underwriter"},
    "expired": {"next": [], "gate": None, "actor": "system", "label": "Expired"},
}

# Customer-facing five-step tracker (docs/07 §5). Never show the customer an internal status.
CUSTOMER_STEPS: list[dict[str, Any]] = [
    {"key": "submitted", "label": "Submitted", "statuses": ["draft", "submitted_to_broker"]},
    {"key": "broker_review", "label": "Being reviewed by your broker",
     "statuses": ["extracting", "ocr_review", "proposal_review", "awaiting_customer_docs"]},
    {"key": "with_insurer", "label": "With the insurer",
     "statuses": ["underwriting_pool", "underwriting_review", "awaiting_checker", "uw_rejected"]},
    {"key": "your_quote", "label": "Your quote", "statuses": ["quote_review", "awaiting_customer_quote"]},
    {"key": "issuing", "label": "Issuing your policy",
     "statuses": ["pushing_to_core", "core_error", "generating_policy", "issuance_review"]},
    {"key": "payment", "label": "Payment due", "statuses": ["payment_pending"]},
    {"key": "active", "label": "Active", "statuses": ["policy_active"]},
]


def customer_step(status: str) -> dict[str, Any]:
    for i, s in enumerate(CUSTOMER_STEPS):
        if status in s["statuses"]:
            return {"index": i, "key": s["key"], "label": s["label"]}
    return {"index": -1, "key": "closed", "label": "Closed"}


# ---------------------------------------------------------------------------
# Claims run their own short machine, ending at gate 8 (docs/07 §3):
#   intimated -> registered -> awaiting_documents <-> under_assessment -> lodged -> [gate 8] -> (awaiting_checker) -> approved -> settled
#                                                                                              \- repudiated (terminal, reason required)
# `lodged` is the broker's recommendation handed to the insurer; `awaiting_checker` is the second approval above the authority limit.
# ---------------------------------------------------------------------------

CLAIM_STATES: dict[str, dict[str, Any]] = {
    "intimated": {"next": ["registered"], "gate": None, "actor": "system", "label": "Intimated"},
    "registered": {"next": ["awaiting_documents", "under_assessment"], "gate": None, "actor": "broker", "label": "Registered"},
    "awaiting_documents": {"next": ["under_assessment"], "gate": None, "actor": "customer", "label": "Awaiting documents"},
    "under_assessment": {"next": ["awaiting_documents", "lodged"], "gate": None, "actor": "broker", "label": "Under assessment"},
    "lodged": {"next": ["approved", "awaiting_checker", "repudiated", "under_assessment"], "gate": 8, "actor": "underwriter",
               "label": "With APA for approval"},
    "awaiting_checker": {"next": ["approved", "lodged", "repudiated"], "gate": 8, "actor": "underwriter", "label": "Awaiting second approval"},
    "approved": {"next": ["settled"], "gate": None, "actor": "broker", "label": "Approved"},
    "settled": {"next": [], "gate": None, "actor": "system", "label": "Settled"},
    "repudiated": {"next": [], "gate": None, "actor": "system", "label": "Repudiated"},
}

CLAIM_CUSTOMER_STEPS: list[dict[str, Any]] = [
    {"key": "received", "label": "Received", "statuses": ["intimated", "registered"]},
    {"key": "documents", "label": "Documents checked", "statuses": ["awaiting_documents"]},
    {"key": "assessing", "label": "Being assessed", "statuses": ["under_assessment"]},
    {"key": "decision", "label": "Decision", "statuses": ["lodged", "awaiting_checker", "approved", "repudiated"]},
    {"key": "settled", "label": "Settled", "statuses": ["settled"]},
]


def claim_customer_step(status: str) -> dict[str, Any]:
    for i, s in enumerate(CLAIM_CUSTOMER_STEPS):
        if status in s["statuses"]:
            return {"index": i, "key": s["key"], "label": s["label"]}
    return {"index": -1, "key": "closed", "label": "Closed"}


def claim_transition(tx: Tx, claim_id: str, to_status: str, *, actor_user_id: str | None, actor_role: str, event: str, label: str,
                     meta: Rec | None = None, patch: Rec | None = None) -> Rec:
    """The only way a claim's status changes: validated against CLAIM_STATES, with a timeline entry and an audit record."""
    claim = tx.get("claims", claim_id)
    frm = claim["status"]
    if to_status not in CLAIM_STATES:
        raise ApiError("UNKNOWN_STATUS", f"'{to_status}' is not a claim status", 500)
    if to_status not in CLAIM_STATES.get(frm, {}).get("next", []):
        raise ApiError("INVALID_TRANSITION",
                       f"A claim cannot move from '{CLAIM_STATES.get(frm, {}).get('label', frm)}' to '{CLAIM_STATES[to_status]['label']}'.", 409)
    now = iso_now()
    timeline = [*claim.get("timeline", []), {"at": now, "actor": actor_user_id, "actorRole": actor_role, "event": event, "label": label,
                                             "meta": {**(meta or {}), "from": frm, "to": to_status}}]
    updated = tx.update("claims", claim_id, {"status": to_status, "timeline": timeline, "updatedAt": now, **(patch or {})},
                        action="claim.transition", summary=f"{label} ({frm} → {to_status})")
    tx.write_audit(action=f"claim.{event}", entity_type="claim", entity_id=claim_id, summary=label, before={"status": frm},
                   after={"status": to_status, **(meta or {})})
    return updated


def claim_timeline(tx: Tx, claim_id: str, *, actor_user_id: str | None, actor_role: str, event: str, label: str,
                   meta: Rec | None = None, patch: Rec | None = None) -> Rec:
    claim = tx.get("claims", claim_id)
    now = iso_now()
    timeline = [*claim.get("timeline", []), {"at": now, "actor": actor_user_id, "actorRole": actor_role, "event": event, "label": label,
                                             "meta": meta or {}}]
    return tx.update("claims", claim_id, {"timeline": timeline, "updatedAt": now, **(patch or {})}, action=f"claim.{event}", summary=label)


def export() -> dict[str, Any]:
    return {"states": STATES, "customerSteps": CUSTOMER_STEPS, "claimStates": CLAIM_STATES, "claimCustomerSteps": CLAIM_CUSTOMER_STEPS}


def can_move(frm: str, to: str) -> bool:
    return to in STATES.get(frm, {}).get("next", [])


def transition(
    tx: Tx,
    case_id: str,
    to_status: str,
    *,
    actor_user_id: str | None,
    actor_role: str,
    event: str,
    label: str,
    meta: Rec | None = None,
    patch: Rec | None = None,
) -> Rec:
    """Move a case to `to_status` within an open transaction that includes 'cases' (and 'audit').

    Raises INVALID_TRANSITION (409) when the move is not in the machine. `patch` carries any
    other case fields to write in the same update (e.g. a gate record).
    """
    case = tx.get("cases", case_id)
    frm = case["status"]
    if to_status not in STATES:
        raise ApiError("UNKNOWN_STATUS", f"'{to_status}' is not a case status", 500)
    if not can_move(frm, to_status):
        raise ApiError("INVALID_TRANSITION",
                       f"A case cannot move from '{STATES[frm]['label']}' to '{STATES[to_status]['label']}'.", 409)
    now = iso_now()
    gate = STATES[to_status]["gate"]
    timeline = [*case.get("timeline", []), {
        "at": now, "actor": actor_user_id, "actorRole": actor_role, "event": event, "label": label,
        "meta": {**(meta or {}), "from": frm, "to": to_status},
    }]
    update: Rec = {"status": to_status, "timeline": timeline, **(patch or {})}
    if gate is not None:
        update["stage"] = gate
    updated = tx.update("cases", case_id, update, action="case.transition", summary=f"{label} ({frm} → {to_status})")
    ctx = get_context()
    # Explicit before/after status in the audit trail, with the correlation id.
    tx.write_audit(action=f"case.{event}", entity_type="case", entity_id=case_id, summary=label,
                   before={"status": frm}, after={"status": to_status, **(meta or {})})
    _ = ctx
    return updated


def append_timeline(tx: Tx, case_id: str, *, actor_user_id: str | None, actor_role: str, event: str, label: str,
                    meta: Rec | None = None, patch: Rec | None = None) -> Rec:
    """A timeline entry that is not a status change (e.g. documents added, extraction finished)."""
    case = tx.get("cases", case_id)
    timeline = [*case.get("timeline", []), {"at": iso_now(), "actor": actor_user_id, "actorRole": actor_role,
                                            "event": event, "label": label, "meta": meta or {}}]
    return tx.update("cases", case_id, {"timeline": timeline, **(patch or {})}, action=f"case.{event}", summary=label)

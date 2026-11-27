"""Role and data scoping, enforced in the backend (docs/01 section 5).

A customer sees only their own records; a broker sees everything in their organisation; an
underwriter (insurer side) sees cases the broker has submitted for underwriting and everything
downstream of them, across brokers. The system admin holds every role: per request it acts as
one persona (see auth_service.current_user), so the checks below apply unchanged.
"""

from __future__ import annotations

from typing import Any

Rec = dict[str, Any]

# Statuses an underwriter may see: the broker has submitted the proposal to the insurer.
UW_VISIBLE_STATUSES = frozenset({
    "underwriting_pool", "underwriting_review", "awaiting_checker", "quote_review", "awaiting_customer_quote",
    "pushing_to_core", "core_error",
    "generating_policy", "issuance_review", "payment_pending", "policy_active", "uw_rejected",
})

# Seeded user behind each persona, so an admin acting as a persona sees that persona's inbox.
PERSONA_USER_IDS = {"customer": "USR-002", "broker": "USR-001", "underwriter": "USR-003"}


def is_customer(user: Rec) -> bool:
    return "customer" in user.get("roles", [])


def is_broker(user: Rec) -> bool:
    return "broker_admin" in user.get("roles", [])


def is_underwriter(user: Rec) -> bool:
    return "underwriter" in user.get("roles", [])


def is_admin(user: Rec) -> bool:
    return "system_admin" in user.get("roles", [])


def inbox_ids(user: Rec) -> set[str]:
    """User ids whose notifications/messages this request may see."""
    ids = {user["id"]}
    if is_admin(user):
        persona = user.get("actingAs", "admin")
        ids |= set(PERSONA_USER_IDS.values()) if persona == "admin" else {PERSONA_USER_IDS[persona]}
    return ids


def can_see(user: Rec, rec: Rec) -> bool:
    """Generic visibility test for any record carrying customerId / organisationId."""
    if is_admin(user) and user.get("actingAs", "admin") == "admin":
        return True
    if is_customer(user):
        return rec.get("customerId") == user.get("customerId")
    if is_broker(user):
        org = rec.get("organisationId") or rec.get("brokerOrganisationId")
        return org is None or org == user.get("organisationId")
    if is_underwriter(user):
        # Insurer side: records for policies/cases under the insurer's book (all brokers).
        status = rec.get("status")
        return status is None or status in UW_VISIBLE_STATUSES or "policyId" in rec or "debitNoteId" in rec
    return False

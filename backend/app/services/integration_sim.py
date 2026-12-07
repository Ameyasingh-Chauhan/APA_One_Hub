"""The simulated APAG core (docs/04 §6).

Every call emits a `system` event, sleeps a random interval from
`config.demo.simulateCoreLatencyMs`, and may raise `CoreUnavailable` at
`config.demo.injectCoreErrorRate` — so the retry path can be demonstrated on purpose.
Phase 3 needs only the duplicate check (WF-03); the rest arrives with underwriting (Phase 5).
"""

from __future__ import annotations

import asyncio
import random
from typing import Any

from app.store.json_store import get_store


class CoreUnavailable(Exception):
    """The simulated core did not respond. Recoverable — the workflow step shows Retry."""

    code = "CORE_UNAVAILABLE"

    def __init__(self, message: str = "The APAG core did not respond. Retry in a moment.") -> None:
        super().__init__(message)
        self.message = message


async def _touch(ctx: Any | None, what: str) -> dict[str, Any]:
    cfg = (await get_store().read("config")).get("demo", {})
    if ctx is not None:
        await ctx.system("APAG_CORE", "calling")
    lo, hi = cfg.get("simulateCoreLatencyMs", [400, 1200])
    await asyncio.sleep(random.uniform(lo, hi) / 1000)
    if random.random() < float(cfg.get("injectCoreErrorRate", 0.0)):
        if ctx is not None:
            await ctx.system("APAG_CORE", "error")
            await ctx.log("error", f"APAG core did not respond ({what})")
        raise CoreUnavailable()
    if ctx is not None:
        await ctx.system("APAG_CORE", "done")
    return cfg


async def core_call(ctx: Any | None, what: str) -> None:
    """One call to the simulated core (WF-04 and anything else that registers something): latency, a `system` event,
    and a deliberate failure at `config.demo.injectCoreErrorRate`."""
    await _touch(ctx, what)


def _norm(s: str | None) -> str:
    return "".join(ch for ch in (s or "").upper() if ch.isalnum())


async def check_duplicate_life(kra_pin: str | None, plan_type: str | None, ctx: Any | None = None,
                               exclude_case_id: str | None = None, exclude_policy_id: str | None = None) -> dict[str, Any]:
    """Life: does this person already hold an active policy on the same plan (or have one in flight)?
    The policy being renewed is excluded: renewing it is not a duplicate."""
    await _touch(ctx, "duplicate check")
    pin = _norm(kra_pin)
    if not pin:
        return {"run": True, "duplicateFound": False, "matchedPolicyNo": None, "matchedCaseId": None,
                "note": "No KRA PIN to check"}
    store = get_store()
    people = {c["id"] for c in await store.read("customers") if _norm(c.get("kraPin")) == pin}
    plan = (plan_type or "").lower()
    for p in await store.read("policies"):
        if (p.get("product") == "LIFE" and p["customerId"] in people and p["id"] != exclude_policy_id
                and p["status"] in ("active", "pending_payment") and (not plan or (p.get("life") or {}).get("planType") == plan)):
            return {"run": True, "duplicateFound": True, "matchedPolicyNo": p["id"], "matchedCaseId": p.get("caseId"),
                    "note": f"Active life policy {p['id']} already exists for this person"}
    for c in await store.read("cases"):
        if (c["id"] != exclude_case_id and c.get("product") == "LIFE" and c["customerId"] in people
                and c["status"] not in ("draft", "submitted_to_broker", "extracting", "ocr_review", "awaiting_customer_docs",
                                        "proposal_review", "withdrawn", "uw_rejected", "expired", "policy_active")
                and (not plan or (c.get("life") or {}).get("planType") in (None, plan))):
            return {"run": True, "duplicateFound": True, "matchedPolicyNo": None, "matchedCaseId": c["id"],
                    "note": f"Case {c['id']} for this person is already with the insurer"}
    return {"run": True, "duplicateFound": False, "matchedPolicyNo": None, "matchedCaseId": None,
            "note": "No other active life policy for this person in core"}


async def check_duplicate(reg_no: str | None, kra_pin: str | None, ctx: Any | None = None,
                          exclude_case_id: str | None = None) -> dict[str, Any]:
    """Is there already an active policy (or an open case) for this vehicle in core?"""
    await _touch(ctx, "duplicate check")
    reg = _norm(reg_no)
    if not reg:
        return {"run": True, "duplicateFound": False, "matchedPolicyNo": None, "matchedCaseId": None,
                "note": "No registration number to check"}
    store = get_store()
    for p in await store.read("policies"):
        if p["status"] in ("active", "pending_payment") and _norm((p.get("vehicle") or {}).get("registrationNo")) == reg:
            return {"run": True, "duplicateFound": True, "matchedPolicyNo": p["id"], "matchedCaseId": p.get("caseId"),
                    "note": f"Active policy {p['id']} already covers {reg_no}"}
    open_states = {"underwriting_pool", "underwriting_review", "awaiting_checker", "quote_review", "awaiting_customer_quote",
                   "pushing_to_core", "generating_policy",
                   "issuance_review", "payment_pending"}
    for c in await store.read("cases"):
        if (c["id"] != exclude_case_id and c["status"] in open_states
                and _norm((c.get("vehicle") or {}).get("registrationNo")) == reg):
            return {"run": True, "duplicateFound": True, "matchedPolicyNo": None, "matchedCaseId": c["id"],
                    "note": f"Case {c['id']} for {reg_no} is already with the insurer"}
    return {"run": True, "duplicateFound": False, "matchedPolicyNo": None, "matchedCaseId": None,
            "note": f"No active policy for {reg_no} in core"}

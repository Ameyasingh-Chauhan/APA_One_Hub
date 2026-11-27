"""WF-05: Policy issuance. Runs once the insurer's core has accepted the customer's choice (and again when the underwriter asks
for the documents to be regenerated).

gather the accepted terms -> check the premium against the engine -> draft the wording (Gemini, prose only) -> insert the figures
(a code check that no number came from the model) -> render the four documents -> register the certificate -> hand to the
underwriter for approval (gate 6).

The premium is never recalculated into something new: the engine is run again only to prove that the accepted price still stands.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.ai import wording as wd
from app.ai.gemini import AiUnavailable  # noqa: F401  (re-exported for callers that match on it)
from app.core import iso_now
from app.products import LIFE, product_of, subject_label
from app.services import case_service, case_state, integration_sim, notification_service, policy_service, quote_service
from app.services import rating_rules as rr
from app.store.counters import next_ref
from app.store.json_store import get_store
from app.workflows.runner import RunContext
from app.money import inr

Rec = dict[str, Any]

STEPS = [
    {"id": "gather", "label": "Gather the accepted terms", "description": "The quote the customer chose, and the verified data", "systems": []},
    {"id": "rate", "label": "Confirm the premium", "description": "The rating engine is run again to prove the accepted price still stands", "systems": ["RATING_ENGINE"]},
    {"id": "wording", "label": "Draft the policy wording", "description": "Gemini writes the prose and picks the clauses. It writes no figures", "systems": ["VERTEX_AI"]},
    {"id": "figures", "label": "Insert the figures", "description": "Every amount, limit and date comes from the quote, never from the model", "systems": []},
    {"id": "render", "label": "Render the four documents", "description": "Schedule, policy document, certificate and debit note", "systems": ["DMS"]},
    {"id": "register", "label": "Register the certificate", "description": "The certificate is lodged so it can be verified", "systems": ["DMVIC"]},
    {"id": "handoff", "label": "Hand over for approval", "description": "The underwriter reviews and issues the policy", "systems": []},
]


def _reprice(case: Rec, ext: Rec | None, rcfg: Rec, option: Rec) -> Rec | None:
    """The accepted option, run through the engine again from the same inputs. None when it cannot be (the data has since been edited)."""
    try:
        amendments = quote_service.amendments_of(case)
        inp = quote_service.pricing_input(case, quote_service.vals_of(ext), amendments)
        options = quote_service.options_for(case, rcfg, inp)
        quote_service.apply_amendments(options, amendments)
    except (rr.RatingError, ValueError, KeyError):
        return None
    return next((o for o in options if o["id"] == option["id"]), None)


async def handle(ctx: RunContext, payload: Rec) -> None:
    case_id = payload["caseId"]
    store = get_store()
    case = await store.get("cases", case_id)
    cfg = await store.read("config")
    product = product_of(case)

    # 1 · gather -------------------------------------------------------------------------------------------------------
    await ctx.step("gather")
    if case["status"] not in ("generating_policy", "issuance_review"):
        await ctx.fail("gather", "WRONG_STATE", "This case is not waiting for a policy to be generated.", False)
    try:
        quote, option = await policy_service.accepted_terms(case)
    except Exception as e:
        await ctx.fail("gather", "NO_ACCEPTED_QUOTE", getattr(e, "message", str(e)), False)
    customer = await store.get("customers", case["customerId"])
    org = await store.get("organisations", case["organisationId"])
    ext = case_service.latest_extraction(await store.read("extractions"), case)
    vals = quote_service.vals_of(ext)
    async with store.transaction(["cases", "counters"]) as tx:
        c = tx.get("cases", case_id)
        patch: Rec = {}
        if not c.get("policyId"):
            patch["policyId"] = next_ref(tx, "lifePolicy" if product == LIFE else "policy")
        if not c.get("debitNoteId"):
            patch["debitNoteId"] = next_ref(tx, "debitNote")
        if patch:
            tx.update("cases", case_id, patch, action="case.reserve_refs", summary=f"Policy {patch.get('policyId', c.get('policyId'))} reserved")
    case = await store.get("cases", case_id)
    now = iso_now()
    policy = policy_service.build_policy(case, quote, option, vals, case["policyId"], case["debitNoteId"], now)
    party = policy_service.party_of(case, customer, org)
    await ctx.done("gather", detail=f"{option['name']} · {case['policyId']}")

    # 2 · rate ---------------------------------------------------------------------------------------------------------
    await ctx.step("rate")
    await ctx.system("RATING_ENGINE", "calling")
    rcfg = await quote_service.rated_config()
    again = _reprice(case, ext, rcfg, option)
    b = option["breakdown"]
    internal_ok = (b["subtotal"] + sum(x["amount"] for x in b["levies"]) == b["totalPayable"]) and (b["commission"] + b["netToInsurer"] == b["totalPayable"])
    if not internal_ok:
        await ctx.fail("rate", "BREAKDOWN_INCONSISTENT", "The accepted breakdown does not add up. It has not been issued.", False)
    if again is not None and again["breakdown"]["totalPayable"] != b["totalPayable"]:
        await ctx.fail("rate", "PREMIUM_CHANGED", f"The engine now gives {inr(again['breakdown']['totalPayable'])}, not the {inr(b['totalPayable'])} the customer "
                       "accepted. The policy is not issued at a different price. Send the case back for a re-quote.", False)
    await ctx.system("RATING_ENGINE", "done")
    await ctx.done("rate", detail=f"{inr(b['totalPayable'])} confirmed" if again is not None else f"{inr(b['totalPayable'])} as accepted")

    # 3 · wording ------------------------------------------------------------------------------------------------------
    await ctx.step("wording")
    await ctx.system("VERTEX_AI", "calling")
    w = await wd.generate(case, policy)
    await ctx.system("VERTEX_AI", "error" if w["wordingSource"] == "fallback" else "done")
    if w["wordingSource"] == "fallback":
        await ctx.log("warn", w.get("note") or "Standard wording used")
    await ctx.done("wording", detail=f"{len(w['wording']['clauses'])} clauses" + (" · standard wording" if w["wordingSource"] == "fallback" else ""),
                   warning=w.get("note"))

    # 4 · figures ------------------------------------------------------------------------------------------------------
    await ctx.step("figures")
    permitted = wd.LIFE_TOKENS if product == LIFE else wd.MOTOR_TOKENS
    wd.check_no_figures(w["wording"], permitted, allowed=w["allowedNumbers"])   # the same rule the draft was held to; the static wording passes it too
    tokens = wd.token_values(policy, party)
    unknown = [t for t in wd.TOKEN_RE.findall(str(w["wording"])) if t not in tokens]
    if unknown:
        await ctx.fail("figures", "UNKNOWN_TOKEN", f"The wording uses figures the quote does not have: {', '.join(sorted(set(unknown)))}.", True)
    used = sorted({t for t in wd.TOKEN_RE.findall(str(w["wording"]) + str(w["certificate"]))})
    await ctx.done("figures", detail=f"{len(used)} figures inserted from the quote; no number came from the model unless the rule book or quote prints it")

    # 5 · register (before render, so the certificate carries the reference) --------------------------------------------
    policy.update(wording=w["wording"], certificate=w["certificate"], wordingSource=w["wordingSource"], wordingNote=w.get("note"),
                  wordingRationale=w["rationale"], rationaleStatus=w["rationaleStatus"], wordingRecordId=w["recordId"], wordingModel=w["model"])
    debit_note = policy_service.build_debit_note(policy, now, cfg)

    await ctx.step("render")
    policy["documents"] = {}
    if product != LIFE:
        policy["dmvicRef"] = policy_service.dmvic_ref(policy["id"], int(policy["periodFrom"][:4]))
    docs = policy_service.render_documents(policy, party, debit_note)
    policy["documents"] = docs
    await ctx.done("render", detail="Schedule, policy document, certificate, debit note")

    await ctx.step("register")
    try:
        await integration_sim.core_call(ctx, "certificate registration")
    except integration_sim.CoreUnavailable as e:
        await ctx.fail("register", e.code, e.message, True)
    await ctx.done("register", detail=(f"Certificate lodged as {policy['dmvicRef']}" if product != LIFE else "Certificate filed with the core"))

    # 7 · handoff ------------------------------------------------------------------------------------------------------
    await ctx.step("handoff")
    async with store.transaction(["cases", "policies", "debit_notes", "customers", "organisations", "users", "notifications", "audit"]) as tx:
        c = tx.get("cases", case_id)
        existing = tx.try_get("policies", policy["id"])
        if existing:
            policy["version"] = int(existing.get("version", 1)) + 1
            tx.update("policies", policy["id"], {**policy, "status": "pending_issue"}, action="policy.regenerated", summary=f"{policy['id']} regenerated")
            tx.update("debit_notes", debit_note["id"], debit_note, action="debit_note.regenerated", summary=f"{debit_note['id']} regenerated")
        else:
            tx.insert("policies", policy, action="policy.drafted", summary=f"{policy['id']} drafted for {customer['fullName']}")
            tx.insert("debit_notes", debit_note, action="debit_note.drafted", summary=f"{debit_note['id']} drafted")
        gates = {**c.get("gates", {}), "6": {"status": "pending", "by": None, "at": None, "comment": None, "modifications": [], "history":
                                           [*(c.get("gates", {}).get("6", {}).get("history", [])),
                                            *([{k: c["gates"]["6"].get(k) for k in ("status", "by", "at", "comment")}] if c.get("gates", {}).get("6", {}).get("status") in ("approved", "rejected") else [])]}}
        if c["status"] != "issuance_review":
            case_state.transition(tx, case_id, "issuance_review", actor_user_id=ctx.user_id, actor_role="system", event="policy_generated",
                                  label=f"Policy {policy['id']} generated and waiting for the insurer to issue it",
                                  meta={"policyId": policy["id"], "debitNoteId": debit_note["id"], "wordingSource": w["wordingSource"]},
                                  patch={"gates": gates, "stage": 6})
        else:
            tx.update("cases", case_id, {"gates": gates}, action="policy.regenerated", summary="Policy regenerated")
        uw = [u["id"] for u in tx.read("users") if "underwriter" in u.get("roles", []) and "system_admin" not in u.get("roles", []) and u.get("active", True)]
        notification_service.notify(tx, "issuance_ready", customer=None, broker_user_ids=uw, href_customer=None, href_broker=f"/underwriter/cases/{case_id}",
                                    related=("case", case_id), ref=case_id, policy=policy["id"], customer_name=customer["fullName"], broker=org["name"],
                                    subject=subject_label(c) or "")
    await ctx.done("handoff", detail="With the underwriter for approval")
    ctx.result = {"caseId": case_id, "policyId": policy["id"], "debitNoteId": debit_note["id"], "wordingSource": w["wordingSource"],
                  "documents": [k for k in ("schedule", "policy", "certificate", "debitNote") if docs.get(k)], "premium": b["totalPayable"],
                  "dmvicRef": policy.get("dmvicRef"), "note": w.get("note")}


__all__ = ["STEPS", "handle", "replace"]

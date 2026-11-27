"""WF-07: claims (docs/04 §3). Two runs with the AutomationEdge call shape:

  WF-07   Claim registration   on intimation: receive -> validate the policy -> register with the core -> check the documents
                               -> look for duplicates and signals -> route (awaiting documents, or ready for assessment)
  WF-07A  Claim assessment     when the broker clicks Run assessment: read the documents (Gemini) -> claim validity (Gemini) ->
                               the assessor's report -> compute the settlement (code, the rule book) -> independent check (Gemini,
                               reconciled in code) -> ready to lodge
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.ai import claims_ai
from app.ai.gemini import AiUnavailable
from app.core import iso_now
from app.services import case_state, claim_service, integration_sim, notification_service
from app.store.json_store import get_store
from app.workflows.runner import RunContext
from app.money import inr

Rec = dict[str, Any]

REGISTER_STEPS = [
    {"id": "receive", "label": "Claim received", "description": "The intimation is recorded with its reference", "systems": []},
    {"id": "validate", "label": "Validate the policy", "description": "Active, incident in period, cover includes this claim type", "systems": []},
    {"id": "register", "label": "Register with the APAG core", "description": "The claim gets its core reference", "systems": ["APAG_CORE"]},
    {"id": "documents", "label": "Check the documents", "description": "Against the claim checklist", "systems": ["DMS"]},
    {"id": "signals", "label": "Duplicate and signal check", "description": "Patterns for a person to look at, never conclusions", "systems": ["APAG_CORE"]},
    {"id": "route", "label": "Route the claim", "description": "To the customer for documents, or to the broker for assessment", "systems": []},
]

ASSESS_STEPS = [
    {"id": "read", "label": "Read the claim documents", "description": "Gemini reads the abstract, quotation, photographs and licence", "systems": ["VERTEX_AI"]},
    {"id": "validity", "label": "Check the claim against the cover", "description": "In force, covered, excess, inconsistencies", "systems": ["VERTEX_AI"]},
    {"id": "assessor", "label": "Assessor's report", "description": "The assessed amount and notes", "systems": []},
    {"id": "settlement", "label": "Compute the settlement", "description": "Assessed − excess − salvage, capped; from the rule book", "systems": ["RATING_ENGINE"]},
    {"id": "verify", "label": "Independent check", "description": "Gemini re-derives the figure; compared to the shilling in code", "systems": ["VERTEX_AI"]},
    {"id": "ready", "label": "Ready to lodge", "description": "The broker reviews and lodges with APA", "systems": []},
]


async def handle_register(ctx: RunContext, payload: Rec) -> None:
    cid = payload["claimId"]
    store = get_store()
    claim = await store.get("claims", cid)

    await ctx.step("receive")
    if claim["status"] != "intimated":
        await ctx.fail("receive", "WRONG_STATE", f"{cid} has already been registered.", False)
    await ctx.done("receive", detail=f"{cid} · {claim_service.CLAIM_TYPES.get(claim['claimType'])} · {inr(int(claim.get('estimatedLoss') or 0))}")

    await ctx.step("validate")
    pv = claim.get("policyValidation") or {}
    fails = [c["label"] for c in pv.get("checks", []) if not c["ok"] and c["key"] != "excess"]
    await ctx.done("validate", detail="All policy checks pass" if not fails else "Flagged: " + "; ".join(fails),
                   warning=None if not fails else "A policy check failed. The claim is still registered; APA decides.")

    await ctx.step("register")
    try:
        await integration_sim.core_call(ctx, "claim registration")
    except integration_sim.CoreUnavailable as e:
        await ctx.fail("register", e.code, e.message, True)
    core_ref = f"APAG-CLM-{cid[-5:]}"
    await ctx.done("register", detail=f"Core reference {core_ref}")

    await ctx.step("documents")
    docs = [d for d in await store.read("documents") if d.get("claimId") == cid and not d.get("superseded")]
    checklist = claim_service.refresh_checklist(claim, docs)
    missing = claim_service.missing_required(checklist)
    await ctx.done("documents", detail=f"{len(checklist) - len(missing)} of {len(checklist)} on file" + (f"; missing {', '.join(m['label'] for m in missing)}" if missing else ""))

    await ctx.step("signals")
    policy = await store.get("policies", claim["policyId"])
    dup, sig = claim_service.signals_for(claim, policy, await store.read("claims"))
    await ctx.done("signals", detail="Nothing to look at" if not sig else f"{len(sig)} signal(s) for a person to review",
                   warning=None if not sig else "Signals are patterns, not conclusions. Each lists its most likely innocent explanation.")

    await ctx.step("route")
    names = ["claims", "customers", "users", "notifications", "audit"]
    async with store.transaction(names) as tx:
        c = tx.get("claims", cid)
        patch = {"coreRef": core_ref, "requiredDocuments": checklist, "duplicateFlag": dup, "fraudReferral": bool([s for s in sig if s["code"] != "duplicate"]),
                 "signals": sig}
        case_state.claim_transition(tx, cid, "registered", actor_user_id=ctx.user_id, actor_role="system", event="claim_registered",
                                    label=f"Registered with the APAG core ({core_ref})", patch=patch)
        nxt = "awaiting_documents" if missing else "under_assessment"
        case_state.claim_transition(tx, cid, nxt, actor_user_id=ctx.user_id, actor_role="system", event="claim_routed",
                                    label=("Waiting for: " + ", ".join(m["label"] for m in missing)) if missing else "Every required document is in; ready for assessment",
                                    patch={"requestedItems": [m["key"] for m in missing]} if missing else {})
        customer = tx.try_get("customers", c["customerId"]) or {}
        users = tx.read("users")
        notification_service.notify(tx, "claim_intimated", customer=customer, broker_user_ids=claim_service.broker_ids(users, c["organisationId"]),
                                    href_customer=f"/customer/claims/{cid}", href_broker=f"/broker/claims/{cid}", related=("claim", cid), claim=cid,
                                    customer_name=customer.get("fullName", ""), type=claim_service.CLAIM_TYPES.get(c["claimType"], "").lower(),
                                    next=("We need " + ", ".join(m["label"].lower() for m in missing) + " to assess it.") if missing else "Your broker is assessing it now; most claims are decided within 3 days.")
    await ctx.done("route", detail=("Waiting for documents from the customer" if missing else "With the broker for assessment"))
    ctx.result = {"claimId": cid, "status": nxt, "coreRef": core_ref, "missing": [m["key"] for m in missing], "signals": len(sig)}


async def handle_assess(ctx: RunContext, payload: Rec) -> None:
    cid = payload["claimId"]
    store = get_store()
    claim = await store.get("claims", cid)
    policy = await store.get("policies", claim["policyId"])
    # When was the premium paid? The customer leg of the debit note; a policy migrated from the core is active, so issued means paid.
    note = next((n for n in await store.read("debit_notes") if n["id"] == policy.get("debitNoteId")), None)
    paid_at = policy.get("activatedAt") or ((note or {}).get("customerLeg") or {}).get("paidAt") or (policy.get("issuedAt") if policy.get("status") == "active" else None)
    policy = {**policy, "activatedAt": paid_at or policy.get("createdAt")}

    await ctx.step("read")
    if claim["status"] != "under_assessment":
        await ctx.fail("read", "WRONG_STATE", "This claim is not under assessment.", False)
    docs = [d for d in await store.read("documents") if d.get("claimId") == cid and not d.get("superseded") and d.get("checklistKey")]
    done = 0

    async def read_one(d: Rec) -> Rec:
        """One document, read concurrently with the others (Gemini calls are limited by config.ai.maxConcurrentCalls)."""
        nonlocal done
        await ctx.item(d["id"], "reading", filename=d["originalFilename"], key=d.get("checklistKey"))
        if d.get("seeded"):
            rd: Rec = {"documentId": d["id"], "key": d.get("checklistKey"), "filename": d["originalFilename"], "source": "seeded", "fields": [], "discrepancies": []}
            await ctx.item(d["id"], "skipped", note="Seeded placeholder: not read")
        else:
            await ctx.system("VERTEX_AI", "calling")
            try:
                rd = await claims_ai.read_document(d, claim, policy)
                await ctx.item(d["id"], "read", fields=len(rd["fields"]), discrepancies=len(rd["discrepancies"]))
            except AiUnavailable as e:
                rd = {"documentId": d["id"], "key": d.get("checklistKey"), "filename": d["originalFilename"], "source": "fallback", "fields": [],
                      "discrepancies": [], "error": e.message}
                await ctx.item(d["id"], "failed", error=e.message)
                await ctx.log("warn", f"{d['originalFilename']}: not read ({e.message})")
        done += 1
        await ctx.progress("read", done / max(1, len(docs)), f"{done} of {len(docs)} read")
        return rd

    readings: list[Rec] = list(await asyncio.gather(*(read_one(d) for d in docs)))
    await ctx.system("VERTEX_AI", "done" if any(r["source"] == "vertex" for r in readings) else "error")
    discrepancies = sum(len(r.get("discrepancies") or []) for r in readings)
    await ctx.done("read", detail=f"{len([r for r in readings if r['source'] == 'vertex'])} of {len(readings)} read by Gemini" + (f"; {discrepancies} discrepancy(ies)" if discrepancies else ""))

    await ctx.step("validity")
    rules, cfg = await claim_service.rules_by_id(), await store.read("config")
    est = claim_service.estimate_excess(policy, claim["claimType"], int(claim.get("estimatedLoss") or 0), rules, cfg)
    await ctx.system("VERTEX_AI", "calling")
    async with ctx.heartbeat("validity", "Gemini is checking the claim against the cover"):
        val = await claims_ai.validity(claim, policy, readings, claim.get("requiredDocuments", []), est, set(rules))
    await ctx.system("VERTEX_AI", "done" if val["source"] == "vertex" else "error")
    await ctx.done("validity", detail=f"Recommendation: {val['recommendation'].replace('_', ' ')}" + (" · the portal's own checks" if val["source"] == "fallback" else ""),
                   warning="AI unavailable: the portal's own checks were used." if val["source"] == "fallback" else None)

    await ctx.step("assessor")
    quote = claims_ai.quotation_total(readings)
    assessment = claim_service.simulated_assessment(claim, policy, quote)
    await ctx.done("assessor", detail=f"{assessment['assessorName']}: {inr(assessment['assessedAmount'])}" + (f" against a quotation of {inr(quote)}" if quote else ""))

    await ctx.step("settlement")
    await ctx.system("RATING_ENGINE", "calling")
    engine = claim_service.compute_settlement(policy, claim["claimType"], assessment["assessedAmount"], 0, rules, cfg, incident_date=claim.get("incidentDate"))
    await ctx.system("RATING_ENGINE", "done")
    await ctx.done("settlement", detail=f"{inr(engine['assessedAmount'])} − {inr(engine['excess'])} excess = {inr(engine['netPayable'])}"
                   + (" · second approval needed (MP-CLM-04)" if engine["secondApprovalRequired"] else ""))

    await ctx.step("verify")
    await ctx.system("VERTEX_AI", "calling")
    async with ctx.heartbeat("verify", "Gemini is re-deriving the settlement from the rule book"):
        check = await claims_ai.settlement_check(claim, policy, assessment, engine)
    await ctx.system("VERTEX_AI", "done" if check["status"] in ("verified", "differs", "unverified") else "error")
    engine["verification"] = {k: check.get(k) for k in ("status", "summary", "lines", "rationale", "queries", "warnings", "rationaleStatus", "recordId", "model", "derivation")}
    engine["plainLanguage"] = check["plainLanguage"]
    engine["plainSource"] = check.get("plainSource")
    await ctx.done("verify", detail=check["summary"], warning=check["summary"] if check["status"] == "differs" else None)

    await ctx.step("ready")
    async with store.transaction(["claims", "audit"]) as tx:
        case_state.claim_timeline(tx, cid, actor_user_id=ctx.user_id, actor_role="system", event="assessment_ready",
                                  label=f"Assessment ready: net payable {inr(engine['netPayable'])}",
                                  patch={"assessment": assessment, "settlement": engine, "validity": {**val, "at": iso_now()}, "documentReadings": readings})
    await ctx.done("ready", detail="Review the figures, then lodge with APA")
    ctx.result = {"claimId": cid, "assessedAmount": engine["assessedAmount"], "excess": engine["excess"], "netPayable": engine["netPayable"],
                  "verification": check["status"], "recommendation": val["recommendation"], "secondApprovalRequired": engine["secondApprovalRequired"]}


__all__ = ["ASSESS_STEPS", "REGISTER_STEPS", "handle_assess", "handle_register"]

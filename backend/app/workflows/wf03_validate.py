"""WF-03 — Completeness and validation (on resubmission, or on demand).

checklist → duplicate (simulated core) → rules → score. Uses the latest extraction; the same
`validation_service` the extraction pipeline's validate step uses.
"""

from __future__ import annotations

from typing import Any

from app.services import case_service, integration_sim, validation_service
from app.store.json_store import get_store
from app.workflows.common import load_bundle
from app.workflows.runner import RunContext

Rec = dict[str, Any]

STEPS = [
    {"id": "checklist", "label": "Check required documents", "description": "Tick off the checklist", "systems": []},
    {"id": "duplicate", "label": "Duplicate check", "description": "Is this risk already covered?", "systems": ["APAG_CORE"]},
    {"id": "rules", "label": "Apply business rules", "description": "PIN format, dates, eligibility, declaration", "systems": []},
    {"id": "score", "label": "Save results", "description": "Update the case validation", "systems": []},
]


async def handle(ctx: RunContext, payload: Rec) -> None:
    case_id = payload["caseId"]
    store = get_store()
    b = await load_bundle(case_id)
    ext = next((e for e in await store.read("extractions") if e["id"] == b.case.get("extractionId")), None)
    fields = ext["fields"] if ext else []
    mismatches = ext["mismatches"] if ext else []
    cross_blockers = (ext or {}).get("crossCheck", {}).get("blockers") or []

    await ctx.step("checklist")
    checklist = case_service.compute_checklist(b.cfg, b.case["businessType"], b.docs, b.case,
                                               validation_service.fields_by_path(fields))
    missing = case_service.missing_required(checklist)
    await ctx.done("checklist", detail=f"{len(missing)} required missing" if missing else "All required documents present")

    await ctx.step("duplicate")
    vals = validation_service.fields_by_path(fields)
    reg = vals.get("vehicle.registrationNo") or (b.case.get("vehicle") or {}).get("registrationNo")
    try:
        if b.case.get("product") == "LIFE":
            dup = await integration_sim.check_duplicate_life(
                vals.get("insured.kraPin"), vals.get("life.planType"), ctx, case_id, b.case.get("renewalOfPolicyId"))
        else:
            dup = await integration_sim.check_duplicate(reg, vals.get("insured.kraPin"), ctx, case_id)
    except integration_sim.CoreUnavailable as e:
        await ctx.fail("duplicate", e.code, e.message, True)
    await ctx.done("duplicate", detail=dup["note"])

    await ctx.step("rules")
    validation = validation_service.evaluate(b.case, checklist, fields, mismatches, cross_blockers, b.cfg, dup)
    failed = [r for r in validation["businessRules"] if r["pass"] is False and r["severity"] == "blocker"]
    await ctx.done("rules", detail=f"{len(failed)} blocking" if failed else "All rules passed")

    await ctx.step("score")
    async with store.transaction(["cases"]) as tx:
        tx.update("cases", case_id, {"checklist": checklist, "validation": validation}, action="case.validated",
                  summary="Validation refreshed")
    await ctx.done("score", detail=f"{validation['completeness']:.0%} complete")
    ctx.result = {"caseId": case_id, "completeness": validation["completeness"], "blockers": validation["blockers"],
                  "duplicateFound": dup["duplicateFound"]}

"""WF-02 — Document intelligence: upload → classify → ocr → extract → cross_check → validate → score.

The pipeline the broker watches. Steps emit real events from real work: documents are gathered,
unclassified ones classified, each file prepared, then read by Gemini (concurrently, one card per
file), reconciled across documents, validated against the business rules and the simulated core,
and scored. The case ends in `ocr_review` (gate 2).

`validate` and `score` use the same `validation_service` as the standalone WF-03.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
import uuid
from typing import Any

from app.ai import extraction as ex
from app.core import iso_now
from app.services import case_service, case_state, document_service, integration_sim, validation_service
from app.store.json_store import get_store
from app.workflows.common import classify_documents, doc_item, load_bundle, vertex_failure_mode
from app.workflows.runner import RunContext

Rec = dict[str, Any]

STEPS = [
    {"id": "upload", "label": "Gather documents", "description": "Collect every file on the case", "systems": ["DMS"]},
    {"id": "classify", "label": "Classify documents", "description": "Confirm what each file is", "systems": ["VERTEX_AI"]},
    {"id": "ocr", "label": "Read pages", "description": "Open each file and prepare its pages", "systems": []},
    {"id": "extract", "label": "Extract fields", "description": "Gemini reads every document", "systems": ["VERTEX_AI"]},
    {"id": "cross_check", "label": "Cross-check documents", "description": "Reconcile the same fact across documents",
     "systems": ["VERTEX_AI"]},
    {"id": "validate", "label": "Validate", "description": "Business rules and the duplicate check", "systems": ["APAG_CORE"]},
    {"id": "score", "label": "Score confidence", "description": "Overall and per-field confidence", "systems": []},
]


def idempotency_key(case_id: str, doc_ids: list[str], force: bool, n_extractions: int) -> str:
    digest = hashlib.sha1(("|".join(sorted(doc_ids)) + f"|{force}").encode()).hexdigest()[:10]
    return f"{case_id}:extract:{digest}:{n_extractions}"


def _avg(fields: list[Rec]) -> float | None:
    return round(sum(f["confidence"] for f in fields) / len(fields), 4) if fields else None


def _doc_patch(x: ex.DocExtraction) -> Rec:
    status = "fallback" if x.source == "fallback" else "not_applicable" if x.source == "skipped" else "extracted"
    meta = x.meta or {}
    return {"extractionStatus": status, "documentIssue": meta.get("documentIssue"),
            "extraction": {"source": x.source, "fieldCount": len(x.fields), "avgConfidence": _avg(x.fields),
                           "legibility": meta.get("overallLegibility"), "notes": meta.get("extractionNotes", []),
                           "model": x.model, "recordId": x.record_id, "imageIssues": meta.get("imageIssues", []),
                           "ambiguousCharacters": meta.get("ambiguousCharacters", []),
                           "error": {"code": x.error[0], "message": x.error[1]} if x.error else None}}


async def handle(ctx: RunContext, payload: Rec) -> None:
    t0 = time.monotonic()
    case_id = payload["caseId"]
    force = bool(payload.get("force"))
    store = get_store()
    mode = await vertex_failure_mode()

    # 1 · upload ------------------------------------------------------------
    await ctx.step("upload", detail="Collecting documents")
    b = await load_bundle(case_id)
    if not b.docs:
        await ctx.fail("upload", "NO_DOCUMENTS", "This case has no documents to read. Upload at least one.", False)
    await ctx.system("DMS", "calling")
    for d in b.docs:
        if not await asyncio.to_thread(document_service.doc_path(d).exists):
            await ctx.fail("upload", "FILE_MISSING", f"{d['originalFilename']} is missing from storage. Upload it again.", False)
        await ctx.item(d["id"], "queued", **doc_item(d))
    await ctx.system("DMS", "done")
    await ctx.done("upload", detail=f"{len(b.docs)} document{'s' if len(b.docs) != 1 else ''}")

    # 2 · classify -----------------------------------------------------------
    await ctx.step("classify", detail="Checking each file")
    todo = [d for d in b.docs if not d.get("classifiedAs")]
    docs = await classify_documents(ctx, b.case, b.docs, "classify") if todo else b.docs
    await ctx.done("classify", detail=f"{len(todo)} classified now, {len(docs) - len(todo)} already known" if todo
                   else f"All {len(docs)} already classified")

    # 3 · ocr ------------------------------------------------------------------
    await ctx.step("ocr", detail="Opening files")
    pages = 0
    for i, d in enumerate(docs, 1):
        try:
            await document_service.gemini_input(d)         # opens the file; converts Word/Excel to text
        except Exception:  # noqa: BLE001
            await ctx.log("warn", f"{d['originalFilename']} could not be opened; it will be skipped")
            await ctx.item(d["id"], "unreadable", **doc_item(d), error="The file could not be opened")
            continue
        pages += d.get("pageCount") or 1
        await ctx.item(d["id"], "prepared", **doc_item(d), legibility=d.get("legibility"))
        await ctx.progress("ocr", i / len(docs), d["originalFilename"])
    await ctx.done("ocr", detail=f"{pages} page{'s' if pages != 1 else ''} across {len(docs)} documents")

    # 4 · extract --------------------------------------------------------------
    await ctx.step("extract", detail="Sending documents to Gemini")
    await ctx.system("VERTEX_AI", "calling")
    finished = 0

    async def on_start(d: Rec) -> None:
        await ctx.item(d["id"], "extracting", **doc_item(d))

    async def on_done(d: Rec, x: ex.DocExtraction) -> None:
        nonlocal finished
        finished += 1
        status = {"fallback": "fallback", "skipped": "skipped"}.get(x.source, "extracted")
        await ctx.item(d["id"], status, **doc_item(d), fields=len(x.fields), avgConfidence=_avg(x.fields), source=x.source,
                       cached=x.source == "cached", legibility=(x.meta or {}).get("overallLegibility"),
                       issue=(x.meta or {}).get("documentIssue"), latencyMs=x.latency_ms,
                       error=x.error[1] if x.error else None)
        if x.source == "vertex":
            await ctx.log("info", f"Gemini returned {len(x.fields)} fields from {d['originalFilename']}")
        elif x.source == "fallback":
            await ctx.log("warn", f"{d['originalFilename']}: fallback extractor used (AI unavailable)")
        await ctx.progress("extract", finished / max(1, len(docs)), f"{finished} of {len(docs)} documents read")

    extractions, failures = await ex.extract_all(docs, b.case, b.customer, b.org, force=force, mode=mode,
                                                 hooks=ex.Hooks(on_start, on_done))
    await ctx.system("VERTEX_AI", "error" if failures else "done")
    if failures:
        names = ", ".join(d["originalFilename"] for d, _ in failures)
        await ctx.fail("extract", failures[0][1].code,
                       f"The AI could not read {names} ({failures[0][1].message}). Retry, or continue in fallback mode.", True)
    fb_docs = [x for x in extractions if x.source == "fallback"]
    n_fields = sum(len(x.fields) for x in extractions)
    await ctx.done("extract", detail=f"{n_fields} fields from {len(extractions)} documents",
                   warning=f"{len(fb_docs)} document{'s' if len(fb_docs) != 1 else ''} extracted in fallback mode (AI unavailable)"
                   if fb_docs else None)

    # 5 · cross_check -----------------------------------------------------------
    await ctx.step("cross_check", detail="Comparing the same facts across documents")
    merged = ex.add_intake_fields(ex.merge_fields(extractions), b.case)
    checklist = case_service.compute_checklist(b.cfg, b.case["businessType"], docs, b.case,
                                               validation_service.fields_by_path(merged))
    if len(fb_docs) == len(extractions):
        # Nothing was actually read from the documents, so there is nothing real to cross-check.
        cross = {"fields": [], "summary": ex._summary([]), "blockers": [], "missingRequiredDocuments": [], "rationale": [],
                 "source": "skipped", "judged": [], "rationaleStatus": "n/a", "recordId": None}
        mismatches: list[Rec] = []
        await ctx.log("warn", "Cross-check skipped: the documents were not read by AI, so there is nothing real to compare")
        await ctx.done("cross_check", detail="Skipped (fallback mode)",
                       warning="Not cross-checked: the documents were not read by AI")
    else:
        cands = ex.cross_candidates(extractions)
        await ctx.system("VERTEX_AI", "calling")
        cross = await ex.cross_check(cands, b.case, checklist, [d["classifiedAs"] for d in docs if d.get("classifiedAs")])
        await ctx.system("VERTEX_AI", "done")
        mismatches = ex.apply_cross_check(merged, cross)
        n = cross["summary"]["fieldsChecked"]
        judged = cross.get("judged") or []
        if cross["source"] == "vertex":
            await ctx.log("info", f"{n - len(judged)} of {n} fields agree across documents; Gemini judged {len(judged)} "
                                  f"discrepanc{'y' if len(judged) == 1 else 'ies'}, {len(mismatches)} need confirmation")
        else:
            await ctx.log("info", f"{n} fields compared across documents: " +
                          (f"{len(mismatches)} need confirmation (rule-based)" if mismatches else "all agree, no AI judgement needed"))
        await ctx.done("cross_check", detail=f"{n} fields compared, {len(mismatches)} to confirm",
                       warning="Reasoning could not be verified; rule-based comparison used"
                       if cross.get("rationaleStatus") == "unverified" else None)

    # 6 · validate --------------------------------------------------------------
    await ctx.step("validate", detail="Running business rules")
    vals = validation_service.fields_by_path(merged)
    try:
        if b.case.get("product") == "LIFE":
            dup = await integration_sim.check_duplicate_life(
                vals.get("insured.kraPin"), vals.get("life.planType"), ctx, case_id, b.case.get("renewalOfPolicyId"))
        else:
            dup = await integration_sim.check_duplicate(vals.get("vehicle.registrationNo"), vals.get("insured.kraPin"), ctx, case_id)
    except integration_sim.CoreUnavailable as e:
        await ctx.fail("validate", e.code, e.message, True)
    validation = validation_service.evaluate(b.case, checklist, merged, mismatches, cross["blockers"], b.cfg, dup)
    failed = [r for r in validation["businessRules"] if r["pass"] is False and r["severity"] == "blocker"]
    await ctx.done("validate", detail=f"{len(failed)} blocking issue{'s' if len(failed) != 1 else ''}" if failed
                   else "All rules passed")

    # 7 · score -----------------------------------------------------------------
    await ctx.step("score", detail="Calculating confidence")
    third_party = vals.get("cover.type") == "third_party"
    overall = validation_service.overall_confidence(merged, third_party, b.case.get("product", "MOTOR_PRIVATE"),
                                                          b.case.get("businessType", "new_business"))
    n_before = len([e for e in await store.read("extractions") if e["caseId"] == case_id])
    ext_id = f"EXT-{uuid.uuid4().hex[:8]}"
    models = [x.model for x in extractions if x.model]
    record = {
        "id": ext_id, "caseId": case_id, "runAt": iso_now(), "workflowRunId": ctx.request_id,
        "source": "fallback" if fb_docs else "vertex", "partialFallback": bool(fb_docs) and len(fb_docs) < len(extractions),
        "fallbackDocuments": [x.doc_id for x in fb_docs], "model": models[0] if models else None,
        "durationMs": int((time.monotonic() - t0) * 1000), "overallConfidence": overall, "fields": merged,
        "mismatches": mismatches, "missingItems": validation["missingDocuments"],
        "documents": [{"documentId": x.doc_id, "docType": x.doc_type, "source": x.source, "fieldCount": len(x.fields),
                       "recordId": x.record_id,
                       **{k: (x.meta or {}).get(k) for k in ("overallLegibility", "documentIssue", "extractionNotes")}}
                      for x in extractions],
        "crossCheck": {k: cross.get(k) for k in ("summary", "blockers", "rationale", "rationaleStatus", "source", "recordId",
                                                 "fields", "error", "judged")},
        "rawResponsePath": None, "version": n_before + 1,
    }
    async with store.transaction(["cases", "extractions", "documents", "audit"]) as tx:
        tx.insert("extractions", record, action="extraction.create", summary=f"Extracted {len(merged)} fields")
        for x in extractions:
            tx.update("documents", x.doc_id, _doc_patch(x), action="document.extract",
                      summary=f"{len(x.fields)} fields ({x.source})")
        case = tx.get("cases", case_id)
        patch = {**ex.case_patch(case, merged), "extractionId": ext_id, "checklist": checklist, "validation": validation,
                 "documentIds": [d["id"] for d in docs]}
        if case["status"] == "extracting":
            case_state.transition(
                tx, case_id, "ocr_review", actor_user_id=ctx.user_id, actor_role="system", event="extraction_completed",
                label=f"Extracted {len(merged)} fields from {len(extractions)} documents ({overall:.0%} confidence)",
                meta={"extractionId": ext_id, "source": record["source"]}, patch=patch)
        else:
            tx.update("cases", case_id, patch, action="case.extraction_applied", summary="Extraction applied")
    await ctx.done("score", detail=f"{overall:.0%} overall confidence")

    review = [f for f in merged if f["confidence"] < b.cfg["thresholds"]["confidenceReviewBelow"]
              and f["path"] in validation["lowConfidence"]["review"]]
    ctx.result = {
        "caseId": case_id, "extractionId": ext_id, "fieldCount": len(merged), "documentCount": len(extractions),
        "overallConfidence": overall, "durationMs": record["durationMs"], "model": record["model"],
        "source": record["source"], "fallbackDocuments": [x.doc_id for x in fb_docs],
        "needingReview": len(validation["lowConfidence"]["review"]) + len(validation["lowConfidence"]["block"]),
        "lowConfidenceReview": len(review), "blocking": len(validation["lowConfidence"]["block"]),
        "mismatches": len(mismatches), "missingItems": validation["missingDocuments"], "blockers": validation["blockers"],
        "crossCheckSource": cross["source"], "rationaleStatus": cross.get("rationaleStatus"),
    }


async def on_failure(rec: Rec, payload: Rec) -> None:
    """A failed extraction must not strand the case in `extracting`."""
    case_id = payload["caseId"]
    back = payload.get("previousStatus") or "submitted_to_broker"
    async with get_store().transaction(["cases"]) as tx:
        case = tx.try_get("cases", case_id)
        if case and case["status"] == "extracting" and case_state.can_move("extracting", back):
            case_state.transition(tx, case_id, back, actor_user_id=rec.get("triggeredBy"), actor_role="system",
                                  event="extraction_failed", label="Extraction did not complete",
                                  meta={"error": (rec.get("error") or {}).get("code")})

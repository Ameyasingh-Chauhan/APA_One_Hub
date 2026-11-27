"""WF-01 — Intake: receive uploaded documents, classify each one, refresh the checklist.

Triggered after documents are uploaded to a case (broker New submission, customer wizard).
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.services import case_service, case_state, document_service
from app.store.json_store import get_store
from app.workflows.common import classify_documents, doc_item, load_bundle
from app.workflows.runner import RunContext

Rec = dict[str, Any]

STEPS = [
    {"id": "receive", "label": "Receive documents", "description": "Store the files and check they open", "systems": ["DMS"]},
    {"id": "classify", "label": "Classify documents", "description": "Work out what each file is", "systems": ["VERTEX_AI"]},
    {"id": "checklist", "label": "Check required documents", "description": "Tick off the document checklist", "systems": []},
]


async def handle(ctx: RunContext, payload: Rec) -> None:
    case_id = payload["caseId"]
    only = set(payload.get("documentIds") or [])
    b = await load_bundle(case_id)
    docs = [d for d in b.docs if not only or d["id"] in only]

    await ctx.step("receive", detail=f"{len(docs)} file{'s' if len(docs) != 1 else ''}")
    await ctx.system("DMS", "calling")
    for d in docs:
        ok = (await asyncio.to_thread(document_service.doc_path(d).exists))
        if not ok:
            await ctx.fail("receive", "FILE_MISSING", f"{d['originalFilename']} is missing from storage. Upload it again.", False)
        await ctx.item(d["id"], "received", **doc_item(d))
    await ctx.system("DMS", "done")
    await ctx.done("receive", detail=f"{len(docs)} file{'s' if len(docs) != 1 else ''} stored")

    await ctx.step("classify", detail="Reading the first page of each file")
    classified = await classify_documents(ctx, b.case, docs, "classify")
    issues = [f"{d['originalFilename']}: {d['documentIssue']}" for d in classified if d.get("documentIssue")]
    fb = [d for d in classified if d.get("classificationSource") == "fallback"]
    await ctx.done("classify", detail=f"{len(classified)} classified",
                   warning=f"{len(fb)} classified from the file name only (AI unavailable)" if fb else None)

    await ctx.step("checklist")
    store = get_store()
    async with store.transaction(["cases", "documents"]) as tx:
        case = tx.get("cases", case_id)
        live = [d for d in tx.read("documents") if d.get("caseId") == case_id and not d.get("superseded")]
        checklist = case_service.compute_checklist(b.cfg, case["businessType"], live, case)
        case_state.append_timeline(
            tx, case_id, actor_user_id=ctx.user_id, actor_role="broker", event="documents_added",
            label=f"{len(docs)} document{'s' if len(docs) != 1 else ''} added",
            patch={"documentIds": [d["id"] for d in live], "checklist": checklist})
    missing = case_service.missing_required(checklist)
    await ctx.done("checklist", detail=f"{len(missing)} required document{'s' if len(missing) != 1 else ''} still missing"
                   if missing else "All required documents present")
    ctx.result = {"caseId": case_id, "classified": len(classified), "checklist": checklist, "missing": missing, "issues": issues,
                  "documents": [doc_item(d, id=d["id"], legibility=d.get("legibility"), issue=d.get("documentIssue"),
                                         source=d.get("classificationSource")) for d in classified]}

"""Helpers shared by the workflow handlers: loading a case bundle, classifying documents
(WF-01 and the classify step of WF-02), and the ai failure policy."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from app.ai import extraction
from app.ai.field_sets import CATEGORY_LABEL, CHECKLIST_KEY
from app.ai.gemini import AiUnavailable
from app.services import document_service
from app.store.json_store import get_store

Rec = dict[str, Any]


@dataclass
class Bundle:
    case: Rec
    docs: list[Rec]
    customer: Rec | None
    org: Rec | None
    cfg: Rec


async def load_bundle(case_id: str) -> Bundle:
    store = get_store()
    case = await store.get("cases", case_id)
    docs = [d for d in await store.read("documents") if d.get("caseId") == case_id and not d.get("superseded")]
    docs.sort(key=lambda d: d["uploadedAt"])
    customer = next((c for c in await store.read("customers") if c["id"] == case["customerId"]), None)
    org = next((o for o in await store.read("organisations") if o["id"] == case["organisationId"]), None)
    return Bundle(case, docs, customer, org, await store.read("config"))


async def vertex_failure_mode() -> str:
    return (await get_store().read("config")).get("ai", {}).get("onVertexFailure", "fallback")


def doc_item(doc: Rec, **extra: Any) -> Rec:
    """The payload of a per-document `item` event."""
    cat = doc.get("classifiedAs")
    return {"filename": doc["originalFilename"], "pages": doc.get("pageCount"), "category": cat,
            "label": CATEGORY_LABEL.get(cat or "", None), "confidence": doc.get("classificationConfidence"), **extra}


async def classify_documents(ctx: Any, case: Rec, docs: list[Rec], step_id: str, *, force: bool = False) -> list[Rec]:
    """Classify every unclassified document (Gemini; labelled filename fallback). Emits one `item`
    event per document so the chips appear one by one. Returns the full, updated document list
    (a multi-document PDF is split into one document per segment)."""
    store = get_store()
    mode = await vertex_failure_mode()
    todo = [d for d in docs if force or not d.get("classifiedAs")]
    failures: list[tuple[Rec, AiUnavailable]] = []
    done_count = 0
    lock = asyncio.Lock()
    updated: dict[str, Rec] = {d["id"]: d for d in docs}
    extra_docs: list[Rec] = []
    superseded: set[str] = set()

    for d in docs:
        if d not in todo:
            await ctx.item(d["id"], "classified", **doc_item(d, source="existing"))

    async def one(doc: Rec) -> None:
        nonlocal done_count
        await ctx.item(doc["id"], "classifying", **doc_item(doc))
        await ctx.system("VERTEX_AI", "calling")
        try:
            res = await extraction.classify_document(doc, case["businessType"], case.get("product", "MOTOR_PRIVATE"))
        except AiUnavailable as e:
            if mode == "stop":
                failures.append((doc, e))
                await ctx.item(doc["id"], "failed", **doc_item(doc), error=e.message)
                return
            res = extraction.classify_fallback(doc["originalFilename"], case.get("product", "MOTOR_PRIVATE"))
            res["error"] = e.message
            await ctx.log("warn", f"{doc['originalFilename']}: AI unavailable, classified from the file name instead")
        patch: Rec = {
            "classifiedAs": res["category"], "classificationConfidence": res["confidence"],
            "checklistKey": CHECKLIST_KEY.get(res["category"]), "legibility": res["legibility"],
            "isHandwritten": res["isHandwritten"], "isPhotograph": res["isPhotograph"], "classificationSource": res["source"],
            "classificationReasoning": res["reasoning"], "filenameConflict": res["filenameConflict"],
            "completenessIssue": res["completenessIssue"], "documentIssue": res["documentIssue"],
        }
        children: list[Rec] = []
        segs = res["segments"]
        if res["isMultiDocument"] and len(segs) >= 2 and doc["storedPath"].endswith(".pdf"):
            try:
                children = await document_service.split_pdf_document(doc, segs)
            except Exception:  # noqa: BLE001 — a failed split just leaves the document whole
                await ctx.log("warn", f"{doc['originalFilename']}: could not split into separate documents")
        async with lock:
            async with store.transaction(["documents"]) as tx:
                if children:
                    tx.update("documents", doc["id"], {**patch, "superseded": True, "splitInto": [c["id"] for c in children]},
                              action="document.split", summary=f"{doc['originalFilename']} split into {len(children)} documents")
                    for c in children:
                        tx.insert("documents", {**c, "legibility": res["legibility"], "classificationSource": res["source"]})
                else:
                    tx.update("documents", doc["id"], patch, action="document.classify",
                              summary=f"Classified as {CATEGORY_LABEL.get(res['category'])}")
            if children:
                superseded.add(doc["id"])
                extra_docs.extend(children)
            else:
                updated[doc["id"]] = {**doc, **patch}
            done_count += 1
            await ctx.progress(step_id, done_count / max(1, len(todo)), f"{done_count} of {len(todo)} classified")
        if children:
            await ctx.item(doc["id"], "split", **doc_item({**doc, **patch}), into=[c["originalFilename"] for c in children])
            for c in children:
                await ctx.item(c["id"], "classified", **doc_item(c), source=res["source"])
        else:
            await ctx.item(doc["id"], "classified", **doc_item({**doc, **patch}), source=res["source"],
                           legibility=res["legibility"], issue=res["documentIssue"], filenameConflict=res["filenameConflict"],
                           completenessIssue=res["completenessIssue"], reasoning=res["reasoning"])

    if todo:
        await asyncio.gather(*(one(d) for d in todo))
    if failures:
        names = ", ".join(d["originalFilename"] for d, _ in failures)
        await ctx.fail(step_id, failures[0][1].code,
                       f"The AI could not classify: {names} ({failures[0][1].message}). Retry, or continue in fallback mode.", True)
    out = [v for k, v in updated.items() if k not in superseded] + extra_docs
    out.sort(key=lambda d: d["uploadedAt"])
    return out

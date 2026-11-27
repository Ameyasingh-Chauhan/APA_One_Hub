from __future__ import annotations

import asyncio
import re
from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from app.ai.field_sets import CATEGORY_LABEL, CHECKLIST_KEY
from app.core import ApiError, Forbidden, iso_now, ok
from app.services import case_service, case_state, document_service, notification_service
from app.services.scope import is_broker, is_customer
from app.services.auth_service import current_user
from app.store.json_store import get_store
from app.workflows import runner

router = APIRouter(prefix="/api", tags=["documents"])
Rec = dict[str, Any]

# Documents may be added while the case is still being prepared; once the OCR-review gate is
# passed the document set is frozen (docs/04: delete "only before the OCR-review gate is approved").
UPLOADABLE = {"draft", "submitted_to_broker", "awaiting_customer_docs", "ocr_review", "extracting"}


class ClassifyBody(BaseModel):
    documentIds: list[str] | None = None


class ReclassifyBody(BaseModel):
    classifiedAs: str


async def _scoped_doc(user: Rec, doc_id: str) -> tuple[Rec, Rec | None]:
    doc = await get_store().get("documents", doc_id)
    case = None
    if doc.get("caseId"):
        case = await case_service.scoped_case(user, doc["caseId"])
    elif doc.get("claimId"):
        claim = await get_store().get("claims", doc["claimId"])
        from app.services.scope import can_see
        if not can_see(user, claim):
            raise Forbidden()
    else:
        raise Forbidden()
    return doc, case


@router.post("/cases/{case_id}/documents")
async def upload(case_id: str, files: list[UploadFile] = File(...), user: Rec = Depends(current_user)) -> Rec:
    case = await case_service.scoped_case(user, case_id)
    if case["status"] not in UPLOADABLE:
        raise ApiError("UPLOAD_CLOSED", "Documents can't be added at this stage.", 409)
    saved: list[Rec] = []
    rejected: list[Rec] = []
    for f in files:
        try:
            saved.append(await document_service.save_upload(f, user=user, case_id=case_id))
        except ApiError as e:
            rejected.append({"filename": document_service.display_name(f.filename), "code": e.code, "message": e.message})
    if not saved and rejected:
        raise ApiError(rejected[0]["code"], rejected[0]["message"], 422)
    async with get_store().transaction(["documents", "cases", "customers", "organisations", "notifications", "audit"]) as tx:
        for d in saved:
            tx.insert("documents", d, action="document.upload", summary=f"Uploaded {d['originalFilename']}")
        c = tx.get("cases", case_id)
        patch: Rec = {"documentIds": [*c.get("documentIds", []), *[d["id"] for d in saved]]}
        if c["status"] == "awaiting_customer_docs" and is_customer(user) and saved:
            # The customer has answered the broker's request: the case goes back to the broker, and the gates the
            # request sent back are reopened (their earlier decisions are kept in each gate's history).
            gates = dict(c.get("gates") or {})
            for k in ("1", "2", "3"):
                g = gates.get(k)
                if g and g.get("status") in ("rejected", "approved"):
                    gates[k] = {"status": "pending", "by": None, "at": None, "comment": None, "modifications": [], "requestedItems": [],
                                "history": [*g.get("history", []), {x: g.get(x) for x in ("status", "by", "at", "comment")}]}
            case_state.transition(tx, case_id, "submitted_to_broker", actor_user_id=user["id"], actor_role="customer",
                                  event="documents_added", label=f"Customer supplied {len(saved)} document(s)",
                                  meta={"count": len(saved)}, patch={"documentIds": patch["documentIds"], "gates": gates,
                                                                    "requestedItems": [], "requestComment": None, "requestFromStage": None, "stage": 1})
            customer = tx.get("customers", c["customerId"])
            org = tx.get("organisations", c["organisationId"])
            notification_service.notify(
                tx, "documents_supplied", customer=None, broker_user_ids=await case_service.broker_user_ids(c["organisationId"]),
                href_customer=None, href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), ref=case_id,
                customer_name=customer["fullName"], broker=org["name"])
        else:
            tx.update("cases", c["id"], patch, action="case.documents", summary=f"{len(saved)} document(s) uploaded")
    return ok({"documents": saved, "rejected": rejected})


@router.post("/cases/{case_id}/documents/classify")
async def classify(case_id: str, body: ClassifyBody, user: Rec = Depends(current_user)) -> Rec:
    """Queue WF-01 for the given (or every unclassified) document: chips appear one by one over SSE."""
    await case_service.scoped_case(user, case_id)
    docs = [d for d in await get_store().read("documents") if d.get("caseId") == case_id and not d.get("superseded")]
    ids = body.documentIds or [d["id"] for d in docs if not d.get("classifiedAs")]
    if not ids:
        raise ApiError("NOTHING_TO_CLASSIFY", "Every document is already classified.", 422)
    run = await runner.start("WF-01", entity_type="case", entity_id=case_id, user_id=user["id"],
                             payload={"caseId": case_id, "documentIds": ids})
    return ok({"requestId": run["id"], "correlationId": run["correlationId"], "workflowId": "WF-01",
               "steps": [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in run["steps"]], "run": run})


@router.patch("/documents/{doc_id}")
async def reclassify(doc_id: str, body: ReclassifyBody, user: Rec = Depends(current_user)) -> Rec:
    """The broker overrides what a document was recognised as. Recorded on the open gate and in the audit trail."""
    if not is_broker(user):
        raise Forbidden("Only the broker changes what a document is.")
    doc, case = await _scoped_doc(user, doc_id)
    if case is None:
        raise Forbidden()
    if body.classifiedAs not in CATEGORY_LABEL:
        raise ApiError("UNKNOWN_CATEGORY", "That is not a document type this portal knows.", 422)
    if case["status"] not in UPLOADABLE:
        raise ApiError("RECLASSIFY_CLOSED", "Documents can't be re-classified at this stage.", 409)
    store = get_store()
    cfg = await store.read("config")
    async with store.transaction(["documents", "cases", "audit"]) as tx:
        before = doc.get("classifiedAs")
        tx.update("documents", doc_id, {"classifiedAs": body.classifiedAs, "checklistKey": CHECKLIST_KEY.get(body.classifiedAs),
                                        "classificationConfidence": 1.0, "classificationSource": "manual",
                                        "classificationReasoning": f"Set by the broker (was {before})."},
                  action="document.reclassify", summary=f"{doc['originalFilename']}: {before} → {body.classifiedAs}")
        c = tx.get("cases", case["id"])
        docs = [d for d in tx.read("documents") if d.get("caseId") == c["id"]]
        checklist = case_service.compute_checklist(cfg, c["businessType"], docs, c)
        gates = dict(c.get("gates") or {})
        stage = "1" if c["status"] == "submitted_to_broker" else "2" if c["status"] == "ocr_review" else None
        if stage:
            g = dict(gates.get(stage) or {"status": "pending", "by": None, "at": None, "comment": None, "modifications": []})
            g["modifications"] = [*g.get("modifications", []), {"path": f"document:{doc['originalFilename']}", "before": before,
                                                                "after": body.classifiedAs, "reason": "Re-classified by the broker",
                                                                "by": user["id"], "at": iso_now()}]
            gates[stage] = g
        tx.update("cases", c["id"], {"checklist": checklist, "gates": gates}, action="case.checklist", summary="Checklist recomputed")
        tx.write_audit(action="document.reclassify", entity_type="document", entity_id=doc_id,
                       summary=f"Re-classified {doc['originalFilename']}", before={"classifiedAs": before}, after={"classifiedAs": body.classifiedAs})
    return ok(await store.get("documents", doc_id))


@router.get("/documents/{doc_id}")
async def metadata(doc_id: str, user: Rec = Depends(current_user)) -> Rec:
    doc, _ = await _scoped_doc(user, doc_id)
    return ok(doc)


def _ascii_name(name: str) -> str:
    return re.sub(r'[^A-Za-z0-9._ \-()]', "_", name)[:120] or "document"


@router.get("/documents/{doc_id}/file")
async def file(doc_id: str, user: Rec = Depends(current_user)) -> FileResponse:
    doc, _ = await _scoped_doc(user, doc_id)
    path = document_service.doc_path(doc)
    if not path.exists():
        raise ApiError("FILE_MISSING", "This document's file is missing from storage.", 404)
    return FileResponse(path, media_type=doc["mimeType"],
                        headers={"Content-Disposition": f'inline; filename="{_ascii_name(doc["originalFilename"])}"',
                                 "Cache-Control": "private, max-age=300"})


@router.get("/documents/{doc_id}/thumb")
async def thumb(doc_id: str, user: Rec = Depends(current_user)) -> Response:
    doc, _ = await _scoped_doc(user, doc_id)
    data = await document_service.read_thumbnail_bytes(doc)
    return Response(content=data or document_service.thumb_png_placeholder(), media_type="image/png",
                    headers={"Cache-Control": "private, max-age=300"})


@router.get("/documents/{doc_id}/pages/{page}")
async def page_image(doc_id: str, page: int, user: Rec = Depends(current_user)) -> Response:
    """A page of the document as a PNG (for the review viewer's highlight overlays)."""
    doc, _ = await _scoped_doc(user, doc_id)
    data = await asyncio.to_thread(document_service.render_page_png, doc, page)
    if data is None:
        raise ApiError("PAGE_UNAVAILABLE", "That page cannot be shown as an image.", 404)
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@router.delete("/documents/{doc_id}")
async def delete(doc_id: str, user: Rec = Depends(current_user)) -> Rec:
    doc, case = await _scoped_doc(user, doc_id)
    if case is None or case["status"] not in UPLOADABLE:
        raise ApiError("DELETE_CLOSED", "This document can't be removed any more.", 409)
    if (case.get("gates", {}).get("2") or {}).get("status") == "approved":
        raise ApiError("DELETE_CLOSED", "The extracted data has been approved, so documents can't be removed.", 409)
    async with get_store().transaction(["documents", "cases"]) as tx:
        tx.delete("documents", doc_id, action="document.delete", summary=f"Removed {doc['originalFilename']}")
        c = tx.get("cases", case["id"])
        tx.update("cases", c["id"], {"documentIds": [i for i in c.get("documentIds", []) if i != doc_id]},
                  action="case.documents", summary="Document removed")
    for rel in (doc["storedPath"], doc.get("thumbnailPath")):
        if rel:
            (document_service.settings.data_path / rel).unlink(missing_ok=True)
    return ok({"deleted": doc_id})

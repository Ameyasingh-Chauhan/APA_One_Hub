"""Human corrections to the extracted data (the OCR-review screen, docs/05 section 2 step 3).

Every correction is persisted at once, never batched. It re-runs the (pure, no-AI) validation, refreshes the case
header, resolves any cross-document mismatch on that field, writes an audit entry, and, if a gate is open, is
recorded on that gate as a modification (`{path, before, after, reason}`).
"""

from __future__ import annotations

from typing import Any

from app.ai import extraction as ex
from app.ai import field_sets as fs
from app.core import ApiError, Forbidden, iso_now
from app.products import product_of
from app.services import case_service, validation_service
from app.services.scope import is_broker
from app.store.json_store import Tx, get_store

Rec = dict[str, Any]

EDITABLE_STATUSES = {"ocr_review", "proposal_review"}
# The gate that is open for each editable status (corrections are recorded on it).
GATE_FOR_STATUS = {"ocr_review": "2", "proposal_review": "3"}


def _manual_field(path: str, value: Any, by: str) -> Rec:
    d = fs.CANON.get(path)
    if d is None:
        raise ApiError("UNKNOWN_FIELD", f"'{path}' is not a field this product records.", 422)
    return {"path": d.path, "label": d.label, "group": d.group, "kind": d.kind, "value": value, "confidence": 1.0,
            "documentId": None, "docType": "manual", "sourcePage": None, "verbatim": None, "box": None, "originalValue": None,
            "corrected": True, "correctedBy": by, "source": "manual", "rawPath": path, "sources": [],
            "needsConfirmation": False, "resolution": None}


def _typed(value: Any, kind: str) -> Any:
    if isinstance(value, str):
        v = fs.coerce(value, kind)
        if isinstance(v, str) and kind == "str" and v.lower() in ("true", "false"):
            return v.lower() == "true"
        return v
    return value


def _record_on_gate(case: Rec, status: str, change: Rec) -> Rec:
    stage = GATE_FOR_STATUS.get(status)
    gates = dict(case.get("gates") or {})
    if stage and (gates.get(stage) or {}).get("status", "pending") == "pending":
        g = dict(gates.get(stage) or {"status": "pending", "by": None, "at": None, "comment": None, "modifications": []})
        g["modifications"] = [*g.get("modifications", []), change]
        gates[stage] = g
    return gates


def _revalidate(tx: Tx, case: Rec, extraction: Rec, fields: list[Rec], mismatches: list[Rec], cfg: Rec) -> Rec:
    cross_blockers = ((extraction.get("crossCheck") or {}).get("blockers")) or []
    prev = case.get("validation") or {}
    # Cross-document blockers belong to mismatches a human has now resolved: drop them once none are open.
    if not any(not m.get("resolved") for m in mismatches):
        cross_blockers = []
    checklist = case.get("checklist") or []
    return validation_service.evaluate(case, checklist, fields, mismatches, cross_blockers, cfg, prev.get("duplicateCheck"))


async def edit_field(user: Rec, case_id: str, *, path: str, value: Any = None, has_value: bool = False, undo: bool = False,
                     confirm: bool = False, reason: str | None = None) -> Rec:
    if not is_broker(user):
        raise Forbidden("Only the broker corrects extracted data.")
    store = get_store()
    cfg = await store.read("config")
    async with store.transaction(["cases", "extractions", "audit"]) as tx:
        case = tx.get("cases", case_id)
        case_service.assert_can_see(user, case)
        if case["status"] not in EDITABLE_STATUSES:
            raise ApiError("NOT_EDITABLE", "Extracted data can be changed during OCR review and proposal review only.", 409)
        extraction = case_service.latest_extraction(tx.read("extractions"), case)
        if extraction is None:
            raise ApiError("NO_EXTRACTION", "This case has not been extracted yet.", 404)
        fields = [dict(f) for f in extraction["fields"]]
        mismatches = [dict(m) for m in extraction.get("mismatches", [])]
        field = next((f for f in fields if f["path"] == path), None)
        now = iso_now()
        before = None if field is None else field.get("value")

        if undo:
            if field is None or not field.get("corrected"):
                raise ApiError("NOTHING_TO_UNDO", "That field has not been changed.", 409)
            if field.get("source") == "manual":
                fields = [f for f in fields if f["path"] != path]
                field = None
                after = None
            else:
                field.update(value=field.get("originalValue"), corrected=False, correctedBy=None, confirmed=False)
                after = field["value"]
            action, summary = "extraction.field_reverted", f"Reverted {path}"
        elif confirm:
            if field is None:
                raise ApiError("UNKNOWN_FIELD", "That field has no value to confirm.", 404)
            field.update(confirmed=True, confirmedBy=user["id"], confirmedAt=now)
            after = field["value"]
            action, summary = "extraction.field_confirmed", f"Confirmed {path}"
        elif has_value:
            if field is None:
                field = _manual_field(path, _typed(value, fs.CANON[path].kind if path in fs.CANON else "str"), user["id"])
                fields.append(field)
            else:
                new = _typed(value, field.get("kind", "str"))
                if field.get("originalValue") is None and not field.get("corrected"):
                    field["originalValue"] = before
                field.update(value=new, corrected=new != field.get("originalValue"), correctedBy=user["id"] if new != field.get("originalValue") else None,
                             needsConfirmation=False, confirmed=True)
                field["resolution"] = None if field.get("resolution") is None else {**field["resolution"], "requiresHumanConfirmation": False}
            after = field["value"]
            action, summary = "extraction.field_corrected", f"Corrected {path}"
        else:
            raise ApiError("NOTHING_TO_DO", "Send a value, an undo or a confirm.", 422)

        # A hand edit decides the question a mismatch was asking.
        for m in mismatches:
            if m.get("field") == path and not undo:
                m.update(resolved=True, resolvedValue=after, resolvedBy=user["id"], resolvedAt=now)
            elif m.get("field") == path and undo:
                m.update(resolved=False, resolvedValue=None, resolvedBy=None, resolvedAt=None)

        extraction_patch = {"fields": fields, "mismatches": mismatches, "updatedAt": now}
        tx.update("extractions", extraction["id"], extraction_patch, action="extraction.edit", summary=summary)
        merged_case = {**case, **ex.case_patch(case, fields)}
        validation = _revalidate(tx, merged_case, extraction, fields, mismatches, cfg)
        change = {"path": path, "before": before, "after": after, "reason": reason, "by": user["id"], "at": now,
                  "kind": "revert" if undo else "confirm" if confirm else "correction"}
        gates = _record_on_gate(case, case["status"], change) if action != "extraction.field_confirmed" else case.get("gates")
        tx.update("cases", case_id, {**ex.case_patch(case, fields), "validation": validation, "gates": gates},
                  action="case.extraction_edit", summary=summary)
        tx.write_audit(action=action, entity_type="case", entity_id=case_id, summary=summary,
                       before={path: before}, after={path: after, "reason": reason})
    return {"field": next((f for f in fields if f["path"] == path), None), "mismatches": mismatches, "validation": validation,
            "overallConfidence": extraction.get("overallConfidence")}


async def resolve_mismatch(user: Rec, case_id: str, *, field: str, document_id: str) -> Rec:
    """Choose which document's value is right for a cross-document mismatch."""
    store = get_store()
    case = await case_service.scoped_case(user, case_id)
    extraction = case_service.latest_extraction(await store.read("extractions"), case)
    if extraction is None:
        raise ApiError("NO_EXTRACTION", "This case has not been extracted yet.", 404)
    m = next((x for x in extraction.get("mismatches", []) if x["field"] == field), None)
    if m is None:
        raise ApiError("NO_MISMATCH", "There is no open difference on that field.", 404)
    cand = next((v for v in m["values"] if v["documentId"] == document_id), None)
    if cand is None:
        raise ApiError("BAD_CANDIDATE", "That document does not state this field.", 422)
    return await edit_field(user, case_id, path=field, value=cand["value"], has_value=True,
                            reason=f"Chose the {cand['docType'].replace('_', ' ')} value over the other document(s)")


def product_required(case: Rec) -> list[str]:
    return fs.required_paths(product_of(case), case.get("businessType", "new_business"))

"""Gate decisions, field corrections and mismatch resolution (docs/04 section 2, docs/07)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import ok
from app.routers.cases import begin_extraction
from app.services import extraction_edit, gate_service
from app.services.auth_service import require_role
from app.store.json_store import get_store

router = APIRouter(prefix="/api", tags=["gates"])
staff = require_role("broker_admin", "underwriter")
broker_only = require_role("broker_admin")
Rec = dict[str, Any]


class DecisionBody(BaseModel):
    decision: str
    comment: str | None = None
    requestedItems: list[str] | None = None
    outcome: str | None = None      # gate 4 reject: decline | refer | return (the checker)


class ChangeBody(BaseModel):
    changes: list[dict[str, Any]]


class ReopenBody(BaseModel):
    comment: str | None = None


class FieldBody(BaseModel):
    path: str
    value: Any = None
    undo: bool = False
    confirm: bool = False
    reason: str | None = None


class ResolveBody(BaseModel):
    field: str
    documentId: str


@router.get("/cases/{case_id}/gates")
async def get_gates(case_id: str, user: Rec = Depends(staff)) -> Rec:
    return ok(await gate_service.gates_view(user, case_id))


@router.post("/cases/{case_id}/gates/{stage}/decision")
async def decide(case_id: str, stage: int, body: DecisionBody, user: Rec = Depends(staff)) -> Rec:
    result = await gate_service.decide(user, case_id, stage, body.decision, comment=body.comment, requested_items=body.requestedItems, outcome=body.outcome)
    if result.pop("startIssue", False):
        from app.workflows import runner
        n = len([r for r in await get_store().read("workflow_runs") if r["entityId"] == case_id and r["workflowId"] == "WF-05"])
        run = await runner.start("WF-05", entity_type="case", entity_id=case_id, user_id=user["id"], payload={"caseId": case_id},
                                 idempotency_key=f"{case_id}:issue:regen:{n}")
        result["run"] = {"requestId": run["id"], "correlationId": run["correlationId"], "workflowId": "WF-05",
                         "steps": [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in run["steps"]]}
    if result.pop("startExtraction", False):
        # Approving intake is what starts the reading: hand back the run so the screen can show the pipeline.
        result["run"] = await begin_extraction(user, case_id, False)
    return ok(result)


@router.post("/cases/{case_id}/gates/{stage}/modify")
async def modify(case_id: str, stage: int, body: ChangeBody, user: Rec = Depends(staff)) -> Rec:
    return ok(await gate_service.record_modification(user, case_id, stage, body.changes))


@router.post("/cases/{case_id}/gates/{stage}/reopen")
async def reopen(case_id: str, stage: int, body: ReopenBody, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await gate_service.reopen(user, case_id, stage, body.comment))


@router.patch("/cases/{case_id}/extraction/fields")
async def patch_field(case_id: str, body: FieldBody, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await extraction_edit.edit_field(
        user, case_id, path=body.path, value=body.value, has_value="value" in body.model_fields_set,
        undo=body.undo, confirm=body.confirm, reason=body.reason))


@router.post("/cases/{case_id}/extraction/mismatches/resolve")
async def resolve(case_id: str, body: ResolveBody, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await extraction_edit.resolve_mismatch(user, case_id, field=body.field, document_id=body.documentId))

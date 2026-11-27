"""Policies and the documents of a policy (docs/04 §2), and the issuing of a case's policy (WF-05)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from app.core import ApiError, ok
from app.services import case_service, policy_service
from app.services.auth_service import current_user, require_role
from app.services.scope import is_admin, is_underwriter
from app.store.json_store import get_store
from app.workflows import runner

router = APIRouter(prefix="/api", tags=["policies"])
Rec = dict[str, Any]


@router.get("/policies")
async def list_policies(q: str = Query(""), status: str | None = Query(None), user: Rec = Depends(current_user)) -> Rec:
    return ok(await policy_service.list_policies(user, q, status))


@router.get("/policies/{policy_id:path}/documents/{kind}")
async def document(policy_id: str, kind: str, download: bool = Query(False), user: Rec = Depends(current_user)) -> FileResponse:
    path, name = await policy_service.document_path(user, policy_id, kind)
    return FileResponse(path, media_type="application/pdf", filename=name if download else None,
                        headers={"Content-Disposition": f'{"attachment" if download else "inline"}; filename="{name}"'})


@router.get("/policies/{policy_id:path}")
async def get_policy(policy_id: str, user: Rec = Depends(current_user)) -> Rec:
    return ok(await policy_service.get_policy(user, policy_id))


@router.get("/cases/{case_id}/policy")
async def case_policy(case_id: str, user: Rec = Depends(current_user)) -> Rec:
    """The policy drafted for this case: wording, figures, documents. The insurer sees it from the draft; the broker once it is issued."""
    return ok(await policy_service.case_policy(user, case_id))


@router.post("/cases/{case_id}/issue")
async def issue(case_id: str, user: Rec = Depends(require_role("broker_admin", "underwriter"))) -> Rec:
    """Start (or restart, after a failure) the policy generation for a case the insurer's system has accepted."""
    case = await case_service.scoped_case(user, case_id)
    if case["status"] != "generating_policy":
        raise ApiError("NOT_GENERATING", "This case is not waiting for its policy to be generated.", 409)
    if not (is_admin(user) or is_underwriter(user) or user.get("organisationId") == case["organisationId"]):
        raise ApiError("FORBIDDEN", "You cannot start this.", 403)
    n = len([r for r in await get_store().read("workflow_runs") if r["entityId"] == case_id and r["workflowId"] == "WF-05"])
    run = await runner.start("WF-05", entity_type="case", entity_id=case_id, user_id=user["id"], payload={"caseId": case_id},
                             idempotency_key=f"{case_id}:issue:retry:{n}")
    return ok({"requestId": run["id"], "correlationId": run["correlationId"], "workflowId": "WF-05",
               "steps": [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in run["steps"]]})

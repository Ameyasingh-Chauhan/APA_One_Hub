"""The proposal form at gate 3: read it, review it (which prints it), download it."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from app.core import ok
from app.services import proposal_service
from app.services.auth_service import require_role

router = APIRouter(prefix="/api", tags=["proposal"])
staff = require_role("broker_admin", "underwriter")
broker_only = require_role("broker_admin")
Rec = dict[str, Any]


@router.get("/cases/{case_id}/proposal")
async def get_proposal(case_id: str, user: Rec = Depends(staff)) -> Rec:
    return ok(await proposal_service.get(user, case_id))


@router.post("/cases/{case_id}/proposal/review")
async def review_proposal(case_id: str, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await proposal_service.review(user, case_id))


@router.get("/cases/{case_id}/proposal/pdf")
async def proposal_pdf(case_id: str, download: bool = Query(False), user: Rec = Depends(staff)) -> FileResponse:
    path, name = await proposal_service.pdf_path(user, case_id)
    return FileResponse(path, media_type="application/pdf", filename=name if download else None,
                        headers={"Content-Disposition": f'{"attachment" if download else "inline"}; filename="{name}"'})

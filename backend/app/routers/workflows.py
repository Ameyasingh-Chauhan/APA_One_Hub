from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from app.core import Forbidden, ok
from app.services import case_service
from app.services.auth_service import current_user, require_role
from app.services.scope import is_customer
from app.store.json_store import get_store
from app.workflows import runner

router = APIRouter(prefix="/api", tags=["workflows"])
broker_only = require_role("broker_admin")
Rec = dict[str, Any]


class StartBody(BaseModel):
    entityType: str = "case"
    entityId: str
    payload: dict[str, Any] = {}


async def _assert_run_visible(user: Rec, run: Rec) -> None:
    """Runs are scoped through the entity they act on."""
    if run["entityType"] == "case":
        await case_service.scoped_case(user, run["entityId"])
    elif run["entityType"] == "claim":
        from app.services import claim_service
        await claim_service.scoped_claim(user, run["entityId"])
    elif run["entityType"] == "payment":
        from app.services import payment_service
        await payment_service.get_payment(user, run["entityId"])
    elif is_customer(user):
        raise Forbidden()


def _public(run: Rec, user: Rec) -> Rec:
    out = {k: v for k, v in run.items() if k != "payload"} if is_customer(user) else dict(run)
    if is_customer(user):
        out.pop("logs", None)
    return out


@router.post("/workflows/{workflow_id}/start")
async def start(workflow_id: str, body: StartBody, user: Rec = Depends(broker_only)) -> Rec:
    if body.entityType == "case":
        await case_service.scoped_case(user, body.entityId)
    payload = {**body.payload, "caseId": body.entityId} if body.entityType == "case" else body.payload
    run = await runner.start(workflow_id, entity_type=body.entityType, entity_id=body.entityId, payload=payload, user_id=user["id"])
    return ok({"requestId": run["id"], "correlationId": run["correlationId"],
               "steps": [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in run["steps"]], "run": run})


@router.get("/workflows/runs")
async def list_runs(entityId: str | None = None, status: str | None = None, limit: int = 50,  # noqa: N803
                    user: Rec = Depends(broker_only)) -> Rec:
    rows = [r for r in await get_store().read("workflow_runs") if (not entityId or r["entityId"] == entityId)
            and (not status or r["status"] == status)]
    rows.sort(key=lambda r: r["startedAt"], reverse=True)
    return ok([{k: v for k, v in r.items() if k != "payload"} for r in rows[: max(1, min(200, limit))]])


@router.get("/workflows/runs/{request_id}")
async def get_run(request_id: str, user: Rec = Depends(current_user)) -> Rec:
    run = await runner.get_run(request_id)
    await _assert_run_visible(user, run)
    return ok(_public(run, user))


@router.post("/workflows/runs/{request_id}/retry")
async def retry(request_id: str, user: Rec = Depends(broker_only)) -> Rec:
    old = await runner.get_run(request_id)
    await _assert_run_visible(user, old)
    run = await runner.retry(request_id, user["id"])
    return ok({"requestId": run["id"], "correlationId": run["correlationId"],
               "steps": [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in run["steps"]], "run": run})


@router.get("/stream/workflow/{request_id}")
async def stream(request_id: str, request: Request, user: Rec = Depends(current_user)) -> EventSourceResponse:
    run = await runner.get_run(request_id)
    await _assert_run_visible(user, run)
    hide_logs = is_customer(user)

    async def events():  # noqa: ANN202
        async for ev in runner.subscribe(request_id):
            if await request.is_disconnected():
                break
            if hide_logs and ev["type"] == "log":
                continue
            yield {"data": json.dumps(ev, default=str)}

    return EventSourceResponse(events(), ping=15, headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})

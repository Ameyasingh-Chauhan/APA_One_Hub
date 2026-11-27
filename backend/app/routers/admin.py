"""Administration routes. Phase 1 ships config read and Reset demo; the editors arrive later."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.core import ok
from app.services import case_state
from app.services.auth_service import current_user, require_role
from app.services.demo_service import reset_demo
from app.store.json_store import get_store

router = APIRouter(prefix="/api/admin", tags=["admin"])
broker_only = require_role("broker_admin")


@router.get("/config")
async def get_config(_: dict[str, Any] = Depends(broker_only)) -> dict[str, Any]:
    return ok(await get_store().read("config"))


@router.post("/reset-demo")
async def reset(user: dict[str, Any] = Depends(broker_only)) -> dict[str, Any]:
    return ok(await reset_demo(by_user=user))


@router.get("/state-machine")
async def state_machine(_: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    """The whole case machine, so the flow diagram is generated from it rather than duplicated."""
    return ok(case_state.export())

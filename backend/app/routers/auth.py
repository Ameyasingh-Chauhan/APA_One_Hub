from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.config import settings
from app.core import ApiError, ok
from app.services import auth_service
from app.services.auth_service import current_user
from app.store.json_store import get_store

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginBody(BaseModel):
    username: str
    password: str


@router.post("/login")
async def login(body: LoginBody) -> dict[str, Any]:
    return ok(await auth_service.login(body.username, body.password))


@router.post("/logout")
async def logout(request: Request, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    await auth_service.logout(request.state.token, user)
    return ok({"signedOut": True})


@router.get("/me")
async def me(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    return ok(await auth_service.profile(user))


@router.get("/demo-users")
async def demo_users() -> dict[str, Any]:
    # DEMO ONLY: returns passwords so the login tiles can sign in with one click.
    # Gated on demo mode; with DEMO_MODE=false this endpoint refuses.
    if not settings.demo_mode:
        raise ApiError("DEMO_MODE_OFF", "Demo sign-in tiles are disabled", 404)
    return ok(auth_service.demo_tiles(await get_store().read("users")))

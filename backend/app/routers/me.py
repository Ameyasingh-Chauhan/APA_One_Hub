"""The customer's own pages (docs/06): Home, threads, documents, profile and preferences."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core import ok
from app.services import me_service
from app.services.auth_service import require_role

router = APIRouter(prefix="/api/me", tags=["me"])
Rec = dict[str, Any]
customer_only = require_role("customer")


class RevealBody(BaseModel):
    field: str


class PrefsBody(BaseModel):
    preferences: dict[str, dict[str, bool]] = Field(default_factory=dict)


class OtpBody(BaseModel):
    field: str
    value: str


class VerifyBody(BaseModel):
    field: str
    code: str


@router.get("/home")
async def home(user: Rec = Depends(customer_only)) -> Rec:
    return ok(await me_service.home(user))


@router.get("/threads")
async def threads(user: Rec = Depends(customer_only)) -> Rec:
    return ok(await me_service.threads(user))


@router.post("/threads/{thread_id}/read")
async def read_thread(thread_id: str, user: Rec = Depends(customer_only)) -> Rec:
    return ok({"marked": await me_service.mark_thread_read(user, thread_id)})


@router.get("/documents")
async def documents(user: Rec = Depends(customer_only)) -> Rec:
    return ok(await me_service.documents(user))


@router.get("/profile")
async def profile(user: Rec = Depends(customer_only)) -> Rec:
    return ok(await me_service.profile(user))


@router.post("/profile/reveal")
async def reveal(body: RevealBody, user: Rec = Depends(customer_only)) -> Rec:
    return ok({"field": body.field, "value": await me_service.reveal(user, body.field)})


@router.put("/preferences")
async def preferences(body: PrefsBody, user: Rec = Depends(customer_only)) -> Rec:
    return ok(await me_service.save_preferences(user, body.preferences))


@router.post("/contact/otp")
async def request_otp(body: OtpBody, user: Rec = Depends(customer_only)) -> Rec:
    return ok(await me_service.request_otp(user, body.field, body.value))


@router.post("/contact/verify")
async def verify(body: VerifyBody, user: Rec = Depends(customer_only)) -> Rec:
    return ok(await me_service.verify_otp(user, body.field, body.code))

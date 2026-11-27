"""Cross-cutting plumbing: the response envelope, typed API errors and the
per-request context (actor + correlation id) used by the audit trail."""

from __future__ import annotations

import uuid
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


def utc_now() -> datetime:
    return datetime.now(UTC)


def iso_now() -> str:
    return to_iso(utc_now())


def to_iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_correlation_id() -> str:
    h = uuid.uuid4().hex
    return f"{h[:4]}-{h[4:8]}-{h[8:12]}"


def ok(data: Any = None) -> dict[str, Any]:
    return {"ok": True, "data": data}


class ApiError(Exception):
    """Raised anywhere in a request; rendered as `{ ok: false, error: {...} }`."""

    def __init__(self, code: str, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class NotFound(ApiError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(code, message, 404)


class Forbidden(ApiError):
    def __init__(self, message: str = "You do not have access to this resource") -> None:
        super().__init__("FORBIDDEN", message, 403)


class Unauthorized(ApiError):
    def __init__(self, message: str = "Please sign in again") -> None:
        super().__init__("UNAUTHORIZED", message, 401)


@dataclass
class RequestContext:
    correlation_id: str
    actor_user_id: str | None = None
    actor_role: str | None = None
    ip: str | None = None


_ctx: ContextVar[RequestContext | None] = ContextVar("request_context", default=None)


def get_context() -> RequestContext:
    ctx = _ctx.get()
    if ctx is None:
        ctx = RequestContext(correlation_id=new_correlation_id(), actor_role="system")
        _ctx.set(ctx)
    return ctx


def set_context(ctx: RequestContext) -> None:
    _ctx.set(ctx)

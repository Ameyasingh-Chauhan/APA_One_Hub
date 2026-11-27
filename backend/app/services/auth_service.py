"""Deliberately simple token auth (docs/01 §4).

DEMO ONLY: passwords are plaintext in users.json and compared directly. There is no
hashing, rate limiting or lockout — this build has two fixed demo personas and is not
meant to protect anything real.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from typing import Any

from fastapi import Depends, Request

from app.config import settings
from app.core import Forbidden, RequestContext, Unauthorized, get_context, iso_now, set_context, to_iso, utc_now
from app.store.json_store import get_store

PUBLIC_USER_FIELDS = ("id", "username", "displayName", "initials", "email", "phone", "roles",
                      "defaultContext", "organisationId", "customerId", "jobTitle")


def public_user(u: dict[str, Any]) -> dict[str, Any]:
    return {k: u.get(k) for k in PUBLIC_USER_FIELDS if k in u}


PERSONAS = ("admin", "broker", "underwriter", "customer")
ACTING_AS_HEADER = "x-acting-as"
# Which of the stored roles each persona exercises. The system admin holds all of them and picks one
# per request (header X-Acting-As); everyone else is fixed to their own.
_PERSONA_ROLES = {
    "admin": ["system_admin", "broker_admin", "underwriter"],
    "broker": ["broker_admin"],
    "underwriter": ["underwriter"],
    "customer": ["customer"],
}


def primary_role(u: dict[str, Any]) -> str:
    roles = u.get("roles", [])
    if "system_admin" in roles:
        return "admin"
    if "customer" in roles:
        return "customer"
    if "underwriter" in roles and "broker_admin" not in roles:
        return "underwriter"
    return "broker"


def effective_user(user: dict[str, Any], persona: str | None) -> dict[str, Any]:
    """A system admin acts as one persona per request; scoping then works as for that persona.

    Audit entries still carry the admin's own user id, with the persona as the actor role.
    """
    if "system_admin" not in user.get("roles", []):
        return user
    persona = persona if persona in PERSONAS else "admin"
    out = {**user, "roles": list(dict.fromkeys(["system_admin", *_PERSONA_ROLES[persona]])), "actingAs": persona}
    if persona == "customer":
        out["roles"] = ["system_admin", "customer"]
    return out


async def login(username: str, password: str) -> dict[str, Any]:
    store = get_store()
    users = await store.read("users")
    name = (username or "").strip().casefold()
    user = next((u for u in users if u["username"].casefold() == name and u.get("active", True)), None)
    # DEMO ONLY: plaintext comparison (constant-time anyway, to keep the habit).
    if user is None or not secrets.compare_digest(str(user["password"]), str(password or "")):
        raise Unauthorized("That username and password don't match. Use one of the demo tiles.")
    now = utc_now()
    token = secrets.token_hex(24)
    session = {
        "id": token, "userId": user["id"],
        "createdAt": to_iso(now), "expiresAt": to_iso(now + timedelta(hours=settings.session_hours)),
    }
    ctx = get_context()
    set_context(RequestContext(correlation_id=ctx.correlation_id, actor_user_id=user["id"],
                               actor_role=primary_role(user), ip=ctx.ip))
    async with store.transaction(["sessions", "audit"]) as tx:
        rows = tx.read("sessions")
        # Drop expired sessions while we are here.
        rows[:] = [s for s in rows if s["expiresAt"] > to_iso(now)]
        tx.insert("sessions", session)
        tx.write_audit(action="auth.login", entity_type="user", entity_id=user["id"],
                       summary=f"{user['displayName']} signed in")
    return {"token": token, "expiresAt": session["expiresAt"], "user": await profile(user)}


async def logout(token: str, user: dict[str, Any]) -> None:
    store = get_store()
    async with store.transaction(["sessions", "audit"]) as tx:
        rows = tx.read("sessions")
        rows[:] = [s for s in rows if s["id"] != token]
        tx.mark_dirty("sessions")
        tx.write_audit(action="auth.logout", entity_type="user", entity_id=user["id"],
                       summary=f"{user['displayName']} signed out")


async def profile(user: dict[str, Any]) -> dict[str, Any]:
    store = get_store()
    out = public_user(user)
    out["primaryRole"] = primary_role(user)
    if user.get("organisationId"):
        orgs = await store.find("organisations", lambda o: o["id"] == user["organisationId"])
        out["organisation"] = orgs[0] if orgs else None
    if user.get("customerId"):
        custs = await store.find("customers", lambda c: c["id"] == user["customerId"])
        out["customer"] = custs[0] if custs else None
        if out["customer"]:
            org = await store.find("organisations", lambda o: o["id"] == out["customer"]["brokerOrganisationId"])
            out["broker"] = ({k: org[0][k] for k in ("id", "name", "iraLicence", "contact")} if org else None)
    return out


def _bearer(request: Request) -> str | None:
    h = request.headers.get("authorization", "")
    if h.lower().startswith("bearer "):
        return h[7:].strip() or None
    # SSE (EventSource) cannot send headers — allow ?token= on stream routes only.
    if request.url.path.startswith("/api/stream/"):
        return request.query_params.get("token")
    return None


async def current_user(request: Request) -> dict[str, Any]:
    token = _bearer(request)
    if not token:
        raise Unauthorized("Please sign in to continue")
    store = get_store()
    sessions = await store.find("sessions", lambda s: s["id"] == token)
    if not sessions or sessions[0]["expiresAt"] <= iso_now():
        raise Unauthorized("Your session has expired — please sign in again")
    users = await store.find("users", lambda u: u["id"] == sessions[0]["userId"])
    if not users or not users[0].get("active", True):
        raise Unauthorized("This account is no longer active")
    user = effective_user(users[0], request.headers.get(ACTING_AS_HEADER))
    ctx = get_context()
    set_context(RequestContext(correlation_id=ctx.correlation_id, actor_user_id=user["id"],
                               actor_role=user.get("actingAs") or primary_role(user), ip=ctx.ip))
    request.state.user = user
    request.state.token = token
    return user


def require_role(*roles: str):  # noqa: ANN201 — returns a FastAPI dependency
    """Dependency factory: the user must hold at least one of `roles`."""

    async def dep(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
        if not set(roles) & set(user.get("roles", [])):
            raise Forbidden("This action is only available to " + " / ".join(r.replace("_", " ") for r in roles))
        return user

    return dep


def demo_tiles(users: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Autofill tiles for the login page.

    DEMO ONLY: tiles include the password so one click can sign in. This endpoint is
    only mounted when settings.demo_mode is true; never expose passwords otherwise.
    """
    return [{
        "username": u["username"], "password": u["password"], "displayName": u["displayName"],
        "initials": u["initials"], "roleLabel": u["demoTile"]["label"],
        "description": u["demoTile"]["description"], "accent": u["demoTile"]["accent"],
        "primaryRole": primary_role(u),
    } for u in users if u.get("active", True) and u.get("demoTile")]


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))

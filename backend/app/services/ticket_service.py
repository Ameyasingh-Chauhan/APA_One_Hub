"""Service requests (docs/05 §10): tickets with SLA chips, a conversation (with internal notes), reassignment, resolution with a
required note, closure with a satisfaction score, and a reopen window."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.core import ApiError, Forbidden, NotFound, iso_now
from app.services.scope import is_admin, is_broker, is_underwriter
from app.store.counters import next_ref
from app.store.json_store import get_store

Rec = dict[str, Any]
CATEGORIES = {"query": "Query", "complaint": "Complaint", "correction": "Correction", "document_request": "Document request", "technical": "Technical"}
TEAMS = {"underwriting": "Underwriting", "claims": "Claims", "finance": "Finance", "operations": "Operations", "it": "IT support"}
SLA_HOURS = {"query": 24, "complaint": 48, "correction": 24, "document_request": 24, "technical": 8}
REOPEN_DAYS = 7
STATUSES = ("open", "in_progress", "awaiting_requester", "resolved", "closed", "reopened")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def sla_of(t: Rec) -> Rec:
    start = _dt(t["createdAt"])
    hours = int(t.get("slaHours") or 24)
    if start is None:
        return {"state": "none"}
    due = start + timedelta(hours=hours)
    if t["status"] in ("resolved", "closed"):
        end = _dt(t.get("resolvedAt") or t.get("closedAt") or t["updatedAt"]) or _now()
        return {"state": "met" if end <= due else "missed", "dueAt": due.isoformat().replace("+00:00", "Z"), "hours": hours}
    left = (due - _now()).total_seconds() / 3600
    return {"state": "breached" if left < 0 else "at_risk" if left < hours * 0.25 else "on_track", "remainingHours": round(left, 1),
            "dueAt": due.isoformat().replace("+00:00", "Z"), "hours": hours}


def _can_see(user: Rec, t: Rec) -> bool:
    if is_admin(user) and user.get("actingAs", "admin") == "admin":
        return True
    if is_broker(user):
        return t.get("organisationId") == user.get("organisationId")
    if is_underwriter(user):
        return t.get("assignedTeam") in ("underwriting", "claims", "finance")
    return False


def view(t: Rec, users: dict[str, Rec], *, full: bool, user: Rec) -> Rec:
    out = {k: t.get(k) for k in ("id", "category", "subject", "description", "relatedType", "relatedId", "status", "assignedTeam", "slaHours",
                                 "resolutionNote", "satisfaction", "createdAt", "updatedAt", "closedAt", "resolvedAt", "raisedBy")}
    out["categoryLabel"] = CATEGORIES.get(t["category"], t["category"])
    out["teamLabel"] = TEAMS.get(t.get("assignedTeam") or "", t.get("assignedTeam"))
    out["raisedByName"] = users.get(t.get("raisedBy") or "", {}).get("displayName")
    out["sla"] = sla_of(t)
    out["replyCount"] = len(t.get("replies", []))
    closed = _dt(t.get("closedAt"))
    out["canReopen"] = t["status"] in ("resolved", "closed") and (closed is None or _now() - closed <= timedelta(days=REOPEN_DAYS))
    if full:
        out["replies"] = [{**r, "byName": users.get(r.get("byUserId") or "", {}).get("displayName", "System")} for r in t.get("replies", [])]
    return out


async def list_tickets(user: Rec, status: str | None = None, category: str | None = None) -> list[Rec]:
    store = get_store()
    users = {u["id"]: u for u in await store.read("users")}
    rows = [view(t, users, full=False, user=user) for t in await store.read("tickets")
            if _can_see(user, t) and (not status or t["status"] == status) and (not category or t["category"] == category)]
    order = {"breached": 0, "at_risk": 1, "on_track": 2}
    rows.sort(key=lambda r: (r["status"] in ("resolved", "closed"), order.get(r["sla"].get("state"), 3), r["createdAt"]), reverse=False)
    return rows


async def get(user: Rec, tid: str) -> Rec:
    store = get_store()
    t = next((x for x in await store.read("tickets") if x["id"] == tid), None)
    if not t:
        raise NotFound("TICKET_NOT_FOUND", f"No service request {tid}")
    if not _can_see(user, t):
        raise Forbidden("You cannot see that service request.")
    return view(t, {u["id"]: u for u in await store.read("users")}, full=True, user=user)


async def create(user: Rec, body: Rec) -> Rec:
    cat = body.get("category")
    if cat not in CATEGORIES:
        raise ApiError("BAD_CATEGORY", "Choose a category.", 422)
    subject = str(body.get("subject") or "").strip()
    desc = str(body.get("description") or "").strip()
    if len(subject) < 4:
        raise ApiError("SUBJECT_REQUIRED", "Give the request a short subject.", 422)
    if len(desc) < 10:
        raise ApiError("DESCRIPTION_REQUIRED", "Describe the request in a sentence or two.", 422)
    team = body.get("assignedTeam") or {"complaint": "operations", "technical": "it", "document_request": "operations"}.get(cat, "underwriting")
    now = iso_now()
    async with get_store().transaction(["tickets", "counters", "audit"]) as tx:
        tid = next_ref(tx, "ticket")
        t = {"id": tid, "raisedBy": user["id"], "organisationId": user.get("organisationId"), "category": cat, "subject": subject[:160], "description": desc[:4000],
             "relatedType": body.get("relatedType") or None, "relatedId": (str(body.get("relatedId") or "").strip() or None), "attachmentDocumentIds": [],
             "status": "open", "assignedTeam": team if team in TEAMS else "operations", "slaHours": SLA_HOURS[cat], "slaBreached": False, "replies": [],
             "resolutionNote": None, "satisfaction": None, "createdAt": now, "updatedAt": now, "closedAt": None, "resolvedAt": None}
        tx.insert("tickets", t, action="ticket.created", summary=f"{tid}: {subject[:60]}")
    return await get(user, tid)


async def act(user: Rec, tid: str, action: str, body: Rec) -> Rec:
    store = get_store()
    async with store.transaction(["tickets", "audit"]) as tx:
        t = tx.try_get("tickets", tid)
        if not t or not _can_see(user, t):
            raise NotFound("TICKET_NOT_FOUND", f"No service request {tid}")
        now = iso_now()
        before = t["status"]
        patch: Rec = {"updatedAt": now}
        text = str(body.get("body") or body.get("note") or "").strip()
        if action == "reply":
            if not text:
                raise ApiError("EMPTY_REPLY", "Write something to send.", 422)
            internal = bool(body.get("internal"))
            patch["replies"] = [*t.get("replies", []), {"at": now, "byUserId": user["id"], "body": text[:4000], "internal": internal}]
            if not internal and t["status"] in ("open", "reopened"):
                patch["status"] = "in_progress"
            if body.get("awaitRequester"):
                patch["status"] = "awaiting_requester"
        elif action == "assign":
            team = body.get("team")
            if team not in TEAMS:
                raise ApiError("BAD_TEAM", "Choose a team.", 422)
            patch["assignedTeam"] = team
            patch["replies"] = [*t.get("replies", []), {"at": now, "byUserId": user["id"], "body": f"Reassigned to {TEAMS[team]}.", "internal": True, "system": True}]
        elif action == "resolve":
            if t["status"] in ("resolved", "closed"):
                raise ApiError("ALREADY_RESOLVED", "This request is already resolved.", 409)
            if len(text) < 5:
                raise ApiError("NOTE_REQUIRED", "A resolution note is required: say what was done.", 422)
            patch.update(status="resolved", resolutionNote=text[:2000], resolvedAt=now)
        elif action == "close":
            if t["status"] != "resolved":
                raise ApiError("NOT_RESOLVED", "Resolve the request before closing it.", 409)
            score = body.get("satisfaction")
            if score is not None and (not isinstance(score, int) or not 1 <= score <= 5):
                raise ApiError("BAD_SCORE", "Satisfaction is 1 to 5.", 422)
            patch.update(status="closed", closedAt=now, satisfaction=score)
        elif action == "reopen":
            closed = _dt(t.get("closedAt") or t.get("resolvedAt"))
            if t["status"] not in ("resolved", "closed"):
                raise ApiError("NOT_CLOSED", "Only a resolved or closed request can be reopened.", 409)
            if closed and _now() - closed > timedelta(days=REOPEN_DAYS):
                raise ApiError("REOPEN_WINDOW", f"Requests can be reopened within {REOPEN_DAYS} days. Raise a new one.", 409)
            if len(text) < 5:
                raise ApiError("NOTE_REQUIRED", "Say why the request is being reopened.", 422)
            patch.update(status="reopened", closedAt=None, resolvedAt=None, satisfaction=None,
                         replies=[*t.get("replies", []), {"at": now, "byUserId": user["id"], "body": f"Reopened: {text}", "internal": False}])
        else:
            raise ApiError("BAD_ACTION", "Unknown action.", 422)
        tx.update("tickets", tid, patch, action=f"ticket.{action}", summary=f"{tid}: {action}")
        tx.write_audit(action=f"ticket.{action}", entity_type="ticket", entity_id=tid, summary=text[:120] or action, before={"status": before},
                       after={"status": patch.get("status", before)})
    return await get(user, tid)

"""Reports, the document repository, the system integration map, service requests and the administration endpoints (Phase 10)."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core import ok
from app.services import admin_service, integration_service, report_service, ticket_service
from app.services.auth_service import current_user, require_role

router = APIRouter(prefix="/api", tags=["reports"])
Rec = dict[str, Any]
staff = require_role("broker_admin", "underwriter")
broker_only = require_role("broker_admin")
admin_only = require_role("system_admin")


# ---------------------------------------------------------------------------
# Dashboards and reports
# ---------------------------------------------------------------------------

@router.get("/reports/dashboard")
async def dashboard(frm: str | None = Query(None, alias="from"), to: str | None = None, product: str | None = None, user: Rec = Depends(staff)) -> Rec:
    return ok(await report_service.dashboard(user, frm, to, product))


@router.get("/reports/insurer")
async def insurer(frm: str | None = Query(None, alias="from"), to: str | None = None, product: str | None = None, user: Rec = Depends(staff)) -> Rec:
    return ok(await report_service.insurer(user, frm, to, product))


@router.get("/reports/catalogue")
async def catalogue(_: Rec = Depends(staff)) -> Rec:
    return ok([{"key": k, "title": v} for k, v in report_service.REPORTS.items()])


@router.get("/reports/run/{kind}")
async def run(kind: str, frm: str | None = Query(None, alias="from"), to: str | None = None, product: str | None = None, status: str | None = None,
              user: Rec = Depends(staff)) -> Rec:
    return ok(await report_service.report(user, kind, frm, to, product, status))


@router.get("/reports/export/{kind}")
async def export(kind: str, format: str = "csv", frm: str | None = Query(None, alias="from"), to: str | None = None, product: str | None = None,  # noqa: A002
                 status: str | None = None, user: Rec = Depends(staff)) -> Response:
    rep = await report_service.report(user, kind, frm, to, product, status)
    name = f"apa-onehub-{kind}-{date.today().isoformat()}"
    if format == "xlsx":
        return Response(report_service.to_xlsx(rep), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
    return Response(report_service.to_csv(rep), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@router.get("/reports/documents")
async def documents(q: str = "", kind: str | None = None, frm: str | None = Query(None, alias="from"), to: str | None = None, user: Rec = Depends(staff)) -> Rec:
    return ok(await report_service.documents(user, q, kind, frm, to))


@router.get("/reports/threads")
async def threads(user: Rec = Depends(staff)) -> Rec:
    return ok(await report_service.insurer_threads(user))


# ---------------------------------------------------------------------------
# System integration map
# ---------------------------------------------------------------------------

@router.get("/integration/systems")
async def systems(_: Rec = Depends(staff)) -> Rec:
    return ok(await integration_service.systems())


@router.get("/integration/live")
async def live(_: Rec = Depends(staff)) -> Rec:
    return ok(await integration_service.live())


@router.post("/integration/test/{system}")
async def test(system: str, user: Rec = Depends(staff)) -> Rec:
    return ok(await integration_service.test(system, user["id"]))


# ---------------------------------------------------------------------------
# Service requests
# ---------------------------------------------------------------------------

class TicketBody(BaseModel):
    category: str
    subject: str
    description: str
    relatedType: str | None = None
    relatedId: str | None = None
    assignedTeam: str | None = None


class TicketAction(BaseModel):
    body: str | None = None
    note: str | None = None
    internal: bool = False
    awaitRequester: bool = False
    team: str | None = None
    satisfaction: int | None = None


@router.get("/tickets")
async def list_tickets(status: str | None = None, category: str | None = None, user: Rec = Depends(staff)) -> Rec:
    return ok(await ticket_service.list_tickets(user, status, category))


@router.get("/tickets/meta")
async def ticket_meta(_: Rec = Depends(staff)) -> Rec:
    return ok({"categories": ticket_service.CATEGORIES, "teams": ticket_service.TEAMS, "slaHours": ticket_service.SLA_HOURS, "reopenDays": ticket_service.REOPEN_DAYS})


@router.post("/tickets")
async def create_ticket(body: TicketBody, user: Rec = Depends(staff)) -> Rec:
    return ok(await ticket_service.create(user, body.model_dump()))


@router.get("/tickets/{tid}")
async def get_ticket(tid: str, user: Rec = Depends(staff)) -> Rec:
    return ok(await ticket_service.get(user, tid))


@router.post("/tickets/{tid}/{action}")
async def ticket_action(tid: str, action: str, body: TicketAction, user: Rec = Depends(staff)) -> Rec:
    return ok(await ticket_service.act(user, tid, action, body.model_dump()))


# ---------------------------------------------------------------------------
# Administration
# ---------------------------------------------------------------------------

class RatingEdits(BaseModel):
    edits: dict[str, dict[str, float]] = Field(default_factory=dict)
    reason: str = ""


class ActiveBody(BaseModel):
    active: bool


@router.get("/admin/rating")
async def rating(user: Rec = Depends(broker_only)) -> Rec:
    return ok(await admin_service.rating(user))


@router.post("/admin/rating/preview")
async def rating_preview(body: RatingEdits, _: Rec = Depends(broker_only)) -> Rec:
    return ok(await admin_service.preview(body.edits))


@router.put("/admin/rating")
async def rating_save(body: RatingEdits, user: Rec = Depends(broker_only)) -> Rec:
    return ok(await admin_service.save_rating(user, body.edits, body.reason))


@router.put("/admin/config/{section}")
async def config_save(section: str, body: dict[str, Any], user: Rec = Depends(broker_only)) -> Rec:
    return ok(await admin_service.save_config(user, section, body))


@router.get("/admin/audit")
async def audit(q: str = "", entityType: str | None = None, action: str | None = None, limit: int = Query(200, le=1000), _: Rec = Depends(staff)) -> Rec:  # noqa: N803
    return ok(await admin_service.audit(q, entityType, action, limit))


@router.get("/admin/outbox")
async def outbox(channel: str | None = None, _: Rec = Depends(broker_only)) -> Rec:
    return ok(await admin_service.outbox(channel))


@router.get("/admin/users")
async def users(_: Rec = Depends(current_user)) -> Rec:
    return ok(await admin_service.users())


@router.patch("/admin/users/{uid}")
async def user_active(uid: str, body: ActiveBody, user: Rec = Depends(admin_only)) -> Rec:
    return ok(await admin_service.set_user_active(user, uid, body.active))


@router.get("/admin/organisation")
async def organisation(user: Rec = Depends(broker_only)) -> Rec:
    return ok(await admin_service.organisation(user))


@router.put("/admin/organisation")
async def organisation_save(body: dict[str, Any], user: Rec = Depends(broker_only)) -> Rec:
    return ok(await admin_service.save_organisation(user, body))


@router.get("/admin/core")
async def core(_: Rec = Depends(broker_only)) -> Rec:
    return ok(await admin_service.core_panel())

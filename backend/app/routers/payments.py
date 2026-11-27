"""Payments and debit notes (docs/04 §2, docs/08). Both legs start here (the customer pays APA; APA pays the broker's payout);
the money moves inside WF-08."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.core import ok
from app.services import payment_service
from app.services.auth_service import current_user, require_role
from app.store.json_store import get_store
from app.workflows.wf08_payment import STEPS

router = APIRouter(prefix="/api", tags=["payments"])
Rec = dict[str, Any]
broker_only = require_role("broker_admin")


class InitiateBody(BaseModel):
    debitNoteId: str | None = None
    debitNoteIds: list[str] = Field(default_factory=list)
    leg: str
    method: str
    methodDetail: dict[str, Any] = Field(default_factory=dict)
    amount: int


class PayoutBody(BaseModel):
    amount: int
    note: str | None = None


class ResolveBody(BaseModel):
    action: str
    note: str = ""


class AdjustmentBody(BaseModel):
    debitNoteId: str
    kind: str
    amount: int
    note: str = ""


class DemoBody(BaseModel):
    injectPaymentFailure: bool


def _steps() -> list[Rec]:
    return [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in STEPS]


@router.get("/debit-notes")
async def list_notes(status: str | None = Query(None), user: Rec = Depends(current_user)) -> Rec:
    return ok(await payment_service.list_notes(user, status))


@router.get("/debit-notes/{note_id}")
async def get_note(note_id: str, user: Rec = Depends(current_user)) -> Rec:
    return ok(await payment_service.get_note(user, note_id))


@router.post("/debit-notes/{note_id}/payout")
async def decide_payout(note_id: str, body: PayoutBody, user: Rec = Depends(require_role("underwriter"))) -> Rec:
    """APA sets the broker's payout on a policy whose premium it has received."""
    return ok(await payment_service.decide_payout(user, note_id, body.amount, body.note))


@router.get("/payments")
async def list_payments(leg: str | None = Query(None), status: str | None = Query(None), user: Rec = Depends(current_user)) -> Rec:
    return ok(await payment_service.list_payments(user, leg, status))


@router.get("/payments/reconciliation")
async def reconciliation(user: Rec = Depends(require_role("broker_admin", "underwriter"))) -> Rec:
    return ok(await payment_service.reconciliation(user))


@router.get("/payments/steps")
async def steps(_: Rec = Depends(current_user)) -> Rec:
    """WF-08's steps, so the modal can draw its checklist before the first event arrives."""
    return ok(_steps())


@router.post("/payments/initiate")
async def initiate(body: InitiateBody, user: Rec = Depends(current_user)) -> Rec:
    ids = body.debitNoteIds or ([body.debitNoteId] if body.debitNoteId else [])
    res = await payment_service.initiate(user, ids, body.leg, body.method, body.methodDetail, body.amount)
    p = res["payment"]
    return ok({"paymentId": p["id"], "requestId": p.get("requestId"), "existing": res["existing"], "status": p["status"], "steps": _steps()})


@router.post("/payments/adjustments")
async def adjustment(body: AdjustmentBody, user: Rec = Depends(require_role("underwriter"))) -> Rec:
    return ok(await payment_service.record_adjustment(user, body.debitNoteId, body.kind, body.amount, body.note))


@router.put("/payments/demo")
async def demo(body: DemoBody, _: Rec = Depends(broker_only)) -> Rec:
    """Demo control: make the first attempt on each debit note fail at confirmation."""
    async with get_store().transaction(["config"]) as tx:
        cfg = tx.read("config")
        cfg.setdefault("demo", {})["injectPaymentFailure"] = body.injectPaymentFailure
        tx.mark_dirty("config")
    return ok({"injectPaymentFailure": body.injectPaymentFailure})


@router.get("/payments/demo")
async def demo_state(_: Rec = Depends(current_user)) -> Rec:
    return ok({"injectPaymentFailure": bool((await get_store().read("config")).get("demo", {}).get("injectPaymentFailure"))})


@router.get("/payments/{payment_id}/receipt")
async def receipt(payment_id: str, download: bool = Query(False), user: Rec = Depends(current_user)) -> FileResponse:
    path, name = await payment_service.receipt_path(user, payment_id)
    return FileResponse(path, media_type="application/pdf", filename=name if download else None,
                        headers={"Content-Disposition": f'{"attachment" if download else "inline"}; filename="{name}"'})


@router.get("/payments/{payment_id}")
async def get_payment(payment_id: str, user: Rec = Depends(current_user)) -> Rec:
    return ok(await payment_service.get_payment(user, payment_id))


@router.post("/payments/{payment_id}/retry")
async def retry(payment_id: str, user: Rec = Depends(current_user)) -> Rec:
    res = await payment_service.retry(user, payment_id)
    p = res["payment"]
    return ok({"paymentId": p["id"], "requestId": p.get("requestId"), "existing": res["existing"], "status": p["status"], "steps": _steps()})


@router.post("/payments/{payment_id}/resolve-exception")
async def resolve(payment_id: str, body: ResolveBody, user: Rec = Depends(require_role("broker_admin", "underwriter"))) -> Rec:
    return ok(await payment_service.resolve_exception(user, payment_id, body.action, body.note))

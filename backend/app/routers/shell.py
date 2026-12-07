"""Data the app shell needs on every screen: menu counts, the notification bell and
global search. All results are scoped to the signed-in user."""

from __future__ import annotations

import re
from datetime import date
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query

from app.core import Forbidden, ok
from app.services.auth_service import current_user
from app.services.scope import can_see, inbox_ids, is_customer, is_underwriter
from app.store.json_store import get_store
from app.money import inr

router = APIRouter(prefix="/api", tags=["shell"])
Rec = dict[str, Any]

BROKER_ACTION = {"submitted_to_broker", "ocr_review", "proposal_review", "quote_review",
                 "issuance_review", "payment_pending", "core_error", "extracting"}
UW_POOL = {"underwriting_pool", "underwriting_review", "awaiting_checker"}
CLOSED_CASE = {"policy_active", "withdrawn", "uw_rejected", "expired"}
OPEN_CLAIM = {"intimated", "registered", "awaiting_documents", "under_assessment", "lodged", "awaiting_checker", "approved"}


# ---------------------------------------------------------------------------
# Menu counts
# ---------------------------------------------------------------------------

@router.get("/shell/counts")
async def counts(user: Rec = Depends(current_user)) -> dict[str, Any]:
    store = get_store()
    cases = [c for c in await store.read("cases") if can_see(user, c)]
    claims = [c for c in await store.read("claims") if can_see(user, c)]
    notes = [n for n in await store.read("notifications")
             if n["recipientUserId"] in inbox_ids(user) and n["channel"] == "in_app" and not n["read"]]
    if is_customer(user):
        msgs = await store.read("messages")
        case_ids = {c["id"] for c in cases} | {c["id"] for c in claims}
        unread_msgs = sum(1 for m in msgs if m["threadId"] in case_ids and m["fromUserId"] not in inbox_ids(user) and not m.get("readAt"))
        return ok({
            "applications": sum(1 for c in cases if c["status"] not in CLOSED_CASE),
            "claims": sum(1 for c in claims if c["status"] in OPEN_CLAIM),
            "messages": unread_msgs,
            "notifications": len(notes),
        })
    if is_underwriter(user):
        return ok({
            "workbench": sum(1 for c in cases if c["status"] in UW_POOL),
            "claims": sum(1 for c in claims if c["status"] in ("lodged", "awaiting_checker")),
            "notifications": len(notes),
        })
    return ok({
        "submissions": sum(1 for c in cases if c["status"] in BROKER_ACTION),
        "workbench": sum(1 for c in cases if c["status"] in UW_POOL),
        "claims": sum(1 for c in claims if c["status"] in OPEN_CLAIM),
        "notifications": len(notes),
    })


# ---------------------------------------------------------------------------
# Notifications (in-app channel only; email/SMS live in the Outbox)
# ---------------------------------------------------------------------------

@router.get("/notifications")
async def list_notifications(unreadOnly: bool = False, limit: int = Query(50, le=200),  # noqa: N803
                             user: Rec = Depends(current_user)) -> dict[str, Any]:
    rows = [n for n in await get_store().read("notifications")
            if n["recipientUserId"] in inbox_ids(user) and n["channel"] == "in_app" and (not unreadOnly or not n["read"])]
    rows.sort(key=lambda n: n["createdAt"], reverse=True)
    return ok({"items": rows[:limit], "unread": sum(1 for n in rows if not n["read"])})


@router.post("/notifications/{nid}/read")
async def read_notification(nid: str, user: Rec = Depends(current_user)) -> dict[str, Any]:
    async with get_store().transaction(["notifications"]) as tx:
        n = tx.get("notifications", nid)
        if n["recipientUserId"] not in inbox_ids(user):
            raise Forbidden()
        if not n["read"]:
            tx.update("notifications", nid, {"read": True})
    return ok({"id": nid, "read": True})


@router.post("/notifications/read-all")
async def read_all(user: Rec = Depends(current_user)) -> dict[str, Any]:
    changed = 0
    async with get_store().transaction(["notifications"]) as tx:
        for n in tx.read("notifications"):
            if n["recipientUserId"] in inbox_ids(user) and n["channel"] == "in_app" and not n["read"]:
                n["read"] = True
                changed += 1
        if changed:
            tx.mark_dirty("notifications")
    return ok({"marked": changed})


# ---------------------------------------------------------------------------
# Global search (docs/02 §6)
# ---------------------------------------------------------------------------

PREFIXES = {"case": "cases", "policy": "policies", "claim": "claims", "reg": "reg", "pin": "pin"}
TYPES = ("cases", "policies", "claims", "payments", "documents", "people")


def _d(iso: str | None) -> str:
    """'2027-09-21' → '21 Sep 2027' (CLAUDE.md §6 date convention)."""
    if not iso:
        return "—"
    try:
        return date.fromisoformat(iso[:10]).strftime("%d %b %Y").lstrip("0")
    except ValueError:
        return iso


def _norm(s: Any) -> str:
    return re.sub(r"[\s\-/]", "", str(s or "")).casefold()


def _hit(q: str, *fields: Any) -> bool:
    nq = _norm(q)
    return any(nq in _norm(f) for f in fields if f)


@router.get("/search")
async def search(q: str = "", types: str = "", user: Rec = Depends(current_user)) -> dict[str, Any]:
    store = get_store()
    raw = q.strip()
    forced: str | None = None
    m = re.match(r"^(case|policy|claim|reg|pin):\s*(.*)$", raw, re.I)
    if m:
        forced, raw = PREFIXES[m.group(1).lower()], m.group(2).strip()
    wanted = {t for t in types.split(",") if t in TYPES} or set(TYPES)
    if len(raw) < 2:
        return ok({"query": q, "groups": [], "counts": {t: 0 for t in TYPES}})

    cust_view = is_customer(user)
    base = "/customer" if cust_view else "/underwriter" if is_underwriter(user) else "/broker"
    customers = {c["id"]: c for c in await store.read("customers")}
    name = lambda cid: customers.get(cid, {}).get("fullName", "—")  # noqa: E731

    groups: dict[str, list[Rec]] = {t: [] for t in TYPES}

    for c in await store.read("cases"):
        if not can_see(user, c):
            continue
        v = c.get("vehicle") or {}
        cu = customers.get(c["customerId"], {})
        fields = {"cases": (c["id"],), "reg": (v.get("registrationNo"),), "pin": (cu.get("kraPin"),)}.get(
            forced or "", (c["id"], v.get("registrationNo"), name(c["customerId"]), v.get("make"), v.get("model")))
        if forced in ("policies", "claims"):
            continue
        if _hit(raw, *fields):
            groups["cases"].append({
                "type": "cases", "id": c["id"], "ref": c["id"],
                "label": f"{name(c['customerId'])} · {v.get('registrationNo', '')}",
                "status": c["status"], "context": f"{v.get('make', '')} {v.get('model', '')} · {c['businessType'].replace('_', ' ')}",
                "href": f"{base}/{'applications' if cust_view else 'submissions'}/{quote(c['id'], safe='')}",
            })

    for p in await store.read("policies"):
        if not can_see(user, p) or forced in ("cases", "claims"):
            continue
        v = p.get("vehicle") or {}
        cu = customers.get(p["customerId"], {})
        fields = {"policies": (p["id"],), "reg": (v.get("registrationNo"),), "pin": (cu.get("kraPin"),)}.get(
            forced or "", (p["id"], v.get("registrationNo"), name(p["customerId"])))
        if _hit(raw, *fields):
            groups["policies"].append({
                "type": "policies", "id": p["id"], "ref": p["id"],
                "label": f"{name(p['customerId'])} · {v.get('registrationNo', '')}", "status": p["status"],
                "context": f"{p['coverType'].replace('_', ' ').title()} · to {_d(p['periodTo'])}",
                "href": f"{base}/policies?id={quote(p['id'], safe='')}",
            })

    policies = {p["id"]: p for p in await store.read("policies")}
    for cl in await store.read("claims"):
        if not can_see(user, cl) or forced in ("cases", "policies", "pin"):
            continue
        pol = policies.get(cl["policyId"], {})
        reg = (pol.get("vehicle") or {}).get("registrationNo")
        fields = {"claims": (cl["id"],), "reg": (reg,)}.get(forced or "", (cl["id"], cl["policyId"], reg, name(cl["customerId"])))
        if _hit(raw, *fields):
            groups["claims"].append({
                "type": "claims", "id": cl["id"], "ref": cl["id"], "label": f"{name(cl['customerId'])} · {reg or ''}",
                "status": cl["status"], "context": f"{cl['claimType'].replace('_', ' ')} · {cl['incidentLocation']}",
                "href": f"{base}/claims/{quote(cl['id'], safe='')}",
            })

    if not forced:
        for dn in await store.read("debit_notes"):
            pol = policies.get(dn["policyId"], {})
            if not can_see(user, pol):
                continue
            if _hit(raw, dn["id"], dn["policyId"], dn["narration"]):
                groups["payments"].append({
                    "type": "payments", "id": dn["id"], "ref": dn["id"],
                    "label": f"{'Premium invoice' if cust_view else 'Debit note'} · {(pol.get('vehicle') or {}).get('registrationNo', '')}",
                    "status": dn["status"], "context": f"{inr(dn['grossAmount'])} · due {_d(dn['dueDate'])}",
                    "href": f"{base}/payments?dn={quote(dn['id'], safe='')}",
                })
        for pay in await store.read("payments"):
            pol = policies.get(pay["policyId"], {})
            if not can_see(user, pol) or (cust_view and pay["leg"] != "customer_to_insurer"):
                continue
            if _hit(raw, pay["id"], pay.get("receiptNo"), pay.get("gatewayRef")):
                groups["payments"].append({
                    "type": "payments", "id": pay["id"], "ref": pay.get("receiptNo") or pay["id"],
                    "label": f"{pay['payerLabel']} → {pay['payeeLabel']}", "status": pay["status"],
                    "context": f"{inr(pay['amount'])} · {pay['method'].replace('_', ' ')}",
                    "href": f"{base}/payments?payment={quote(pay['id'], safe='')}",
                })
        cases = {c["id"]: c for c in await store.read("cases")}
        claims = {c["id"]: c for c in await store.read("claims")}
        for d in await store.read("documents"):
            owner = cases.get(d.get("caseId") or "") or claims.get(d.get("claimId") or "") or {}
            if not owner or not can_see(user, owner):
                continue
            if _hit(raw, d["originalFilename"], d.get("classifiedAs")):
                groups["documents"].append({
                    "type": "documents", "id": d["id"], "ref": d["originalFilename"],
                    "label": (d.get("classifiedAs") or "document").replace("_", " ").capitalize(),
                    "status": None, "context": f"{d.get('caseId') or d.get('claimId')}",
                    "href": f"{base}/documents?doc={quote(d['id'], safe='')}",
                })
        if not cust_view:
            for c in customers.values():
                if c.get("brokerOrganisationId") != user.get("organisationId"):
                    continue
                if _hit(raw, c["fullName"], c.get("kraPin"), c.get("nationalId"), c.get("phone")):
                    groups["people"].append({
                        "type": "people", "id": c["id"], "ref": c["id"], "label": c["fullName"], "status": None,
                        "context": f"{c['type'].title()} · PIN {c.get('kraPin', '—')} · {c.get('town', '')}",
                        "href": f"/broker/submissions?customer={quote(c['id'], safe='')}",
                    })

    counts = {t: len(groups[t]) for t in TYPES}
    out = [{"type": t, "items": groups[t][:6], "total": counts[t]} for t in TYPES if t in wanted and groups[t]]
    return ok({"query": q, "groups": out, "counts": counts})

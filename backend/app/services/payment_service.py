"""Payments (docs/08): the two legs of every premium, receipts, reconciliation, and the broker's payout.

The Indian model (Insurance Act 1938, s.64VB; IRDAI Expenses of Management regulations):

    Leg 1  customer_to_insurer  the customer pays the gross premium (with GST) straight to APA, through the
                                payment link APA issued and the broker forwarded        -> the policy goes active
    Leg 2  insurer_to_broker    APA decides the broker's payout on the premium it received and pays it to the
                                broker                                                    -> the debit note settles

Money is never computed here from scratch: every amount is the debit note's own gross, or the payout APA decided, and the
invariant `commission + netAmount == grossAmount` (commission = the broker's payout, netAmount = what APA keeps) is checked
on every note that moves. The money moves inside WF-08 (`workflows/wf08_payment.py`); this module validates a request,
creates the payment record, and applies the result.

Debit-note legs:   customerLeg   pending -> paid                       (premium received by APA)
                   brokerPayout  pending -> decided -> paid            (APA sets the amount, then pays it)
"""

from __future__ import annotations

import random
import re
import string
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from app.config import settings
from app.core import ApiError, Forbidden, NotFound, iso_now, to_iso, utc_now
from app.money import inr
from app.products import product_of, subject_label
from app.services import case_state, notification_service
from app.services.scope import is_admin, is_broker, is_customer, is_underwriter
from app.store.counters import next_ref
from app.store.json_store import get_store

Rec = dict[str, Any]

CUSTOMER_LEG = "customer_to_insurer"
PAYOUT_LEG = "insurer_to_broker"
INSURER_LEG = PAYOUT_LEG          # historical name
ADJUSTMENT = "adjustment"
CLAIM_LEG = "claim_settlement"
LEGS = (CUSTOMER_LEG, PAYOUT_LEG)
METHODS = {"upi": "UPI", "net_banking": "Net banking", "card": "Card", "bank_transfer": "Bank transfer (NEFT/RTGS)", "manual": "Cheque / demand draft"}
INSURER = {"id": "APAG", "label": "ACMA Insurance"}
INSURER_BANK = {"bank": "HDFC Bank", "account": "ACMA Insurance premium collection a/c ••••4471", "ifsc": "HDFC0000240"}
IDEMPOTENCY_WINDOW = timedelta(minutes=10)
IN_FLIGHT = ("initiated", "processing")

FAILURE_REASONS = {
    "upi": "The UPI request expired before it was approved. No money has left your account.",
    "net_banking": "The bank did not confirm the payment. No money has left your account.",
    "bank_transfer": "The bank did not confirm the transfer. No money has left the account.",
    "card": "The card issuer declined the payment. No money has been taken.",
    "manual": "The payment could not be recorded. Nothing has been posted.",
    "claim": "The bank did not accept the transfer to the policyholder. Nothing has been paid.",
}


def note_ids(p: Rec) -> list[str]:
    return list(p.get("debitNoteIds") or ([p["debitNoteId"]] if p.get("debitNoteId") else []))


def check_invariant(note: Rec) -> None:
    if note["commission"] + note["netAmount"] != note["grossAmount"]:
        raise ApiError("DEBIT_NOTE_INCONSISTENT", f"{note['id']} does not add up: commission plus net is not the gross. It cannot be paid.", 409)


# ---------------------------------------------------------------------------
# Status of a debit note
# ---------------------------------------------------------------------------

def payout_amount(note: Rec) -> int:
    """The broker's payout: what APA decided, or (until then) the suggested figure carried as the note's commission."""
    bp = note.get("brokerPayout") or {}
    return int(bp["amount"]) if bp.get("amount") is not None else int(note.get("commission") or 0)


def stored_status(note: Rec) -> str:
    """The status written on the note after a leg moves."""
    c = (note.get("customerLeg") or {}).get("status") == "paid"
    b = (note.get("brokerPayout") or {}).get("status")
    if c and b == "paid":
        return "settled"
    if c:
        return "part_settled"
    if note.get("status") in ("draft", "issued", "awaiting_payment"):
        return note["status"]
    return "outstanding"


def display_status(note: Rec, today: str | None = None) -> str:
    """What the screens show: the stored status, with overdue worked out from today's date."""
    today = today or date.today().isoformat()
    s = stored_status(note)
    if s in ("settled", "draft"):
        return s
    c = (note.get("customerLeg") or {}).get("status") == "paid"
    if not c and today > note["dueDate"]:
        return "overdue"
    return s


# ---------------------------------------------------------------------------
# Who sees what
# ---------------------------------------------------------------------------

def _persona_admin(user: Rec) -> bool:
    return is_admin(user) and user.get("actingAs", "admin") == "admin"


def can_see_note(user: Rec, note: Rec, policy: Rec | None) -> bool:
    if policy is None:
        return _persona_admin(user)
    if _persona_admin(user):
        return True
    if is_customer(user):
        return policy["customerId"] == user.get("customerId") and bool(note.get("paymentLink") or note.get("seeded"))
    if is_broker(user):
        return policy["organisationId"] == user.get("organisationId") and note.get("status") != "draft"
    if is_underwriter(user):
        return note.get("status") != "draft"
    return False


def can_see_payment(user: Rec, p: Rec, policies: dict[str, Rec]) -> bool:
    """The customer sees their premium and claim payments; the broker sees its customers' premiums (paid to APA) and its own
    payouts; the insurer sees everything it received or paid."""
    pol = policies.get(p.get("policyId") or "") or {}
    if _persona_admin(user):
        return True
    if is_customer(user):
        return p["leg"] in (CUSTOMER_LEG, CLAIM_LEG) and pol.get("customerId") == user.get("customerId")
    if is_broker(user):
        return (p.get("organisationId") or pol.get("organisationId")) == user.get("organisationId")
    if is_underwriter(user):
        return True
    return False


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def _age_days(iso: str | None) -> int | None:
    if not iso:
        return None
    try:
        return max(0, (date.today() - date.fromisoformat(iso[:10])).days)
    except ValueError:
        return None


def note_view(user: Rec, note: Rec, policy: Rec | None, customers: dict[str, Rec], orgs: dict[str, Rec], payments: list[Rec]) -> Rec:
    pol = policy or {}
    cust = customers.get(pol.get("customerId") or "") or {}
    org = orgs.get(pol.get("organisationId") or "") or {}
    in_flight = next((p for p in payments if note["id"] in note_ids(p) and p["status"] in IN_FLIGHT), None)
    out: Rec = {
        "id": note["id"], "policyId": note["policyId"], "caseId": note.get("caseId"), "status": display_status(note),
        "issuedAt": note.get("issuedAt"), "dueDate": note["dueDate"], "grossAmount": note["grossAmount"], "narration": note.get("narration"),
        "payee": note.get("payee") or INSURER["label"], "premiumExGst": note.get("premiumExGst"), "gst": note.get("gst"),
        "customerLeg": note.get("customerLeg"), "paymentLink": note.get("paymentLink"), "product": product_of(pol) if pol else None,
        "subject": subject_label(pol) if pol else None, "customerName": cust.get("fullName"), "customerPhone": cust.get("phone"),
        "brokerName": org.get("name"), "periodFrom": pol.get("periodFrom"), "periodTo": pol.get("periodTo"), "policyStatus": pol.get("status"),
        "inFlightPaymentId": in_flight["id"] if in_flight else None, "ageDays": _age_days(note.get("issuedAt")),
    }
    b = pol.get("breakdown") or {}
    if is_customer(user):
        out["breakdown"] = {k: v for k, v in b.items() if k not in ("commission", "commissionRate", "commissionBasis", "netToInsurer")} or None
        out.pop("caseId", None)
    else:
        bp = dict(note.get("brokerPayout") or {})
        bp["effective"] = payout_amount(note)
        out.update(commission=note["commission"], netAmount=note["netAmount"], brokerPayout=bp, insurerLink=note.get("insurerLink"),
                   breakdown=b or None, commissionRate=b.get("commissionRate"), commissionBasis=b.get("commissionBasis"))
    return out


def payment_view(user: Rec, p: Rec, policies: dict[str, Rec]) -> Rec:
    out = {k: p.get(k) for k in ("id", "leg", "policyId", "claimId", "payerLabel", "payeeLabel", "amount", "currency", "method", "methodDetail", "status",
                                 "gatewayRef", "receiptNo", "initiatedAt", "confirmedAt", "reconciliation", "failureReason", "timeline", "requestId",
                                 "insurerConfirmation", "kind", "note")}
    out["debitNoteIds"] = note_ids(p)
    out["methodLabel"] = METHODS.get(p.get("method") or "", p.get("method"))
    out["hasReceipt"] = bool(p.get("receiptNo"))
    out["payouts"] = p.get("payouts")
    pol = policies.get(p.get("policyId") or "") or {}
    out["subject"] = subject_label(pol) if pol else None
    out["policyStatus"] = pol.get("status")
    if is_customer(user):
        out.pop("insurerConfirmation", None)
        out.pop("payouts", None)
    return out


async def _maps() -> tuple[dict[str, Rec], dict[str, Rec], dict[str, Rec]]:
    store = get_store()
    return ({p["id"]: p for p in await store.read("policies")}, {c["id"]: c for c in await store.read("customers")},
            {o["id"]: o for o in await store.read("organisations")})


async def list_notes(user: Rec, status: str | None = None) -> list[Rec]:
    store = get_store()
    policies, customers, orgs = await _maps()
    payments = await store.read("payments")
    out = []
    for n in await store.read("debit_notes"):
        pol = policies.get(n["policyId"])
        if not can_see_note(user, n, pol):
            continue
        v = note_view(user, n, pol, customers, orgs, payments)
        if status and v["status"] != status:
            continue
        out.append(v)
    out.sort(key=lambda v: v.get("issuedAt") or "", reverse=True)
    return out


async def get_note(user: Rec, note_id: str) -> Rec:
    store = get_store()
    note = next((n for n in await store.read("debit_notes") if n["id"] == note_id), None)
    if not note:
        raise NotFound("DEBIT_NOTE_NOT_FOUND", f"No debit note {note_id}")
    policies, customers, orgs = await _maps()
    pol = policies.get(note["policyId"])
    if not can_see_note(user, note, pol):
        raise Forbidden("You cannot see that debit note.")
    return note_view(user, note, pol, customers, orgs, await store.read("payments"))


async def list_payments(user: Rec, leg: str | None = None, status: str | None = None) -> list[Rec]:
    policies, _, _ = await _maps()
    rows = [payment_view(user, p, policies) for p in await get_store().read("payments")
            if can_see_payment(user, p, policies) and (not leg or p["leg"] == leg) and (not status or p["status"] == status)]
    rows.sort(key=lambda r: r.get("confirmedAt") or r.get("initiatedAt") or "", reverse=True)
    return rows


async def get_payment(user: Rec, payment_id: str) -> Rec:
    store = get_store()
    p = next((x for x in await store.read("payments") if x["id"] == payment_id), None)
    if not p:
        raise NotFound("PAYMENT_NOT_FOUND", f"No payment {payment_id}")
    policies, _, _ = await _maps()
    if not can_see_payment(user, p, policies):
        raise Forbidden("You cannot see that payment.")
    return payment_view(user, p, policies)


# ---------------------------------------------------------------------------
# Initiating a payment
# ---------------------------------------------------------------------------

def _mask_vpa(raw: str) -> str:
    v = raw.strip()
    if "•" in v:
        return v                                # already masked (a retry of a stored payment)
    if not re.fullmatch(r"[A-Za-z0-9.\-_]{2,256}@[A-Za-z][A-Za-z0-9]{1,63}", v):
        raise ApiError("BAD_UPI_ID", "Enter a UPI ID like name@okhdfcbank.", 422)
    name, _, handle = v.partition("@")
    return f"{name[:2]}•••@{handle}"


def clean_method_detail(method: str, detail: Rec, note_ids_: list[str], leg: str) -> Rec:
    """Keep only what may be stored: a masked UPI ID, a reference, never a card number or a banking password."""
    if method == "upi":
        return {"vpa": _mask_vpa(str(detail.get("vpa") or ""))}
    if method == "net_banking":
        return {"bank": str(detail.get("bank") or "State Bank of India")[:40], "note": "Paid on the bank's own page."}
    if method == "bank_transfer":
        prefix = "NEFT-APA-PAYOUT" if leg == PAYOUT_LEG else "NEFT-APA"
        ref = str(detail.get("reference") or f"{prefix}-{note_ids_[0].split('-')[-1]}")[:40]
        return {"bank": str(detail.get("bank") or INSURER_BANK["bank"])[:40], "reference": ref}
    if method == "card":
        return {"hostedPage": True, "note": "Card details are entered on the gateway's page and never stored here."}
    if method == "manual":
        ref = str(detail.get("reference") or "").strip()
        if not ref:
            raise ApiError("REFERENCE_REQUIRED", "Enter the cheque or demand draft number.", 422)
        return {"reference": ref[:40], "kind": str(detail.get("kind") or "cheque")[:20]}
    raise ApiError("BAD_METHOD", "Choose UPI, net banking, card or bank transfer.", 422)


async def initiate(user: Rec, debit_note_ids: list[str], leg: str, method: str, method_detail: Rec, amount: int) -> Rec:
    """Validate the request against the debit notes and create the payment record. The caller then starts WF-08.

    Returns `{payment, existing}`; `existing` is True when an identical request inside the idempotency window already exists
    (nothing is charged twice)."""
    from app.workflows import runner

    if leg not in LEGS:
        raise ApiError("BAD_LEG", "Unknown payment leg.", 422)
    if method not in METHODS:
        raise ApiError("BAD_METHOD", "Choose UPI, net banking, card or bank transfer.", 422)
    ids = sorted(set(debit_note_ids))
    if not ids:
        raise ApiError("NO_DEBIT_NOTE", "Choose at least one debit note to pay.", 422)
    if leg == CUSTOMER_LEG and len(ids) != 1:
        raise ApiError("ONE_NOTE_ONLY", "A premium is paid one debit note at a time.", 422)

    store = get_store()
    now = iso_now()
    async with store.transaction(["payments", "debit_notes", "policies", "customers", "organisations", "counters", "audit"]) as tx:
        notes = []
        for nid in ids:
            n = tx.try_get("debit_notes", nid)
            if not n:
                raise NotFound("DEBIT_NOTE_NOT_FOUND", f"No debit note {nid}")
            notes.append(n)
        pols = [tx.get("policies", n["policyId"]) for n in notes]

        # Idempotency first: a repeat of the same request inside the window gets the same payment back, never a second charge.
        mine = [p for p in tx.read("payments") if p["leg"] == leg and set(note_ids(p)) & set(ids)]
        flying = next((p for p in mine if p["status"] in IN_FLIGHT), None)
        if flying:
            if set(note_ids(flying)) == set(ids) and flying.get("initiatedBy") == user["id"]:
                return {"payment": flying, "existing": True}
            raise ApiError("PAYMENT_IN_PROGRESS", f"A payment ({flying['id']}) is already in progress for one of these debit notes.", 409)
        attempt = 1 + len([p for p in mine if p["status"] == "failed"])
        key = f"{','.join(ids)}:{leg}:{attempt}"
        cutoff = to_iso(utc_now() - IDEMPOTENCY_WINDOW)
        dup = next((p for p in mine if p.get("idempotencyKey") == key and p["status"] == "confirmed" and p.get("initiatedBy") == user["id"]
                    and (p.get("initiatedAt") or "") >= cutoff and p.get("method") == method), None)
        if dup:
            return {"payment": dup, "existing": True}

        for n, pol in zip(notes, pols, strict=True):
            check_invariant(n)
            if leg == CUSTOMER_LEG:
                _check_customer_leg(user, n, pol, method)
            else:
                _check_payout_leg(user, n, pol, method)
        if leg == PAYOUT_LEG and len({p["organisationId"] for p in pols}) != 1:
            raise ApiError("MIXED_BROKERS", "One payout covers one broker's policies.", 422)
        expected = sum(n["grossAmount"] if leg == CUSTOMER_LEG else payout_amount(n) for n in notes)
        if leg == PAYOUT_LEG and expected <= 0:
            raise ApiError("NOTHING_TO_PAY", "The payout on these policies is nil, so there is nothing to pay.", 422)
        if int(amount) != expected:
            raise ApiError("AMOUNT_MISMATCH", f"The amount due is {inr(expected)}, not {inr(amount)}. Refresh and try again.", 422)


        pol = pols[0]
        org_label = (tx.try_get("organisations", pol["organisationId"]) or {}).get("name", pol["organisationId"])
        if leg == CUSTOMER_LEG:
            cust = tx.try_get("customers", pol["customerId"]) or {}
            payer, payer_l, payee, payee_l = pol["customerId"], cust.get("fullName", pol["customerId"]), INSURER["id"], INSURER["label"]
        else:
            payer, payer_l, payee, payee_l = INSURER["id"], INSURER["label"], pol["organisationId"], org_label
        pid = next_ref(tx, "payment")
        rec: Rec = {
            "id": pid, "leg": leg, "debitNoteId": ids[0], "debitNoteIds": ids, "policyId": pol["id"], "policyIds": [p["id"] for p in pols],
            "claimId": None, "customerId": pol["customerId"] if leg == CUSTOMER_LEG else None, "organisationId": pol["organisationId"],
            "payerId": payer, "payerLabel": payer_l, "payeeId": payee, "payeeLabel": payee_l, "amount": expected, "currency": "INR",
            "method": method, "methodDetail": clean_method_detail(method, method_detail, ids, leg), "status": "processing",
            "gatewayRef": None, "receiptNo": None, "initiatedAt": now, "confirmedAt": None, "initiatedBy": user["id"],
            "reconciliation": {"status": "not_applicable", "matchedAt": None, "exceptionReason": None},
            "failureReason": None, "timeline": [{"at": now, "event": "initiated"}], "idempotencyKey": key, "attempt": attempt,
            "requestId": None, "createdAt": now, "updatedAt": now,
            "payouts": [{"debitNoteId": n["id"], "policyId": n["policyId"], "amount": payout_amount(n)} for n in notes] if leg == PAYOUT_LEG else None,
        }
        tx.insert("payments", rec, action="payment.initiated", summary=f"{pid}: {inr(expected)} {METHODS[method]} ({leg.replace('_', ' ')})")
        tx.write_audit(action="payment.initiated", entity_type="payment", entity_id=pid, summary=f"{inr(expected)} for {', '.join(ids)}",
                       before={}, after={"leg": leg, "amount": expected, "method": method, "debitNoteIds": ids})

    run = await runner.start("WF-08", entity_type="payment", entity_id=pid, payload={"paymentId": pid}, user_id=user["id"], idempotency_key=f"pay:{key}")
    async with store.transaction(["payments"]) as tx:
        tx.update("payments", pid, {"requestId": run["id"]})
    rec["requestId"] = run["id"]
    return {"payment": rec, "existing": False}


def _check_customer_leg(user: Rec, note: Rec, pol: Rec, method: str) -> None:
    """The customer pays APA directly, through the link the broker forwarded. Nobody else pays the premium here."""
    if (note.get("customerLeg") or {}).get("status") == "paid":
        raise ApiError("ALREADY_PAID", "This premium has already been paid.", 409)
    if pol["status"] not in ("pending_payment", "active"):
        raise ApiError("NOT_PAYABLE", "This policy is not waiting for its premium.", 409)
    if not is_customer(user):
        raise Forbidden("The customer pays the premium to APA directly, through the payment link.")
    if pol["customerId"] != user.get("customerId"):
        raise Forbidden("You cannot pay that debit note.")
    if not note.get("paymentLink"):
        raise ApiError("NO_PAYMENT_LINK", "Your broker has not sent you APA's payment link yet.", 409)
    if method in ("manual", "bank_transfer"):
        raise ApiError("BAD_METHOD", "Choose UPI, net banking or card.", 422)


def _check_payout_leg(user: Rec, note: Rec, pol: Rec, method: str) -> None:
    """APA pays the broker its payout, once the premium has been received."""
    if not (is_underwriter(user) or _persona_admin(user)):
        raise Forbidden("Only APA pays the broker's payout.")
    if method != "bank_transfer":
        raise ApiError("BAD_METHOD", "APA pays the broker's payout by bank transfer (NEFT/RTGS).", 422)
    if (note.get("customerLeg") or {}).get("status") != "paid":
        raise ApiError("NOT_RECEIVED", f"{note['id']}: APA has not received the premium yet, so no payout is due.", 409)
    if (note.get("brokerPayout") or {}).get("status") == "paid":
        raise ApiError("ALREADY_PAID", f"The payout on {note['id']} has already been paid.", 409)


async def decide_payout(user: Rec, note_id: str, amount: int, note_text: str | None) -> Rec:
    """APA sets the broker's payout on a policy whose premium it has received (IRDAI EoM: the insurer decides).

    The payout becomes the note's commission and APA's share is what is left, so commission + net == gross still holds."""
    if not (is_underwriter(user) or _persona_admin(user)):
        raise Forbidden("Only APA decides the broker's payout.")
    store = get_store()
    async with store.transaction(["debit_notes", "policies", "users", "notifications", "audit"]) as tx:
        n = tx.try_get("debit_notes", note_id)
        if not n:
            raise NotFound("DEBIT_NOTE_NOT_FOUND", f"No debit note {note_id}")
        pol = tx.get("policies", n["policyId"])
        if (n.get("customerLeg") or {}).get("status") != "paid":
            raise ApiError("NOT_RECEIVED", "The payout is decided once APA has received the premium.", 409)
        bp = dict(n.get("brokerPayout") or {})
        if bp.get("status") == "paid":
            raise ApiError("ALREADY_PAID", "This payout has already been paid and can no longer be changed.", 409)
        cap = int(n.get("premiumExGst") or n["grossAmount"])
        amount = int(amount)
        if amount < 0 or amount > cap:
            raise ApiError("BAD_AMOUNT", f"The payout must be between {inr(0)} and the premium excluding GST, {inr(cap)}.", 422)
        now = iso_now()
        before = payout_amount(n)
        bp.update(status="decided", amount=amount, decidedBy=user["id"], decidedAt=now, note=(note_text or "").strip() or None,
                  suggested=bp.get("suggested", n["commission"]))
        tx.update("debit_notes", note_id, {"brokerPayout": bp, "commission": amount, "netAmount": n["grossAmount"] - amount, "updatedAt": now},
                  action="debit_note.payout_decided", summary=f"{note_id}: broker payout set at {inr(amount)}")
        check_invariant(tx.get("debit_notes", note_id))
        tx.write_audit(action="payout.decided", entity_type="debit_note", entity_id=note_id,
                       summary=f"Broker payout on {pol['id']} set at {inr(amount)} (suggested {inr(bp['suggested'])})" + (f": {bp['note']}" if bp.get("note") else ""),
                       before={"payout": before}, after={"payout": amount})
        broker_ids = [u["id"] for u in tx.read("users") if "broker_admin" in u.get("roles", []) and "system_admin" not in u.get("roles", [])
                      and u.get("organisationId") == pol["organisationId"] and u.get("active", True)]
        notification_service.notify(tx, "payout_decided", customer=None, broker_user_ids=broker_ids, href_customer=None, href_broker="/broker/payments?tab=payouts",
                                    related=("debit_note", note_id), amount=inr(amount), policy=pol["id"])
    return await get_note(user, note_id)


async def retry(user: Rec, payment_id: str) -> Rec:
    """A new attempt for a failed payment: same notes, same method."""
    store = get_store()
    p = next((x for x in await store.read("payments") if x["id"] == payment_id), None)
    if not p:
        raise NotFound("PAYMENT_NOT_FOUND", f"No payment {payment_id}")
    policies, _, _ = await _maps()
    if not can_see_payment(user, p, policies):
        raise Forbidden("You cannot retry that payment.")
    if p["status"] != "failed":
        raise ApiError("NOT_RETRYABLE", "Only a failed payment can be tried again.", 409)
    notes = {n["id"]: n for n in await store.read("debit_notes")}
    amount = sum(notes[i]["grossAmount"] if p["leg"] == CUSTOMER_LEG else payout_amount(notes[i]) for i in note_ids(p))
    detail = dict(p.get("methodDetail") or {})
    return await initiate(user, note_ids(p), p["leg"], p["method"], detail, amount)


# ---------------------------------------------------------------------------
# Applying the gateway result (called from WF-08)
# ---------------------------------------------------------------------------

def gateway_ref(method: str) -> str:
    alphabet = string.ascii_uppercase + string.digits
    body = "".join(random.choice(alphabet) for _ in range(10))
    return {"upi": "UPI" + body[3:], "net_banking": "NB" + body[2:], "bank_transfer": "UTR" + body[3:], "card": "CH" + body[2:],
            "manual": "CHQ" + body[3:]}[method]


async def mark_failed(payment_id: str, reason: str) -> None:
    store = get_store()
    async with store.transaction(["payments", "audit"]) as tx:
        p = tx.try_get("payments", payment_id)
        if not p or p["status"] not in IN_FLIGHT:
            return
        now = iso_now()
        tx.update("payments", payment_id, {"status": "failed", "failureReason": reason, "updatedAt": now,
                                           "timeline": [*p.get("timeline", []), {"at": now, "event": "failed"}]},
                  action="payment.failed", summary=f"{payment_id} failed: {reason}")
        tx.write_audit(action="payment.failed", entity_type="payment", entity_id=payment_id, summary=reason, before={"status": p["status"]}, after={"status": "failed"})


def receipt_rel(payment_id: str) -> str:
    return f"generated/receipts/{payment_id}.pdf"


async def apply_confirmation(payment_id: str, *, gateway: str, receipt_no: str, recon: Rec, actor_user_id: str | None) -> Rec:
    """One transaction: confirm the payment, move the debit notes, activate the policy (leg 1), notify both parties."""
    store = get_store()
    payout_days = (await store.read("config")).get("payments", {}).get("brokerPayoutDays", 30)
    names = ["payments", "debit_notes", "policies", "cases", "claims", "customers", "organisations", "users", "notifications", "audit"]
    async with store.transaction(names) as tx:
        p = tx.get("payments", payment_id)
        if p["status"] == "confirmed":
            return {"alreadyConfirmed": True}
        now = iso_now()
        timeline = [*p.get("timeline", []), {"at": now, "event": "gateway_accepted"}, {"at": now, "event": "confirmed"}]
        if recon["status"] == "matched":
            timeline.append({"at": now, "event": "reconciled"})
        tx.update("payments", payment_id, {"status": "confirmed", "gatewayRef": gateway, "receiptNo": receipt_no, "confirmedAt": now,
                                           "reconciliation": recon, "timeline": timeline, "receiptPath": receipt_rel(payment_id), "updatedAt": now},
                  action="payment.confirmed", summary=f"{payment_id} confirmed, receipt {receipt_no}")
        activated: list[str] = []
        users = tx.read("users")
        if p["leg"] == CLAIM_LEG:
            from app.services import claim_service
            await claim_service.apply_settlement(tx, p, receipt_no, actor_user_id)
            tx.write_audit(action="payment.confirmed", entity_type="payment", entity_id=payment_id, summary=f"Claim settlement {inr(p['amount'])} paid, advice {receipt_no}",
                           before={"status": p["status"]}, after={"status": "confirmed", "receiptNo": receipt_no, "claimId": p["claimId"]})
            return {"activated": [], "claimId": p["claimId"]}
        for nid in note_ids(p):
            n = tx.get("debit_notes", nid)
            check_invariant(n)
            pol = tx.get("policies", n["policyId"])
            if p["leg"] == CUSTOMER_LEG:
                due = (date.today() + timedelta(days=int(payout_days))).isoformat()
                legs = {"customerLeg": {"status": "paid", "paymentId": payment_id, "paidAt": now, "receiptNo": receipt_no, "payee": INSURER["label"]},
                        "brokerPayout": {**(n.get("brokerPayout") or {}), "dueDate": due}}
            else:
                amount = next((x["amount"] for x in (p.get("payouts") or []) if x["debitNoteId"] == nid), payout_amount(n))
                legs = {"brokerPayout": {**(n.get("brokerPayout") or {}), "status": "paid", "amount": amount, "paymentId": payment_id,
                                         "paidAt": now, "receiptNo": receipt_no, "paidBy": actor_user_id}}
            after = {**n, **legs}
            extra = {"settledAt": now} if stored_status(after) == "settled" else {}
            tx.update("debit_notes", nid, {**legs, **extra, "status": stored_status(after), "updatedAt": now}, action="debit_note.leg",
                      summary=f"{nid}: {'premium received by APA' if p['leg'] == CUSTOMER_LEG else 'APA paid the broker its payout'}")
            if p["leg"] == CUSTOMER_LEG and pol["status"] == "pending_payment":
                tx.update("policies", pol["id"], {"status": "active", "activatedAt": now, "updatedAt": now}, action="policy.activated",
                          summary=f"{pol['id']} active: premium received")
                activated.append(pol["id"])
                case = tx.try_get("cases", pol.get("caseId") or "")
                if case and case["status"] == "payment_pending":
                    case_state.transition(tx, case["id"], "policy_active", actor_user_id=actor_user_id, actor_role="system", event="premium_paid",
                                          label=f"Premium of {inr(n['grossAmount'])} received by APA ({receipt_no}); policy {pol['id']} is active",
                                          meta={"paymentId": payment_id, "receiptNo": receipt_no}, patch={"stage": 8})
        tx.write_audit(action="payment.confirmed", entity_type="payment", entity_id=payment_id,
                       summary=f"{inr(p['amount'])} {'received by APA' if p['leg'] == CUSTOMER_LEG else 'paid to the broker'}, receipt {receipt_no}",
                       before={"status": p["status"]}, after={"status": "confirmed", "receiptNo": receipt_no, "activated": activated, "reconciliation": recon["status"]})

        pol = tx.get("policies", p["policyId"])
        broker_ids = [u["id"] for u in users if "broker_admin" in u.get("roles", []) and "system_admin" not in u.get("roles", [])
                      and u.get("organisationId") == pol["organisationId"] and u.get("active", True)]
        uw_ids = [u["id"] for u in users if "underwriter" in u.get("roles", []) and "system_admin" not in u.get("roles", []) and u.get("active", True)]
        amount = inr(p["amount"])
        if p["leg"] == CUSTOMER_LEG:
            customer = tx.try_get("customers", pol["customerId"])
            name = (customer or {}).get("fullName", p["payerLabel"])
            notification_service.notify(tx, "payment_confirmed", customer=customer, broker_user_ids=broker_ids, href_customer="/customer/payments",
                                        href_broker="/broker/payments", related=("payment", payment_id), amount=amount, receipt=receipt_no,
                                        policy=pol["id"], customer_name=name)
            notification_service.notify(tx, "premium_received", customer=None, broker_user_ids=uw_ids, href_customer=None,
                                        href_broker="/underwriter/settlements", related=("payment", payment_id), amount=amount, policy=pol["id"],
                                        customer_name=name, broker=(tx.try_get("organisations", pol["organisationId"]) or {}).get("name", "the broker"))
        else:
            n_notes = len(note_ids(p))
            notification_service.notify(tx, "payout_paid", customer=None, broker_user_ids=broker_ids, href_customer=None,
                                        href_broker="/broker/payments?tab=payouts", related=("payment", payment_id), amount=amount, receipt=receipt_no, count=n_notes)
    return {"activated": activated}


# ---------------------------------------------------------------------------
# Reconciliation and adjustments
# ---------------------------------------------------------------------------

async def reconciliation(user: Rec) -> Rec:
    policies, _, _ = await _maps()
    rows = [p for p in await get_store().read("payments") if can_see_payment(user, p, policies) and p["status"] == "confirmed"]
    counts = {"matched": 0, "pending": 0, "exception": 0}
    for p in rows:
        s = (p.get("reconciliation") or {}).get("status")
        if s in counts:
            counts[s] += 1
    failed = [p for p in await get_store().read("payments") if can_see_payment(user, p, policies) and p["status"] == "failed"]
    today = date.today()
    trend = []
    for i in range(13, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        day = [p for p in rows if (p.get("confirmedAt") or "")[:10] == d]
        trend.append({"date": d, "matched": sum(1 for p in day if p["reconciliation"]["status"] == "matched"),
                      "pending": sum(1 for p in day if p["reconciliation"]["status"] in ("pending", "exception"))})
    unmatched = [payment_view(user, p, policies) for p in rows if (p.get("reconciliation") or {}).get("status") in ("pending", "exception")]
    unmatched.sort(key=lambda r: r.get("confirmedAt") or "", reverse=True)
    return {"counts": {**counts, "failed": len(failed)}, "unmatched": unmatched, "trend": trend,
            "failed": [payment_view(user, p, policies) for p in sorted(failed, key=lambda x: x["initiatedAt"], reverse=True)[:10]]}


async def resolve_exception(user: Rec, payment_id: str, action: str, note: str) -> Rec:
    if not (is_underwriter(user) or is_broker(user)):
        raise Forbidden("Only APA (or the broker, for its payouts) resolves reconciliation exceptions.")
    if action not in ("match", "duplicate", "query"):
        raise ApiError("BAD_ACTION", "Choose match, duplicate or query.", 422)
    note = (note or "").strip()
    if not note:
        raise ApiError("NOTE_REQUIRED", "Add a note: it is recorded with the resolution.", 422)
    store = get_store()
    policies, _, _ = await _maps()
    async with store.transaction(["payments", "audit"]) as tx:
        p = tx.try_get("payments", payment_id)
        if not p or not can_see_payment(user, p, policies):
            raise NotFound("PAYMENT_NOT_FOUND", f"No payment {payment_id}")
        recon = dict(p.get("reconciliation") or {})
        if recon.get("status") not in ("pending", "exception"):
            raise ApiError("NOTHING_TO_RESOLVE", "This payment is already reconciled.", 409)
        now = iso_now()
        before = recon.get("status")
        if action == "match":
            recon.update(status="matched", matchedAt=now, resolvedBy=user["id"], resolution=note)
        elif action == "duplicate":
            recon.update(status="duplicate", resolvedBy=user["id"], resolution=note, resolvedAt=now)
        else:
            recon.update(status="exception", exceptionReason=f"Query raised: {note}", queryRaisedAt=now)
        tx.update("payments", payment_id, {"reconciliation": recon, "updatedAt": now,
                                           "timeline": [*p.get("timeline", []), {"at": now, "event": f"reconciliation_{action}"}]},
                  action="payment.reconciliation", summary=f"{payment_id}: {action}")
        tx.write_audit(action=f"reconciliation.{action}", entity_type="payment", entity_id=payment_id, summary=note, before={"status": before},
                       after={"status": recon["status"]})
    return await get_payment(user, payment_id)


async def record_adjustment(user: Rec, debit_note_id: str, kind: str, amount: int, note: str) -> Rec:
    """A refund, reversal or part payment recorded against a debit note (Should-priority: endpoint and audit, minimal UI)."""
    if not (is_underwriter(user) or _persona_admin(user)):
        raise Forbidden("Only APA records refunds and adjustments: it holds the premium.")
    if kind not in ("refund", "reversal", "partial"):
        raise ApiError("BAD_KIND", "Choose refund, reversal or part payment.", 422)
    if int(amount) <= 0:
        raise ApiError("BAD_AMOUNT", "Enter an amount above zero.", 422)
    if not (note or "").strip():
        raise ApiError("NOTE_REQUIRED", "Say why the adjustment is made.", 422)
    store = get_store()
    async with store.transaction(["payments", "debit_notes", "policies", "counters", "audit"]) as tx:
        n = tx.try_get("debit_notes", debit_note_id)
        if not n:
            raise NotFound("DEBIT_NOTE_NOT_FOUND", f"No debit note {debit_note_id}")
        pol = tx.get("policies", n["policyId"])
        if int(amount) > n["grossAmount"]:
            raise ApiError("BAD_AMOUNT", f"An adjustment cannot exceed the debit note's {inr(n['grossAmount'])}.", 422)
        now = iso_now()
        pid = next_ref(tx, "payment")
        rec: Rec = {"id": pid, "leg": ADJUSTMENT, "kind": kind, "debitNoteId": n["id"], "debitNoteIds": [n["id"]], "policyId": pol["id"], "claimId": None,
                    "customerId": pol["customerId"], "organisationId": pol["organisationId"], "payerId": INSURER["id"], "payerLabel": "Adjustment",
                    "payeeId": None, "payeeLabel": kind.capitalize(), "amount": int(amount), "currency": "INR", "method": "manual", "methodDetail": {},
                    "status": "confirmed", "gatewayRef": None, "receiptNo": None, "initiatedAt": now, "confirmedAt": now, "initiatedBy": user["id"],
                    "reconciliation": {"status": "matched", "matchedAt": now, "exceptionReason": None}, "failureReason": None, "note": note.strip(),
                    "timeline": [{"at": now, "event": "recorded"}], "createdAt": now, "updatedAt": now}
        tx.insert("payments", rec, action="payment.adjustment", summary=f"{kind} of {inr(amount)} on {n['id']}")
        tx.write_audit(action="payment.adjustment", entity_type="debit_note", entity_id=n["id"], summary=f"{kind}: {inr(amount)}. {note.strip()}",
                       before={}, after={"paymentId": pid, "kind": kind, "amount": int(amount)})
    return await get_payment(user, pid)


async def receipt_path(user: Rec, payment_id: str) -> tuple[Path, str]:
    store = get_store()
    p = next((x for x in await store.read("payments") if x["id"] == payment_id), None)
    if not p:
        raise NotFound("PAYMENT_NOT_FOUND", f"No payment {payment_id}")
    policies, _, _ = await _maps()
    if not can_see_payment(user, p, policies):
        raise Forbidden("You cannot open that receipt.")
    if not p.get("receiptNo"):
        raise NotFound("NO_RECEIPT", "This payment has no receipt.")
    path = settings.data_path / receipt_rel(payment_id)
    if not path.exists():
        await render_receipt(p)
    return path, f"{p['receiptNo']}.pdf"


async def render_receipt(p: Rec) -> Path:
    """Write the receipt PDF (also used for seeded payments, on first download)."""
    from app.pdf import documents as pdf

    store = get_store()
    notes = {n["id"]: n for n in await store.read("debit_notes")}
    pols = {x["id"]: x for x in await store.read("policies")}
    customers = {c["id"]: c for c in await store.read("customers")}
    rows = []
    for nid in note_ids(p):
        n = notes.get(nid) or {}
        pol = pols.get(n.get("policyId") or "") or {}
        rows.append({"debitNote": nid, "policy": pol.get("id"), "insured": customers.get(pol.get("customerId") or "", {}).get("fullName"),
                     "subject": subject_label(pol) if pol else None, "gross": n.get("grossAmount"), "commission": n.get("commission"), "net": n.get("netAmount"),
                     "payout": next((x["amount"] for x in (p.get("payouts") or []) if x["debitNoteId"] == nid), None)})
    path = settings.data_path / receipt_rel(p["id"])
    claim = next((c for c in await store.read("claims") if c["id"] == p.get("claimId")), None) if p.get("claimId") else None
    pdf.render_receipt(path, p, rows, METHODS.get(p["method"], p["method"]), claim=claim)
    return path


def parse_dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))

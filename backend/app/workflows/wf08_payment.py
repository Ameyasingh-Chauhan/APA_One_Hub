"""WF-08: Payment & reconciliation (docs/08 §3). The same call shape as the real AutomationEdge workflow:
POST /payments/initiate -> requestId -> progress events -> result.

initiate -> send to the gateway -> await confirmation (the UPI app approval) -> issue the receipt -> post it to the core
-> reconcile against the debit note -> update the policy and premium status.

The gateway is simulated: its latency comes from `config.demo.simulateGatewayLatencyMs`, and `config.demo.injectPaymentFailure`
makes the FIRST attempt on a debit note fail at confirmation, so the demo can show graceful failure and then a successful retry.
"""

from __future__ import annotations

import asyncio
import random
from typing import Any

from app.core import iso_now
from app.services import integration_sim, payment_service
from app.money import inr
from app.services.payment_service import CUSTOMER_LEG, METHODS, note_ids
from app.store.counters import next_ref
from app.store.json_store import get_store
from app.workflows.runner import RunContext

Rec = dict[str, Any]

STEPS = [
    {"id": "initiate", "label": "Payment initiated", "description": "The request is checked against the debit note", "systems": []},
    {"id": "gateway", "label": "Sending request to the payment gateway", "description": "APA's gateway: UPI, net banking, card or NEFT", "systems": ["PAYMENT_GATEWAY"]},
    {"id": "confirm", "label": "Awaiting gateway confirmation", "description": "The payer approves; the gateway confirms", "systems": ["PAYMENT_GATEWAY"]},
    {"id": "receipt", "label": "Issuing receipt", "description": "A numbered receipt is written", "systems": []},
    {"id": "post_core", "label": "Posting receipt to the APAG core", "description": "The insurer's ledger records the money", "systems": ["APAG_CORE"]},
    {"id": "reconcile", "label": "Reconciling against the debit note", "description": "The money is matched to what was owed", "systems": ["APAG_CORE"]},
    {"id": "update", "label": "Updating policy and premium status", "description": "The policy goes active, or the broker's payout is recorded", "systems": []},
]


async def _demo() -> Rec:
    return dict((await get_store().read("config")).get("demo", {}))


async def _latency(cfg: Rec, key: str, default: list[int]) -> None:
    lo, hi = cfg.get(key, default)
    await asyncio.sleep(random.uniform(lo, hi) / 1000)


async def handle(ctx: RunContext, payload: Rec) -> None:
    pid = payload["paymentId"]
    store = get_store()
    p = await store.get("payments", pid)
    cfg = await _demo()
    method = p["method"]
    label = METHODS.get(method, method)

    # 1 · initiate -----------------------------------------------------------------------------------------------------
    await ctx.step("initiate")
    if p["status"] not in payment_service.IN_FLIGHT:
        await ctx.fail("initiate", "PAYMENT_CLOSED", f"{pid} is already {p['status']}.", False)
    claim_leg = p["leg"] == payment_service.CLAIM_LEG
    if claim_leg:
        claim = await store.get("claims", p["claimId"])
        if claim["status"] != "approved":
            await ctx.fail("initiate", "CLAIM_NOT_APPROVED", f"{claim['id']} is not approved for settlement.", False)
        if int((claim.get("settlement") or {}).get("netPayable") or -1) != p["amount"]:
            await ctx.fail("initiate", "AMOUNT_CHANGED", "The approved settlement has changed. Nothing has been paid.", False)
    notes = {n["id"]: n for n in await store.read("debit_notes")}
    for nid in note_ids(p):
        n = notes.get(nid)
        if n is None:
            await ctx.fail("initiate", "DEBIT_NOTE_MISSING", f"Debit note {nid} no longer exists.", False)
        if n["commission"] + n["netAmount"] != n["grossAmount"]:
            await ctx.fail("initiate", "DEBIT_NOTE_INCONSISTENT", f"{nid} does not add up. Nothing has been charged.", False)
    await ctx.done("initiate", detail=f"{pid} · {inr(p['amount'])} · {label} · to {p.get('payeeLabel') or 'ACMA Insurance'}")

    # 2 · gateway ------------------------------------------------------------------------------------------------------
    manual = method == "manual"
    await ctx.step("gateway", label="Recording the payment" if manual else None)
    if not manual:
        await ctx.system("PAYMENT_GATEWAY", "calling")
        await _latency(cfg, "simulateGatewayLatencyMs", [600, 1100])
    detail = p.get("methodDetail") or {}
    sent = {"upi": f"{'Payment to' if claim_leg else 'Collect request sent to'} {detail.get('vpa', 'your UPI ID')}",
            "net_banking": f"{detail.get('bank', 'Your bank')}'s secure page opened",
            "bank_transfer": f"NEFT reference {detail.get('reference', '')} registered with {detail.get('bank', 'the bank')}",
            "card": "Secure card page opened at the gateway",
            "manual": f"Cheque / DD recorded · number {detail.get('reference', '')}"}[method]
    await ctx.done("gateway", detail=sent)

    # 3 · confirm ------------------------------------------------------------------------------------------------------
    await ctx.step("confirm")
    if method == "upi" and not claim_leg:
        await ctx.progress("confirm", 0.2, "Open your UPI app and approve the request with your UPI PIN")
        await ctx.item("upi_approve", "waiting", vpa=detail.get("vpa"))
        await asyncio.sleep(max(0, int(cfg.get("upiApproveHoldMs", cfg.get("mpesaPinHoldMs", 2200)))) / 1000)
        await ctx.item("upi_approve", "entered")
        await ctx.progress("confirm", 0.7, "Approved in your UPI app. Confirming with the bank")
    elif not manual:
        await _latency(cfg, "simulateGatewayLatencyMs", [600, 1100])
    if cfg.get("injectPaymentFailure") and p.get("attempt", 1) == 1 and not manual:
        reason = payment_service.FAILURE_REASONS["claim" if claim_leg else method]
        await ctx.system("PAYMENT_GATEWAY", "error")
        await ctx.log("warn", f"Demo: payment failure injected for {pid}")
        await payment_service.mark_failed(pid, reason)
        await ctx.fail("confirm", "PAYMENT_DECLINED", reason, False)
    gw = payment_service.gateway_ref(method)
    if not manual:
        await ctx.system("PAYMENT_GATEWAY", "done")
    await ctx.done("confirm", detail=f"Confirmed · {gw}")

    # 4 · receipt ------------------------------------------------------------------------------------------------------
    await ctx.step("receipt")
    async with store.transaction(["counters"]) as tx:
        receipt_no = next_ref(tx, "receipt")
    await ctx.done("receipt", detail=receipt_no)

    # 5 · post to the core (never loses the payment: a failure leaves the receipt queued and the reconciliation pending) ------
    await ctx.step("post_core")
    core_ok = True
    try:
        await integration_sim.core_call(ctx, "receipt posting")
    except integration_sim.CoreUnavailable:
        core_ok = False
    await ctx.done("post_core", detail="Posted to APA's ledger" if core_ok else "The core did not answer; the receipt is queued for posting",
                   warning=None if core_ok else "The APAG core did not respond. The money is safe; the receipt will be posted and reconciled later.")

    # 6 · reconcile ----------------------------------------------------------------------------------------------------
    await ctx.step("reconcile")
    if not core_ok:
        recon = {"status": "exception", "matchedAt": None, "exceptionReason": "Receipt not yet posted to the APAG core"}
    elif method == "bank_transfer":
        recon = {"status": "pending", "matchedAt": None, "exceptionReason": "Bank credit awaiting the statement match"}
    else:
        recon = {"status": "matched", "matchedAt": iso_now(), "exceptionReason": None}
    await ctx.done("reconcile", detail={"matched": "Matched to the debit note", "pending": "Pending: matched when the bank statement arrives",
                                        "exception": "Held for manual reconciliation"}[recon["status"]])

    # 7 · update -------------------------------------------------------------------------------------------------------
    await ctx.step("update", label="Closing the claim" if claim_leg else "Updating your policy" if p["leg"] == CUSTOMER_LEG else "Recording the broker's payout")
    out = await payment_service.apply_confirmation(pid, gateway=gw, receipt_no=receipt_no, recon=recon, actor_user_id=ctx.user_id)
    final = await store.get("payments", pid)
    try:
        await payment_service.render_receipt(final)
    except Exception:  # noqa: BLE001 — the receipt can be rendered again on download
        await ctx.log("warn", "The receipt PDF could not be written now; it is rendered on first download")
    activated = out.get("activated") or []
    await ctx.done("update", detail=(f"Claim {p['claimId']} settled" if claim_leg else f"Policy {', '.join(activated)} is now active" if activated
                                     else "Payout paid to the broker" if p["leg"] != CUSTOMER_LEG else "Premium recorded"))
    ctx.result = {"paymentId": pid, "receiptNo": receipt_no, "gatewayRef": gw, "amount": p["amount"], "method": method, "methodLabel": label,
                  "paidAt": final.get("confirmedAt"), "leg": p["leg"], "policyId": p["policyId"], "activated": activated,
                  "debitNoteIds": note_ids(p), "reconciliation": recon["status"], "claimId": p.get("claimId")}


async def on_failure(run: Rec, payload: Rec) -> None:
    """Any failure leaves the payment failed (never stuck 'processing'), with the reason the payer sees."""
    err = run.get("error") or {}
    msg = err.get("message") or "The payment did not go through. No money has been taken."
    if err.get("code") == "INTERNAL_ERROR":
        msg = "Something went wrong while processing the payment. No money has been taken."
    await payment_service.mark_failed(payload["paymentId"], msg)


__all__ = ["STEPS", "handle", "on_failure"]

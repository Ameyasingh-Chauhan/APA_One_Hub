"""Notifications on three channels (docs/04 §7): in-app (the bell), email and SMS (both
simulated — stored with their rendered subject/body for the Outbox viewer).

Called inside the caller's transaction so a notification is only written if the change that
caused it commits. Templates live here keyed by event; the set grows with each phase.
"""

from __future__ import annotations

import uuid
from typing import Any

from app.core import iso_now
from app.store.json_store import Tx

Rec = dict[str, Any]

# event → (category, severity, customer template, broker template). `None` = nobody is told.
TEMPLATES: dict[str, dict[str, Any]] = {
    "application_submitted": {
        "category": "case", "severity": "success",
        "customer": {"title": "Application received",
                     "body": "{broker} has your application {ref} for {vehicle} and will review it shortly.",
                     "action": "View application"},
        "broker": {"title": "New submission", "body": "{ref} · {customer_name} · {vehicle}", "action": "Open case"},
    },
    "documents_requested": {
        "category": "case", "severity": "warning",
        "customer": {"title": "Your broker needs a document", "body": "{broker} needs: {items}.", "action": "Upload document"},
    },
    "quote_issued": {
        "category": "quote", "severity": "success",
        "broker": {"title": "Quote ready to send", "body": "{ref} · {customer_name}: APA accepted the risk and issued a quote. Review it and send it to the customer.",
                   "action": "Review quote"},
    },
    "quote_sent": {
        "category": "quote", "severity": "success",
        "customer": {"title": "Your quote is ready", "body": "{broker} has your quote for {ref} from ACMA Insurance: {options} to choose from, valid until {valid_until}.",
                     "action": "View quote"},
    },
    "uw_declined": {
        "category": "case", "severity": "danger",
        "broker": {"title": "Underwriter declined", "body": "{ref} · {customer_name}: {comment}", "action": "Open case"},
    },
    "uw_referred": {
        "category": "case", "severity": "warning",
        "broker": {"title": "Underwriter needs information", "body": "{ref} · {customer_name}: {comment}", "action": "Open case"},
    },
    "requote_requested": {
        "category": "quote", "severity": "info",
        "broker": {"title": "Re-quote requested", "body": "{ref} · {customer_name}: {comment}", "action": "Open case"},
    },
    "checker_needed": {
        "category": "case", "severity": "warning",
        "broker": {"title": "Checker review needed", "body": "{ref} · {customer_name}: {reasons}", "action": "Open case"},
    },
    "quote_accepted": {
        "category": "quote", "severity": "success",
        "customer": {"title": "You accepted your quote", "body": "You chose {option} for {ref}. We are now setting up your policy.", "action": "Track it"},
        "broker": {"title": "Customer accepted the quote", "body": "{customer_name} chose {option} on {ref}.", "action": "Open case"},
    },
    "quote_declined": {
        "category": "quote", "severity": "warning",
        "broker": {"title": "Customer declined the quote", "body": "{customer_name} declined the quote on {ref}: {comment}", "action": "Open case"},
    },
    "issuance_ready": {
        "category": "case", "severity": "info",
        "broker": {"title": "A policy is ready to issue", "body": "{policy} for {customer_name} ({ref}) has been drafted. Review the wording and the four documents, then issue it.", "action": "Review it"},
    },
    "policy_issued": {
        "category": "case", "severity": "success",
        "broker": {"title": "APA issued the policy and its payment link", "body": "{policy} for {customer_name} is issued. APA's payment link for {debit_note} is ready: forward it to the customer, who pays APA directly.", "action": "Open case"},
    },
    "policy_reissue": {
        "category": "case", "severity": "warning",
        "broker": {"title": "The policy documents are being regenerated", "body": "{ref}: the underwriter asked for the documents to be regenerated: {comment}", "action": "Open case"},
    },
    "payment_link_sent": {
        "category": "payment", "severity": "info",
        "customer": {"title": "Your premium is due", "body": "Your policy {policy} is ready. Pay {amount} to ACMA Insurance by {due} to activate it. {message}", "action": "Pay now"},
        "broker": {"title": "Payment link forwarded", "body": "{customer_name} has been sent APA's payment link for {amount} on {policy}.", "action": "Open case"},
    },
    "payment_confirmed": {
        "category": "payment", "severity": "success",
        "customer": {"title": "Payment received: your policy is active", "body": "ACMA Insurance received {amount} for {policy}. Receipt {receipt}. Your policy documents are ready.", "action": "View receipt"},
        "broker": {"title": "Customer paid APA", "body": "{customer_name} paid {amount} to APA for {policy} (receipt {receipt}). APA will decide and pay your payout.", "action": "Open payments"},
    },
    "premium_received": {
        "category": "payment", "severity": "info",
        "broker": {"title": "Premium received: decide the broker payout", "body": "{customer_name} paid {amount} for {policy} through {broker}. Set the broker's payout and pay it.", "action": "Open payouts"},
    },
    "payout_decided": {
        "category": "payment", "severity": "info",
        "broker": {"title": "APA set your payout", "body": "APA set your payout on {policy} at {amount}. It is paid by bank transfer.", "action": "Open payouts"},
    },
    "payout_paid": {
        "category": "payment", "severity": "success",
        "broker": {"title": "Payout received from APA", "body": "ACMA Insurance paid you {amount} for {count} polic(ies) (advice {receipt}).", "action": "Open payouts"},
    },
    "claim_intimated": {
        "category": "claim", "severity": "info",
        "customer": {"title": "We have your claim {claim}", "body": "Your {type} claim is registered as {claim}. {next}", "action": "Track your claim"},
        "broker": {"title": "New claim {claim}", "body": "{customer_name} filed a {type} claim ({claim}).", "action": "Open claim"},
    },
    "claim_documents_requested": {
        "category": "claim", "severity": "warning",
        "customer": {"title": "Your claim needs documents", "body": "To assess {claim} we need: {items}.{message}", "action": "Upload them"},
    },
    "claim_documents_supplied": {
        "category": "claim", "severity": "info",
        "broker": {"title": "Claim documents received", "body": "{customer_name} supplied the documents for {claim}. It is ready for assessment.", "action": "Open claim"},
    },
    "claim_lodged": {
        "category": "claim", "severity": "info",
        "broker": {"title": "Claim lodged for approval", "body": "{claim} · {customer_name}: the broker recommends {recommendation} ({amount}).", "action": "Review it"},
    },
    "claim_checker": {
        "category": "claim", "severity": "warning",
        "broker": {"title": "Second approval needed", "body": "{claim} · {customer_name}: {amount} is above the claims authority limit and needs a second approval.", "action": "Review it"},
    },
    "claim_checker_returned": {
        "category": "claim", "severity": "warning",
        "broker": {"title": "Second approval withheld", "body": "{claim} · {customer_name}: {comment}", "action": "Review it"},
    },
    "claim_approved": {
        "category": "claim", "severity": "success",
        "customer": {"title": "Your claim is approved", "body": "{claim}: assessed {assessed}, less your excess {excess}, you receive {net}. Expected by {due}.", "action": "See the breakdown"},
        "broker": {"title": "APA approved the claim", "body": "{claim} · {customer_name}: settlement of {net} approved. Issue the payment.", "action": "Open claim"},
    },
    "claim_repudiated": {
        "category": "claim", "severity": "danger",
        "customer": {"title": "Decision on your claim {claim}", "body": "APA has declined this claim. The reason: {reason}", "action": "Read the decision"},
        "broker": {"title": "APA repudiated the claim", "body": "{claim} · {customer_name}: {reason}", "action": "Open claim"},
    },
    "claim_settled": {
        "category": "claim", "severity": "success",
        "customer": {"title": "Your claim has been paid", "body": "{amount} for {claim} has been paid to you (advice {receipt}).", "action": "View the payment advice"},
        "broker": {"title": "Claim settled", "body": "{claim} · {customer_name}: {amount} paid (advice {receipt}).", "action": "Open claim"},
    },
    "core_pushed": {
        "category": "case", "severity": "success",
        "customer": {"title": "Your policy is being prepared", "body": "APA has accepted {ref}. Your policy documents are being prepared.", "action": "Track it"},
        "broker": {"title": "Accepted by the core", "body": "{ref} · {customer_name} is registered in the APAG core. Policy generation is next.", "action": "Open case"},
    },
    "core_failed": {
        "category": "system", "severity": "danger",
        "broker": {"title": "Core registration failed", "body": "{ref} · {customer_name}: the APAG core did not accept it. Retry from the case.", "action": "Open case"},
    },
    "message_received": {
        "category": "message", "severity": "info",
        "customer": {"title": "New message from {broker}", "body": "{ref}: {preview}", "action": "Read it"},
        "broker": {"title": "New message", "body": "{customer_name} · {ref}: {preview}", "action": "Open case"},
    },
    "proposal_submitted": {
        "category": "case", "severity": "info",
        "broker": {"title": "New submission from {broker}", "body": "{ref} · {customer_name} · {subject} is ready for underwriting.",
                   "action": "Open case"},
    },
    "documents_supplied": {
        "category": "case", "severity": "info",
        "broker": {"title": "Documents received", "body": "{customer_name} supplied new documents for {ref}.", "action": "Open case"},
    },
}


def _rec(*, user_id: str | None, customer_id: str | None, channel: str, category: str, severity: str, title: str,
         body: str, action_label: str | None, href: str | None, related: tuple[str, str] | None) -> Rec:
    now = iso_now()
    rec: Rec = {
        "id": f"NTF-{uuid.uuid4().hex[:10]}", "recipientUserId": user_id, "recipientCustomerId": customer_id,
        "channel": channel, "category": category, "severity": severity, "title": title, "body": body,
        "actionLabel": action_label, "actionHref": href, "relatedType": related[0] if related else None,
        "relatedId": related[1] if related else None, "read": channel != "in_app", "createdAt": now, "deliveredAt": now,
    }
    if channel == "email":
        rec["renderedSubject"] = f"ACMA One Hub — {title.lower()}"
        rec["renderedBody"] = f"Dear customer,\n\n{body}\n\nSavanna Brokers Ltd · via ACMA One Hub"
    if channel == "sms":
        rec["renderedBody"] = f"ACMA One Hub: {body}"[:160]
    return rec


def notify(tx: Tx, event: str, *, customer: Rec | None, broker_user_ids: list[str], href_customer: str | None,
           href_broker: str | None, related: tuple[str, str] | None, **fmt: Any) -> int:
    """Write the records for `event`. Returns how many were written."""
    tpl = TEMPLATES[event]
    n = 0
    if tpl.get("customer") and customer:
        c = tpl["customer"]
        title, body = c["title"], c["body"].format(**fmt)
        user_id = customer.get("userId")
        channels = ("in_app", "email", "sms") if user_id else ("email", "sms")
        # The customer's own choice per category (Profile -> notification preferences). In-app is kept for anything that asks them to act.
        prefs = (customer.get("preferences") or {}).get(tpl["category"]) or {}
        channels = tuple(ch for ch in channels if prefs.get(ch, True) or (ch == "in_app" and tpl["severity"] in ("warning", "danger")))
        for ch in channels:
            tx.insert("notifications", _rec(user_id=user_id, customer_id=customer["id"], channel=ch,
                                            category=tpl["category"], severity=tpl["severity"], title=title, body=body,
                                            action_label=c.get("action"), href=href_customer, related=related))
            n += 1
    if tpl.get("broker"):
        b = tpl["broker"]
        for uid in broker_user_ids:
            tx.insert("notifications", _rec(user_id=uid, customer_id=None, channel="in_app", category=tpl["category"],
                                            severity="info", title=b["title"], body=b["body"].format(**fmt),
                                            action_label=b.get("action"), href=href_broker, related=related))
            n += 1
    return n

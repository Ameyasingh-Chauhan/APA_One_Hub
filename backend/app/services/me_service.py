"""The customer's own portal (docs/06): Home, message threads, documents, profile, notification preferences and the contact-change OTP.

Everything here is written in the customer's words (docs/06 §11): application, premium invoice, file a claim. No internal status, score
or name of an underwriter ever leaves this module.
"""

from __future__ import annotations

import hashlib
import random
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.ai.context import mask_email, mask_id, mask_phone, mask_pin
from app.config import settings
from app.core import ApiError, Forbidden, iso_now
from app.products import product_of, subject_label
from app.services import case_state, policy_service
from app.services.scope import is_customer
from app.store.json_store import get_store
from app.money import inr

Rec = dict[str, Any]

CLOSED_CASE = {"policy_active", "withdrawn", "uw_rejected", "expired"}
OPEN_CLAIM = {"intimated", "registered", "awaiting_documents", "under_assessment", "lodged", "awaiting_checker", "approved"}
PREF_CATEGORIES = {"case": "Your applications", "quote": "Quotes", "payment": "Payments and receipts", "claim": "Claims", "message": "Messages from your broker"}
CHANNELS = ("in_app", "email", "sms")
OTP_MINUTES = 10

# One sentence per tracker step: who has it and what happens next (docs/06 §11).
STEP_TEXT = {
    "submitted": "Your broker has your application and will look at it shortly.",
    "broker_review": "Your broker is checking your documents and preparing your application for the insurer.",
    "with_insurer": "APA, the insurer, is reviewing your application. Your broker will send you their quote.",
    "your_quote": "Your quote is ready. Choose an option to go ahead.",
    "issuing": "APA is preparing your policy documents.",
    "payment": "Your policy is ready. Pay the premium to make it active.",
    "active": "Your policy is active.",
}


def customer_id_of(user: Rec) -> str:
    if not is_customer(user) or not user.get("customerId"):
        raise Forbidden("This is the customer's own page.")
    return str(user["customerId"])


def _days(d: str | None) -> int | None:
    try:
        return (date.fromisoformat(str(d)[:10]) - date.today()).days if d else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Home
# ---------------------------------------------------------------------------

async def home(user: Rec) -> Rec:
    cid = customer_id_of(user)
    store = get_store()
    cases = [c for c in await store.read("cases") if c["customerId"] == cid]
    claims = [c for c in await store.read("claims") if c["customerId"] == cid]
    policies = [p for p in await store.read("policies") if p["customerId"] == cid]
    notes = {n["id"]: n for n in await store.read("debit_notes")}
    quotes = {q["id"]: q for q in await store.read("quotes")}
    orgs = {o["id"]: o for o in await store.read("organisations")}
    actions: list[Rec] = []
    for c in cases:
        if c["status"] == "awaiting_customer_docs":
            n = len(c.get("requestedItems") or []) or 1
            actions.append({"kind": "documents", "ref": c["id"], "title": f"Your broker needs {n} more document{'s' if n != 1 else ''}",
                            "body": f"For your {subject_label(c) or 'application'}. " + (f"“{c['requestComment']}”" if c.get("requestComment") else ""),
                            "label": "Upload document", "href": f"/customer/buy?case={c['id']}", "at": c.get("updatedAt")})
        if c["status"] == "awaiting_customer_quote":
            q = next((quotes[i] for i in reversed(c.get("quoteIds", [])) if i in quotes and quotes[i]["status"] == "sent_to_customer"), None)
            if q:
                n = len(q.get("options", []))
                actions.append({"kind": "quote", "ref": c["id"], "title": f"Your quote is ready: {n} option{'s' if n != 1 else ''}",
                                "body": f"For your {subject_label(c) or 'application'}. The price will not change once you accept.",
                                "label": "Review quote", "href": f"/customer/applications/{c['id']}", "at": q.get("sentAt")})
    for p in policies:
        n = notes.get(p.get("debitNoteId") or "")
        if n and n.get("paymentLink") and (n.get("customerLeg") or {}).get("status") != "paid":
            due = n["paymentLink"].get("dueDate") or n["dueDate"]
            actions.append({"kind": "payment", "ref": n["id"], "title": f"Premium due: {inr(n['grossAmount'])} by {date.fromisoformat(due):%d %b}",
                            "body": f"{subject_label(p) or p['id']} · payable to {orgs.get(p['organisationId'], {}).get('name', 'your broker')}. Your policy becomes active as soon as you pay.",
                            "label": "Pay now", "href": f"/customer/pay/{n['id']}", "at": n["paymentLink"].get("sentAt"), "overdue": date.today().isoformat() > due})
    for c in claims:
        if c["status"] == "awaiting_documents":
            asked = [d["label"].lower() for d in c.get("requiredDocuments", []) if d["key"] in (c.get("requestedItems") or []) and d.get("status") != "present"]
            missing = asked or [d["label"].lower() for d in c.get("requiredDocuments", []) if d.get("required") and d.get("status") != "present"]
            actions.append({"kind": "claim_documents", "ref": c["id"], "title": f"Your claim needs {missing[0] if len(missing) == 1 else f'{len(missing)} documents'}",
                            "body": f"Claim {c['id']}. Upload {'it' if len(missing) == 1 else 'them'} and it goes straight to assessment.",
                            "label": "Upload", "href": f"/customer/claims/{c['id']}", "at": c.get("updatedAt")})

    active_cases = sorted([c for c in cases if c["status"] not in CLOSED_CASE], key=lambda c: c.get("updatedAt") or "", reverse=True)
    tracker = None
    if active_cases:
        c = active_cases[0]
        step = case_state.customer_step(c["status"])
        reached: dict[str, str] = {}
        for t in c.get("timeline", []):
            to = (t.get("meta") or {}).get("to")
            if to:
                k = case_state.customer_step(to)["key"]
                reached.setdefault(k, t["at"])
        reached.setdefault("submitted", c.get("submittedAt") or c.get("createdAt"))
        org = orgs.get(c["organisationId"], {})
        tracker = {"caseId": c["id"], "subject": subject_label(c), "product": product_of(c), "businessType": c["businessType"], "step": step,
                   "steps": [{"key": s["key"], "label": s["label"], "at": reached.get(s["key"])} for s in case_state.CUSTOMER_STEPS],
                   "now": STEP_TEXT.get(step["key"], "Your broker is handling it."), "broker": {"name": org.get("name"), "phone": (org.get("contact") or {}).get("phone")},
                   "others": len(active_cases) - 1}
    pol_cards = []
    for p in sorted(policies, key=lambda x: x["periodTo"], reverse=True):
        if p["status"] not in ("active", "pending_payment"):
            continue
        days = _days(p["periodTo"])
        pol_cards.append({"id": p["id"], "product": product_of(p), "subject": subject_label(p), "coverType": p.get("coverType"), "status": p["status"],
                          "periodFrom": p["periodFrom"], "periodTo": p["periodTo"], "grossPremium": p.get("grossPremium"), "daysToExpiry": days,
                          "renewalDue": days is not None and days <= 60, "hasDocuments": bool(p.get("documents"))})
    notes_in = [n for n in await store.read("notifications") if n.get("recipientCustomerId") == cid and n["channel"] == "in_app"]
    notes_in.sort(key=lambda n: n["createdAt"], reverse=True)
    activity = [{"id": n["id"], "title": n["title"], "body": n["body"], "at": n["createdAt"], "href": n.get("actionHref"), "category": n["category"]} for n in notes_in[:5]]
    actions.sort(key=lambda a: (not a.get("overdue"), a.get("at") or ""), reverse=False)
    return {"actions": actions, "tracker": tracker, "policies": pol_cards, "activity": activity,
            "counts": {"applications": len(active_cases), "activePolicies": sum(1 for p in policies if p["status"] == "active"),
                       "openClaims": sum(1 for c in claims if c["status"] in OPEN_CLAIM)}}


# ---------------------------------------------------------------------------
# Message threads (one per application or claim)
# ---------------------------------------------------------------------------

async def threads(user: Rec) -> list[Rec]:
    cid = customer_id_of(user)
    store = get_store()
    msgs = [m for m in await store.read("messages") if m.get("channel", "customer") == "customer"]
    names = {u["id"]: u["displayName"] for u in await store.read("users")}
    out = []
    items = [("application", c) for c in await store.read("cases") if c["customerId"] == cid] + \
            [("claim", c) for c in await store.read("claims") if c["customerId"] == cid]
    for kind, rec in items:
        mine = sorted([m for m in msgs if m["threadId"] == rec["id"]], key=lambda m: m["sentAt"])
        last = mine[-1] if mine else None
        unread = sum(1 for m in mine if m.get("fromRole") != "customer" and not m.get("readAt"))
        request = None
        if kind == "application" and rec["status"] == "awaiting_customer_docs":
            labels = [next((c["label"] for c in rec.get("checklist", []) if c["key"] == k), k.replace("_", " ")) for k in rec.get("requestedItems", [])]
            request = {"items": labels, "comment": rec.get("requestComment"), "href": f"/customer/buy?case={rec['id']}", "resolved": False}
        if kind == "claim" and rec["status"] == "awaiting_documents":
            labels = [d["label"] for d in rec.get("requiredDocuments", []) if d["key"] in (rec.get("requestedItems") or []) and d.get("status") != "present"]
            request = {"items": labels, "comment": rec.get("requestComment"), "href": f"/customer/claims/{rec['id']}", "resolved": False}
        if not mine and not request and (rec["status"] in CLOSED_CASE or rec["status"] in ("settled", "repudiated")):
            continue
        out.append({"kind": kind, "id": rec["id"], "title": (subject_label(rec) or rec["id"]) if kind == "application" else f"Claim · {subject_label(rec) or rec['id']}",
                    "subtitle": rec["id"], "unread": unread, "request": request,
                    "last": {"body": last["body"], "at": last["sentAt"], "mine": last.get("fromRole") == "customer", "fromName": names.get(last["fromUserId"], "Your broker")} if last else None,
                    "updatedAt": (last or {}).get("sentAt") or rec.get("updatedAt") or rec.get("createdAt")})
    out.sort(key=lambda t: (t["unread"] == 0 and not t["request"], -(datetime.fromisoformat(str(t["updatedAt"]).replace("Z", "+00:00")).timestamp() if t["updatedAt"] else 0)))
    return out


async def mark_thread_read(user: Rec, thread_id: str) -> int:
    cid = customer_id_of(user)
    store = get_store()
    owner = next((c for c in [*await store.read("cases"), *await store.read("claims")] if c["id"] == thread_id), None)
    if not owner or owner["customerId"] != cid:
        raise Forbidden("That conversation is not yours.")
    n = 0
    now = iso_now()
    async with store.transaction(["messages"]) as tx:
        for m in tx.read("messages"):
            if m["threadId"] == thread_id and m.get("channel", "customer") == "customer" and m.get("fromRole") != "customer" and not m.get("readAt"):
                m["readAt"] = now
                n += 1
        if n:
            tx.mark_dirty("messages")
    return n


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

LABELS = {"logbook": "Registration certificate", "kyc_id": "ID document", "national_id": "National ID", "kra_pin": "KRA PIN certificate", "driving_licence": "Driving licence",
          "address_proof": "Address proof", "proposal_form": "Proposal form", "police_abstract": "Police abstract", "damage_photos": "Photographs of damage",
          "repair_quotation": "Repair quotation", "birth_certificate": "Birth certificate", "payslips": "Payslips", "medical_report": "Medical report"}


async def documents(user: Rec) -> Rec:
    cid = customer_id_of(user)
    store = get_store()
    cases = {c["id"]: c for c in await store.read("cases") if c["customerId"] == cid}
    claims = {c["id"]: c for c in await store.read("claims") if c["customerId"] == cid}
    uploaded = []
    for d in await store.read("documents"):
        owner = cases.get(d.get("caseId") or "") or claims.get(d.get("claimId") or "")
        if not owner or d.get("superseded"):
            continue
        key = d.get("checklistKey") or d.get("classifiedAs") or ""
        uploaded.append({"id": d["id"], "filename": d["originalFilename"], "label": LABELS.get(key, "Document"), "uploadedAt": d.get("uploadedAt"),
                         "for": ("Claim " if d.get("claimId") else "Application ") + owner["id"], "subject": subject_label(owner),
                         "href": f"/customer/claims/{owner['id']}" if d.get("claimId") else f"/customer/applications/{owner['id']}",
                         "url": f"/api/documents/{d['id']}/file", "thumb": f"/api/documents/{d['id']}/thumb", "mimeType": d.get("mimeType")})
    uploaded.sort(key=lambda x: x["uploadedAt"] or "", reverse=True)
    issued = []
    for p in await store.read("policies"):
        if p["customerId"] != cid or not policy_service.can_see(user, p):
            continue
        note = next((n for n in await store.read("debit_notes") if n["id"] == p.get("debitNoteId")), None)
        view = policy_service.public_view(user, p, note)
        for d in view["documents"]:
            issued.append({"kind": d["kind"], "label": "Premium invoice" if d["kind"] == "debit_note" else d["label"], "policyId": p["id"], "subject": view["subject"],
                           "url": d["url"], "generatedAt": d.get("generatedAt"), "status": p["status"]})
    receipts = []
    for pay in await store.read("payments"):
        pol = next((x for x in await store.read("policies") if x["id"] == pay.get("policyId")), None)
        if not pol or pol["customerId"] != cid or pay["status"] != "confirmed" or not pay.get("receiptNo") or pay["leg"] not in ("customer_to_insurer", "claim_settlement"):
            continue
        receipts.append({"id": pay["id"], "receiptNo": pay["receiptNo"], "label": "Claim payment advice" if pay["leg"] == "claim_settlement" else "Premium receipt",
                         "amount": pay["amount"], "at": pay.get("confirmedAt"), "policyId": pay.get("policyId"), "url": f"/api/payments/{pay['id']}/receipt"})
    receipts.sort(key=lambda r: r["at"] or "", reverse=True)
    return {"issued": issued, "receipts": receipts, "uploaded": uploaded}


# ---------------------------------------------------------------------------
# Profile, preferences, contact change
# ---------------------------------------------------------------------------

def default_prefs() -> Rec:
    return {cat: {"in_app": True, "email": True, "sms": cat in ("payment", "claim", "case")} for cat in PREF_CATEGORIES}


async def profile(user: Rec) -> Rec:
    cid = customer_id_of(user)
    store = get_store()
    c = await store.get("customers", cid)
    org = next((o for o in await store.read("organisations") if o["id"] == c.get("brokerOrganisationId")), {})
    vehicles = []
    seen: set[str] = set()
    for p in sorted(await store.read("policies"), key=lambda x: x["periodTo"], reverse=True):
        v = p.get("vehicle") or {}
        reg = v.get("registrationNo")
        if p["customerId"] == cid and reg and reg not in seen:
            seen.add(reg)
            vehicles.append({"registrationNo": reg, "make": v.get("make"), "model": v.get("model"), "year": v.get("yearOfManufacture"), "policyId": p["id"],
                             "policyStatus": p["status"]})
    prefs = {**default_prefs(), **(c.get("preferences") or {})}
    return {"fullName": c["fullName"], "dateOfBirth": c.get("dateOfBirth"), "occupation": c.get("occupation"), "email": c.get("email"), "phone": c.get("phone"),
            "postalAddress": ", ".join(filter(None, [c.get("postalAddress"), c.get("postalCode"), c.get("town")])), "physicalAddress": c.get("physicalAddress"),
            "kraPinMasked": mask_pin(c.get("kraPin") or ""), "nationalIdMasked": mask_id(c.get("nationalId") or ""), "vehicles": vehicles,
            "preferences": prefs, "categories": PREF_CATEGORIES,
            "broker": {"name": org.get("name"), "licence": (org.get("iraLicence") or {}).get("number"), "phone": (org.get("contact") or {}).get("phone"),
                       "email": (org.get("contact") or {}).get("email"), "address": (org.get("contact") or {}).get("address")}}


async def reveal(user: Rec, field: str) -> str:
    cid = customer_id_of(user)
    if field not in ("kraPin", "nationalId"):
        raise ApiError("BAD_FIELD", "Only the KRA PIN and ID number can be revealed.", 422)
    store = get_store()
    async with store.transaction(["customers", "audit"]) as tx:
        c = tx.get("customers", cid)
        tx.write_audit(action="profile.reveal", entity_type="customer", entity_id=cid, summary=f"Customer revealed their own {'KRA PIN' if field == 'kraPin' else 'ID number'}",
                       before={}, after={"field": field})
        return str(c.get(field) or "")


async def save_preferences(user: Rec, prefs: Rec) -> Rec:
    cid = customer_id_of(user)
    clean = {}
    for cat in PREF_CATEGORIES:
        row = prefs.get(cat) or {}
        clean[cat] = {ch: bool(row.get(ch, True)) for ch in CHANNELS}
    async with get_store().transaction(["customers", "audit"]) as tx:
        tx.update("customers", cid, {"preferences": clean}, action="profile.preferences", summary="Notification preferences changed")
    return clean


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


async def request_otp(user: Rec, field: str, value: str) -> Rec:
    """Changing the email or phone needs a one-time code sent to the NEW address (simulated: it lands in the Outbox)."""
    import uuid

    cid = customer_id_of(user)
    value = (value or "").strip()
    if field == "email":
        if "@" not in value or "." not in value.split("@")[-1]:
            raise ApiError("BAD_EMAIL", "Enter a full email address, like name@example.com.", 422)
    elif field == "phone":
        digits = "".join(ch for ch in value if ch.isdigit())
        if digits.startswith("0"):
            digits = "254" + digits[1:]
        if len(digits) != 12 or not digits.startswith("2547") and not digits.startswith("2541"):
            raise ApiError("BAD_PHONE", "Enter a Kenyan mobile number, like 0711 234 567.", 422)
        value = f"+{digits[:3]} {digits[3:6]} {digits[6:9]} {digits[9:]}"
    else:
        raise ApiError("BAD_FIELD", "You can change your email or your phone number here.", 422)
    code = f"{random.randint(0, 999999):06d}"
    now = datetime.now(timezone.utc)
    async with get_store().transaction(["customers", "notifications", "audit"]) as tx:
        tx.update("customers", cid, {"pendingContact": {"field": field, "value": value, "codeHash": _hash(code),
                                                        "expiresAt": (now + timedelta(minutes=OTP_MINUTES)).isoformat().replace("+00:00", "Z"), "attempts": 0}},
                  action="profile.otp_sent", summary=f"Verification code sent to the new {field}")
        body = f"Your ACMA One Hub verification code is {code}. It expires in {OTP_MINUTES} minutes."
        tx.insert("notifications", {"id": f"NTF-{uuid.uuid4().hex[:10]}", "recipientUserId": None, "recipientCustomerId": cid,
                                    "channel": "sms" if field == "phone" else "email", "category": "system", "severity": "info", "title": "Verification code",
                                    "body": body, "renderedBody": body, "renderedSubject": "ACMA One Hub — your verification code" if field == "email" else None,
                                    "to": value, "actionLabel": None, "actionHref": None, "relatedType": "customer", "relatedId": cid, "read": True,
                                    "createdAt": iso_now(), "deliveredAt": iso_now()})
    sent_to = mask_email(value) if field == "email" else mask_phone(value)
    return {"field": field, "sentTo": sent_to, "expiresInMinutes": OTP_MINUTES, "demoCode": code if settings.demo_mode else None}


async def verify_otp(user: Rec, field: str, code: str) -> Rec:
    cid = customer_id_of(user)
    async with get_store().transaction(["customers", "audit"]) as tx:
        c = tx.get("customers", cid)
        pend = c.get("pendingContact") or {}
        if pend.get("field") != field:
            raise ApiError("NO_CODE", "Ask for a new code first.", 409)
        if pend.get("expiresAt", "") < iso_now():
            raise ApiError("CODE_EXPIRED", "That code has expired. Ask for a new one.", 409)
        if int(pend.get("attempts", 0)) >= 5:
            raise ApiError("TOO_MANY_ATTEMPTS", "Too many tries. Ask for a new code.", 429)
        if _hash((code or "").strip()) != pend.get("codeHash"):
            tx.update("customers", cid, {"pendingContact": {**pend, "attempts": int(pend.get("attempts", 0)) + 1}})
            raise ApiError("WRONG_CODE", "That code is not right. Check the message and try again.", 422)
        before = c.get(field)
        tx.update("customers", cid, {field: pend["value"], "pendingContact": None}, action="profile.contact_changed", summary=f"{field.capitalize()} changed after verification")
        tx.write_audit(action="profile.contact_changed", entity_type="customer", entity_id=cid, summary=f"{field} changed (verified by one-time code)",
                       before={field: before}, after={field: pend["value"]})
    return await profile(user)

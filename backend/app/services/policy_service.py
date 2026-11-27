"""Policies: building one from the accepted quote, its four documents, who may see it, and the edits made at gate 6.

The lifecycle of the record:

    pending_issue    WF-05 has drafted it; the underwriter is reviewing the wording and the four documents (gate 6)
    pending_payment  the underwriter issued it; the debit note awaits the customer's premium (gate 7 sends the link)
    active           the customer has paid (Phase 7)

A policy is never priced here. It carries the accepted option's breakdown exactly as the customer saw it.
"""

from __future__ import annotations

import hashlib
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.ai import wording as wd
from app.ai.validators import RationaleError
from app.config import settings
from app.core import ApiError, Forbidden, NotFound, iso_now
from app.products import LIFE, product_of, subject_label
from app.services import case_service, quote_service
from app.services.scope import is_admin, is_broker, is_customer, is_underwriter
from app.store.counters import next_ref
from app.store.json_store import get_store

Rec = dict[str, Any]

DOC_KINDS = {"schedule": "Policy schedule", "policy": "Policy document", "certificate": "Certificate", "debit_note": "Debit note"}
_KEY = {"schedule": "schedule", "policy": "policy", "certificate": "certificate", "debit_note": "debitNote"}
_FILE = {"schedule": "schedule", "policy": "policy", "certificate": "certificate", "debit_note": "debit-note"}

EXTRA_LABELS = {"zero_dep": "Zero depreciation", "engine_protect": "Engine protection", "rsa": "Roadside assistance",
                "consumables": "Consumables", "return_to_invoice": "Return to invoice",
                "accidental_death": "Accidental death rider", "critical_illness": "Critical illness rider", "waiver_of_premium": "Waiver of premium rider"}


def cert_label(product: str) -> str:
    return "Certificate of assurance" if product == LIFE else "Motor certificate"


# ---------------------------------------------------------------------------
# Building the policy from the accepted quote
# ---------------------------------------------------------------------------

async def accepted_terms(case: Rec) -> tuple[Rec, Rec]:
    """The quote and the option the customer accepted."""
    store = get_store()
    quotes = [q for q in await store.read("quotes") if q["id"] in case.get("quoteIds", [])]
    quote = next((q for q in quotes if q["status"] == "customer_approved"), None)
    option = next((o for o in (quote or {}).get("options", []) if o["id"] == case.get("selectedQuoteOptionId")), None)
    if not quote or not option:
        raise ApiError("NO_ACCEPTED_QUOTE", "There is no accepted quote to issue a policy from.", 409)
    return quote, option


def party_of(case: Rec, customer: Rec, org: Rec) -> Rec:
    addr = ", ".join(filter(None, [customer.get("postalAddress"), customer.get("postalCode"), customer.get("town")]))
    return {"customerName": customer["fullName"], "kraPin": customer.get("kraPin"), "address": addr or customer.get("physicalAddress"),
            "brokerName": org["name"], "brokerId": org["id"]}


def _one_year(start: date) -> date:
    try:
        return start.replace(year=start.year + 1) - timedelta(days=1)
    except ValueError:
        return date(start.year + 1, 2, 28)


def build_policy(case: Rec, quote: Rec, option: Rec, vals: dict[str, Any], policy_id: str, debit_note_id: str, now: str) -> Rec:
    """The draft policy record. Money is copied from the accepted option; descriptive fields from the verified extraction."""
    product = product_of(case)
    b = option["breakdown"]
    cover = case.get("requestedCover") or {}
    base = {
        "id": policy_id, "caseId": case["id"], "customerId": case["customerId"], "organisationId": case["organisationId"], "product": product,
        "status": "pending_issue", "coverType": option["coverType"], "optionId": option["id"], "optionName": option["name"], "quoteId": quote["id"],
        "sumInsured": option["sumInsured"], "grossPremium": b["totalPayable"], "commission": b["commission"], "netToInsurer": b["netToInsurer"],
        "breakdown": b, "limits": option.get("limits") or {}, "excesses": option.get("excesses") or {}, "extrasKeys": list(option.get("extrasKeys") or []),
        "extrasLabels": [EXTRA_LABELS.get(k, k) for k in option.get("extrasKeys") or []], "draftedAt": now, "issuedAt": None, "issuedBy": None,
        "debitNoteId": debit_note_id, "coreRef": case.get("coreRef"), "renewalOf": case.get("renewalOfPolicyId"), "endorsements": [], "version": 1,
    }
    if product == LIFE:
        life = case.get("life") or {}
        start = _d(vals.get("life.commencementDate") or life.get("commencementDate") or cover.get("periodFrom")) or date.today()
        bens = []
        for i in range(0, 6):
            name = vals.get(f"beneficiaries.{i}.fullName")
            if name:
                bens.append({"fullName": name, "relationship": vals.get(f"beneficiaries.{i}.relationship"), "share": vals.get(f"beneficiaries.{i}.share")})
        base.update(periodFrom=start.isoformat(), periodTo=_one_year(start).isoformat(), vehicle=None,
                    life={"planType": vals.get("life.planType") or life.get("planType"), "sumAssured": option["sumInsured"],
                          "termYears": vals.get("life.termYears") or life.get("termYears"), "beneficiaries": bens,
                          "premiumFrequency": vals.get("life.premiumFrequency") or life.get("premiumFrequency") or "annual"},
                    clauses=[], antiTheft=False, youngDriver=False)
        return base
    cv = case.get("vehicle") or {}

    def pick(path: str, key: str) -> Any:
        return vals.get(path) if vals.get(path) not in (None, "") else cv.get(key)

    start = _d(vals.get("cover.periodFrom") or cover.get("periodFrom")) or date.today()
    end = _d(vals.get("cover.periodTo") or cover.get("periodTo")) or _one_year(start)
    drivers = case.get("drivers") or []
    base.update(
        periodFrom=start.isoformat(), periodTo=end.isoformat(), life=None,
        vehicle={"vehicleType": cv.get("vehicleType") or "four_wheeler", "registrationNo": pick("vehicle.registrationNo", "registrationNo"),
                 "make": pick("vehicle.make", "make"), "model": pick("vehicle.model", "model"), "bodyType": pick("vehicle.bodyType", "bodyType"),
                 "chassisNo": pick("vehicle.chassisNo", "chassisNo"), "engineNo": pick("vehicle.engineNo", "engineNo"),
                 "yearOfManufacture": pick("vehicle.yearOfManufacture", "yearOfManufacture"), "cubicCapacity": pick("vehicle.cubicCapacity", "cubicCapacity"),
                 "grossWeight": pick("vehicle.grossWeight", "grossWeight"), "idv": b.get("idv"),
                 "financierInterest": vals.get("vehicle.financierInterest") or cv.get("financierInterest"), "estimatedValue": cv.get("estimatedValue")},
        antiTheft=bool(vals.get("vehicle.antiTheftDevice") or cv.get("antiTheftDevice")), clauses=[],
        youngDriver=any((d.get("age") or 99) < 25 for d in drivers))
    return base


def _d(v: Any) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def build_debit_note(policy: Rec, now: str, cfg: Rec) -> Rec:
    issued = date.fromisoformat(now[:10])
    pay = cfg.get("payments", {})
    subject = subject_label(policy) or ""
    label = "Life" if policy["product"] == LIFE else "Motor"
    return {
        "id": policy["debitNoteId"], "policyId": policy["id"], "caseId": policy["caseId"], "issuedAt": now,
        "dueDate": (issued + timedelta(days=int(pay.get("debitNoteDueDays", 14)))).isoformat(),
        # The customer pays APA directly (Insurance Act s.64VB). `commission` is the suggested broker payout until APA decides it;
        # `netAmount` is what APA keeps (gross less the payout). commission + netAmount == grossAmount at every step.
        "payee": "ACMA Insurance", "grossAmount": policy["grossPremium"], "commission": policy["commission"], "netAmount": policy["netToInsurer"],
        "premiumExGst": policy["breakdown"].get("subtotal", policy["grossPremium"]),
        "gst": sum(int(x.get("amount", 0)) for x in policy["breakdown"].get("levies", [])),
        "narration": f"{label} · {subject} · {date.fromisoformat(policy['periodFrom']):%d %b %y} to {date.fromisoformat(policy['periodTo']):%d %b %y}",
        "customerLeg": {"status": "pending", "paymentId": None, "paidAt": None},
        "brokerPayout": {"status": "pending", "suggested": policy["commission"], "amount": None, "decidedBy": None, "decidedAt": None, "note": None,
                         "paymentId": None, "paidAt": None, "dueDate": None},
        "status": "draft", "insurerLink": None, "paymentLink": None,
    }


def dmvic_ref(policy_id: str, year: int) -> str:
    return f"IIB/{year}/{int(hashlib.sha1(policy_id.encode()).hexdigest()[:6], 16) % 9000000 + 1000000}"


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

def _rel(policy_id: str, kind: str) -> str:
    return f"generated/{policy_id.replace('/', '-')}-{_FILE[kind]}.pdf"


def render_documents(policy: Rec, party: Rec, debit_note: Rec, only: tuple[str, ...] | None = None) -> Rec:
    """Write the PDFs and return the policy's `documents` block. `only` re-renders just those kinds (a wording edit)."""
    from app.pdf import documents as pdf

    tokens = wd.token_values(policy, party)
    filled = wd.fill_wording(policy["wording"], tokens)
    cert = {k: wd.fill(v, tokens) if v else v for k, v in policy["certificate"].items()}
    if not policy.get("dmvicRef"):
        cert["dmvicNote"] = None if policy["product"] == LIFE else cert.get("dmvicNote")
    filled["clauses_titles"] = [c["title"] for c in filled["clauses"]]
    docs = dict(policy.get("documents") or {})
    stamp = iso_now()
    root = settings.data_path
    policy_view = {**policy, "clauses": [c["title"] for c in filled["clauses"]]}
    todo = only or tuple(DOC_KINDS)
    for kind in todo:
        path = root / _rel(policy["id"], kind)
        if kind == "schedule":
            pdf.render_schedule(path, policy_view, party, filled)
        elif kind == "policy":
            pdf.render_policy(path, policy_view, party, filled)
        elif kind == "certificate":
            pdf.render_certificate(path, policy_view, party, cert)
        else:
            pdf.render_debit_note(path, policy_view, debit_note, party)
        entry: Rec = {"path": _rel(policy["id"], kind), "generatedAt": stamp}
        if kind == "certificate" and policy.get("dmvicRef"):
            entry["dmvicRef"] = policy["dmvicRef"]
        docs[_KEY[kind]] = entry
    return docs


async def rerender(policy_id: str, only: tuple[str, ...] | None = None) -> None:
    store = get_store()
    policy = await store.get("policies", policy_id)
    if not policy.get("wording"):
        return
    case = await store.get("cases", policy["caseId"])
    customer = await store.get("customers", policy["customerId"])
    org = await store.get("organisations", policy["organisationId"])
    note = await store.get("debit_notes", policy["debitNoteId"])
    docs = render_documents(policy, party_of(case, customer, org), note, only)
    async with store.transaction(["policies"]) as tx:
        tx.update("policies", policy_id, {"documents": docs, "updatedAt": iso_now()}, action="policy.documents", summary=f"Documents regenerated for {policy_id}")


# ---------------------------------------------------------------------------
# Who sees what
# ---------------------------------------------------------------------------

def can_see(user: Rec, policy: Rec) -> bool:
    """Admin and underwriters see every policy (a draft too: it is theirs to issue). A broker sees their own organisation's once it is
    issued. A customer sees their own once it is issued and the payment request is out."""
    if is_admin(user) or is_underwriter(user):
        return True
    if is_broker(user):
        return policy["organisationId"] == user.get("organisationId") and policy["status"] != "pending_issue"
    if is_customer(user):
        return policy["customerId"] == user.get("customerId") and policy["status"] in ("pending_payment", "active", "lapsed", "expired", "cancelled")
    return False


def _visible_kinds(user: Rec, policy: Rec, note: Rec | None) -> list[str]:
    if is_customer(user):
        kinds = [] if policy["status"] == "pending_payment" else ["schedule", "policy", "certificate"]
        if note and note.get("paymentLink"):
            kinds.append("debit_note")
        return kinds
    return list(DOC_KINDS)


def public_view(user: Rec, policy: Rec, note: Rec | None) -> Rec:
    out = {k: policy.get(k) for k in ("id", "caseId", "customerId", "organisationId", "product", "status", "coverType", "optionName", "periodFrom", "periodTo",
                                      "sumInsured", "grossPremium", "vehicle", "life", "limits", "excesses", "extrasLabels", "issuedAt", "debitNoteId",
                                      "wordingSource", "renewalOf", "draftedAt")}
    out["subject"] = subject_label(policy)
    out["documents"] = [{"kind": k, "label": cert_label(policy["product"]) if k == "certificate" else DOC_KINDS[k], "url": f"/api/policies/{policy['id']}/documents/{k}",
                         "generatedAt": (policy.get("documents") or {}).get(_KEY[k], {}).get("generatedAt")}
                        for k in _visible_kinds(user, policy, note) if (policy.get("documents") or {}).get(_KEY[k])]
    out["dmvicRef"] = policy.get("dmvicRef")
    if not is_customer(user):
        out.update(commission=policy.get("commission"), netToInsurer=policy.get("netToInsurer"), breakdown=policy.get("breakdown"))
    else:
        out["breakdown"] = {k: v for k, v in (policy.get("breakdown") or {}).items() if k not in ("commission", "commissionRate", "commissionBasis", "netToInsurer")}
    if note:
        out["debitNote"] = {k: note.get(k) for k in ("id", "status", "dueDate", "narration", "grossAmount", "paymentLink", "customerLeg", "payee")}
        if not is_customer(user):
            out["debitNote"].update(commission=note.get("commission"), netAmount=note.get("netAmount"), brokerPayout=note.get("brokerPayout"),
                                    insurerLink=note.get("insurerLink"))
    return out


async def get_policy(user: Rec, policy_id: str) -> Rec:
    store = get_store()
    try:
        policy = await store.get("policies", policy_id)
    except Exception as e:  # the store raises its own not-found
        raise NotFound("POLICY_NOT_FOUND", f"No policy {policy_id}") from e
    if not can_see(user, policy):
        raise Forbidden("You cannot see that policy.")
    note = None
    if policy.get("debitNoteId"):
        note = next((n for n in await store.read("debit_notes") if n["id"] == policy["debitNoteId"]), None)
    return public_view(user, policy, note)


async def list_policies(user: Rec, q: str = "", status: str | None = None) -> list[Rec]:
    store = get_store()
    customers = {c["id"]: c for c in await store.read("customers")}
    notes = {n["id"]: n for n in await store.read("debit_notes")}
    out = []
    needle = q.replace(" ", "").casefold()
    for p in await store.read("policies"):
        if not can_see(user, p) or (status and p["status"] != status):
            continue
        name = customers.get(p["customerId"], {}).get("fullName", "")
        subject = subject_label(p) or ""
        if needle and needle not in f"{p['id']}{name}{subject}".replace(" ", "").casefold():
            continue
        row = {"id": p["id"], "product": product_of(p), "customerName": name, "subject": subject, "coverType": p.get("coverType"), "status": p["status"],
               "periodFrom": p["periodFrom"], "periodTo": p["periodTo"], "sumInsured": p["sumInsured"], "grossPremium": p["grossPremium"],
               "caseId": p.get("caseId"), "debitNoteId": p.get("debitNoteId"), "debitNoteStatus": (notes.get(p.get("debitNoteId") or "") or {}).get("status"),
               "hasDocuments": bool(p.get("documents")),
               "issuedAt": p.get("issuedAt"), "_at": p.get("activatedAt") or p.get("issuedAt") or p.get("draftedAt") or p.get("periodFrom")}
        if is_customer(user):
            row.pop("caseId", None)
        out.append(row)
    # Newest first: the policy issued (or drafted) most recently is on top.
    out.sort(key=lambda r: r.pop("_at") or "", reverse=True)
    return out


async def document_path(user: Rec, policy_id: str, kind: str) -> tuple[Path, str]:
    if kind not in DOC_KINDS:
        raise ApiError("BAD_DOCUMENT", "Choose schedule, policy, certificate or debit_note.", 422)
    store = get_store()
    policy = await store.get("policies", policy_id)
    if not can_see(user, policy):
        raise Forbidden("You cannot open that document.")
    note = next((n for n in await store.read("debit_notes") if n["id"] == policy.get("debitNoteId")), None)
    if kind not in _visible_kinds(user, policy, note):
        raise Forbidden("That document is not available to you yet.")
    entry = (policy.get("documents") or {}).get(_KEY[kind])
    if not entry:
        raise NotFound("DOCUMENT_NOT_FOUND", "That document has not been generated.")
    path = settings.data_path / entry["path"]
    if not path.exists():
        raise NotFound("DOCUMENT_MISSING", "The file is missing. Regenerate the policy documents.")
    return path, f"{policy_id.replace('/', '-')}-{_FILE[kind]}.pdf"


# ---------------------------------------------------------------------------
# The policy under review at gate 6 / the payment-link preview at gate 7
# ---------------------------------------------------------------------------

async def case_policy(user: Rec, case_id: str) -> Rec | None:
    case = await case_service.scoped_case(user, case_id)
    pid = case.get("policyId")
    if not pid:
        return None
    store = get_store()
    policy = await store.get("policies", pid)
    if not can_see(user, policy):
        return None
    note = next((n for n in await store.read("debit_notes") if n["id"] == policy.get("debitNoteId")), None)
    view = public_view(user, policy, note)
    if is_customer(user):
        return view
    customer = await store.get("customers", policy["customerId"])
    org = await store.get("organisations", policy["organisationId"])
    tokens = wd.token_values(policy, party_of(case, customer, org))
    view.update(wording=policy.get("wording"), certificateWording=policy.get("certificate"), tokens=tokens,
                filled=wd.fill_wording(policy.get("wording") or {}, tokens), wordingSource=policy.get("wordingSource"),
                wordingNote=policy.get("wordingNote"), rationale=policy.get("wordingRationale") or [], rationaleStatus=policy.get("rationaleStatus"),
                omitted=(policy.get("wording") or {}).get("omittedForLackOfRule", []), version=policy.get("version"))
    return view


async def edit_wording(user: Rec, case_id: str, changes: list[Rec]) -> Rec:
    """Gate 6, Modify: edit the wording. Prose only, never a figure; each change needs a reason and is recorded on the gate."""
    from app.services import gate_service

    store = get_store()
    async with store.transaction(["cases", "policies", "audit"]) as tx:
        case = tx.get("cases", case_id)
        case_service.assert_can_see(user, case)
        if case["status"] != "issuance_review":
            raise ApiError("GATE_NOT_OPEN", "The wording can be edited while the policy is waiting to be issued.", 409)
        if not (is_admin(user) or is_underwriter(user)):
            raise Forbidden("Only the insurer edits the wording.")
        policy = tx.get("policies", case["policyId"])
        w = {**policy["wording"], "clauses": [dict(c) for c in policy["wording"]["clauses"]]}
        cert = dict(policy["certificate"])
        now = iso_now()
        mods = []
        for c in changes:
            path, after, reason = str(c.get("path") or ""), c.get("after"), str(c.get("reason") or "").strip()
            if not reason:
                raise ApiError("REASON_REQUIRED", "Every change needs a reason. It is recorded with the change.", 422)
            if not isinstance(after, str) or not after.strip():
                raise ApiError("WORDING_EMPTY", "The wording cannot be left empty.", 422)
            try:
                wd.check_edit(path, after, policy["product"])
            except RationaleError as e:
                raise ApiError("WORDING_REFUSED", str(e), 422) from e
            before = _set_path(w, cert, path, after)
            mods.append({"path": path, "before": before, "after": after, "reason": reason, "by": user["id"], "at": now})
        g = gate_service.gate_record(case, 6)
        gates = {**case.get("gates", {}), "6": {**g, "modifications": [*g.get("modifications", []), *mods]}}
        tx.update("cases", case_id, {"gates": gates}, action="gate.modify", summary=f"{len(mods)} wording change(s) recorded")
        tx.update("policies", policy["id"], {"wording": w, "certificate": cert, "wordingSource": "edited" if policy.get("wordingSource") != "fallback" else "fallback+edited",
                                             "updatedAt": now}, action="policy.wording", summary=f"Wording edited on {policy['id']}")
        tx.write_audit(action="gate.modify", entity_type="case", entity_id=case_id, summary=f"Issuance: {len(mods)} wording change(s)", before={}, after={"changes": mods})
        pid = policy["id"]
    await rerender(pid, ("schedule", "policy", "certificate"))
    return await case_policy(user, case_id) or {}


def _set_path(w: Rec, cert: Rec, path: str, after: str) -> Any:
    """Write `after` at `path` ('preamble', 'clauses.2.body', 'conditionsPrecedent.0', 'cert.limitationsAsToUse') and return what was there."""
    parts = path.split(".")
    try:
        if parts[0] == "cert":
            before = cert.get(parts[1])
            if parts[1] not in wd.CERT_FIELDS:
                raise KeyError(parts[1])
            cert[parts[1]] = after
            return before
        if parts[0] in wd.PROSE_FIELDS and len(parts) == 1:
            before = w.get(parts[0])
            w[parts[0]] = after
            return before
        if parts[0] in ("conditionsPrecedent", "generalExceptions") and len(parts) == 2:
            i = int(parts[1])
            before = w[parts[0]][i]
            w[parts[0]][i] = after
            return before
        if parts[0] == "clauses" and len(parts) == 3 and parts[2] in ("title", "body"):
            i = int(parts[1])
            before = w["clauses"][i][parts[2]]
            w["clauses"][i][parts[2]] = after
            return before
    except (KeyError, IndexError, ValueError) as e:
        raise ApiError("BAD_WORDING_PATH", f"There is no wording at '{path}'.", 422) from e
    raise ApiError("BAD_WORDING_PATH", f"There is no wording at '{path}'.", 422)


async def update_payment_terms(tx: Any, case: Rec, user: Rec, changes: list[Rec]) -> list[Rec]:
    """Gate 7, Modify: the due date and a covering note for the payment request."""
    policy = tx.get("policies", case["policyId"])
    note = tx.get("debit_notes", policy["debitNoteId"])
    patch: Rec = {}
    mods = []
    now = iso_now()
    for c in changes:
        path, after, reason = c.get("path"), c.get("after"), str(c.get("reason") or "").strip()
        if path == "dueDate":
            d = _d(after)
            if d is None or d < date.today():
                raise ApiError("BAD_DUE_DATE", "Choose a due date that is today or later.", 422)
            patch["dueDate"] = d.isoformat()
            mods.append({"path": "dueDate", "before": note["dueDate"], "after": d.isoformat(), "reason": reason, "by": user["id"], "at": now})
        elif path == "message":
            patch["linkMessage"] = str(after or "")[:500]
            mods.append({"path": "message", "before": note.get("linkMessage"), "after": patch["linkMessage"], "reason": reason, "by": user["id"], "at": now})
        else:
            raise ApiError("BAD_CHANGE", "At this gate you can change the due date or the message to the customer.", 422)
    if patch:
        tx.update("debit_notes", note["id"], patch, action="debit_note.terms", summary=f"Payment terms changed on {note['id']}")
    return mods


__all__ = ["accepted_terms", "build_debit_note", "build_policy", "case_policy", "dmvic_ref", "document_path", "edit_wording", "get_policy",
           "list_policies", "next_ref", "party_of", "quote_service", "render_documents", "rerender", "update_payment_terms"]

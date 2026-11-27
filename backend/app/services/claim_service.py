"""Claims (docs/05 §7, docs/06 §6, docs/07 gate 8): intimation, the document checklist, policy validation, the settlement engine,
duplicate and anomaly signals, the broker's lodging, gate 8 (with the second approval above the authority limit) and settlement.

Money is computed here, in code, from the rule book (`MP-EXC-*`, `MP-CLM-*`), on the India Motor Tariff basis: the assessed loss
less depreciation on parts (unless zero depreciation is in force), less the compulsory deductible, less salvage, capped at the IDV.
A theft or a constructive total loss is settled at the IDV less the deductible.
The model re-derives the figure as an independent check (`ai/claims_ai.py`), it never sets it.

The claim machine lives in `case_state.CLAIM_STATES`; every status change goes through `case_state.claim_transition`.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.core import ApiError, Forbidden, NotFound, iso_now
from app.money import inr
from app.products import LIFE, product_of, subject_label
from app.services import case_state, notification_service
from app.services.scope import can_see, is_admin, is_broker, is_customer, is_underwriter
from app.store.counters import next_ref
from app.store.json_store import Tx, get_store

Rec = dict[str, Any]

CLAIM_TYPES = {"own_damage": "Accident / own damage", "theft": "Theft", "windscreen": "Glass / windscreen", "third_party": "Third party"}
OPEN = ("intimated", "registered", "awaiting_documents", "under_assessment", "lodged", "awaiting_checker", "approved")
UPLOADABLE = ("intimated", "registered", "awaiting_documents", "under_assessment")
ASSESSOR = "Deshmukh Surveyors & Loss Assessors (IRDAI licensed surveyor)"
PAYMENT_DAYS = 5   # an approved claim is paid within five days (shown to the customer as the expected payment date)

DOC_LABEL = {
    "police_abstract": "Police report (FIR)", "damage_photos": "Photographs of damage", "driving_licence": "Driving licence",
    "repair_quotation": "Repair quotation", "keys": "Both sets of keys (photograph)", "anti_theft_status_report": "Anti-theft device status report",
}
DOC_HINT = {
    "police_abstract": "The FIR or police report from the station where the incident was reported.",
    "damage_photos": "Clear photos of the damage, and one showing the number plate.",
    "driving_licence": "The licence of whoever was driving.",
    "repair_quotation": "The garage's quotation for the repair.",
    "keys": "A photo of both sets of keys together.",
    "anti_theft_status_report": "The tracking or anti-theft company's report on the device.",
}


# ---------------------------------------------------------------------------
# The rule book
# ---------------------------------------------------------------------------

async def rules_by_id() -> dict[str, Rec]:
    r = await get_store().read("rules")
    rows = r.get("rules", []) if isinstance(r, dict) else r
    return {x["id"]: x for x in rows}


def _basis(rules: dict[str, Rec], rid: str) -> Rec:
    return (rules.get(rid) or {}).get("basis") or {}


# ---------------------------------------------------------------------------
# Checklist and policy validation
# ---------------------------------------------------------------------------

def checklist_for(claim_type: str, cfg: Rec, rules: dict[str, Rec]) -> list[Rec]:
    """The documents a claim of this type needs (MP-CLM-05, MP-CLM-07)."""
    if claim_type == "windscreen":
        keys = [("damage_photos", True), ("repair_quotation", True)]
    elif claim_type == "theft":
        extra = _basis(rules, "MP-CLM-07").get("required", ["keys", "anti_theft_status_report"])
        keys = [("police_abstract", True), ("driving_licence", True)] + [(k, True) for k in extra]
    else:
        base = cfg.get("checklists", {}).get("CLAIM") or [{"key": k, "required": True} for k in ("police_abstract", "damage_photos", "driving_licence")]
        keys = [(c["key"], bool(c.get("required"))) for c in base]
    return [{"key": k, "label": DOC_LABEL.get(k, k.replace("_", " ").capitalize()), "hint": DOC_HINT.get(k), "required": req,
             "status": "missing" if req else "optional", "documentId": None} for k, req in keys]


def _d(v: Any) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def cover_includes(policy: Rec, claim_type: str) -> tuple[bool, str]:
    cover = str(policy.get("coverType") or "")
    extras = set(policy.get("extrasKeys") or [])
    if cover == "comprehensive":
        return True, "A comprehensive (package) policy covers own damage, theft, glass and third-party liability."
    if cover == "own_damage":
        ok = claim_type != "third_party"
        return ok, ("Standalone own damage covers the insured vehicle: accident, theft and glass." if ok
                    else "Standalone own damage does not cover third-party liability; that is on the separate third-party policy.")
    if cover == "third_party":
        ok = claim_type == "third_party"
        return ok, "Third-party-only cover pays only claims made by other people." if ok else "Third-party-only cover does not cover the insured vehicle."
    return False, f"The cover ({cover or 'unknown'}) does not include this type of claim."


def validate_policy(policy: Rec, incident_date: str | None, claim_type: str) -> Rec:
    """The four green/red strips (MP-CLM-01): active, in period, cover, excess (filled in by the caller)."""
    inc = _d(incident_date)
    start, end = _d(policy.get("periodFrom")), _d(policy.get("periodTo"))
    active = policy.get("status") == "active"
    in_period = bool(inc and start and end and start <= inc <= end)
    future = bool(inc and inc > date.today())
    covered, cover_note = cover_includes(policy, claim_type)
    checks = [
        {"key": "policyActive", "label": "Policy active", "ok": active, "ruleId": "MP-CLM-01",
         "detail": "The premium is paid and the policy is in force." if active else f"The policy is {str(policy.get('status', '')).replace('_', ' ')}."},
        {"key": "incidentInPeriod", "label": "Incident in the period of insurance", "ok": in_period and not future, "ruleId": "MP-CLM-01",
         "detail": ("The incident date is in the future." if future else
                    f"{inc:%d %b %Y} is within {start:%d %b %Y} to {end:%d %b %Y}." if in_period and inc and start and end else
                    "Choose the incident date." if not inc else "The incident date is outside the period of insurance.")},
        {"key": "coverIncludesClaimType", "label": f"Cover includes {CLAIM_TYPES.get(claim_type, claim_type).lower()}", "ok": covered, "ruleId": "MP-CLM-01",
         "detail": cover_note},
    ]
    return {"policyActive": active, "incidentInPeriod": in_period and not future, "coverIncludesClaimType": covered, "checks": checks}


# ---------------------------------------------------------------------------
# The settlement engine
# ---------------------------------------------------------------------------

def _age_months(policy: Rec, incident: date | None = None) -> int:
    yom = (policy.get("vehicle") or {}).get("yearOfManufacture")
    try:
        on = incident or date.today()
        return max(0, (on.year - int(yom)) * 12) if yom else 0
    except (TypeError, ValueError):
        return 0


def _metal_rate(basis: Rec, months: int) -> float:
    for band in basis.get("metalByAge") or []:
        if band.get("maxAgeMonths") is None or months <= band["maxAgeMonths"]:
            return float(band["rate"])
    return 0.5


def _int_or_none(v: Any) -> int | None:
    try:
        return int(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def compute_settlement(policy: Rec, claim_type: str, assessed: int, salvage: int, rules: dict[str, Rec], cfg: Rec,
                       excess_override: int | None = None, parts: Rec | None = None, incident_date: str | None = None) -> Rec:
    """assessed - depreciation - deductible - salvage (MP-CLM-02), capped at the IDV (MP-CLM-03), with the authority check (MP-CLM-04).
    Theft and constructive total loss: IDV - deductible (MP-EXC-03). Every deduction cites its rule; they are the `excessComponents`."""
    from app.money import inr

    extras = set(policy.get("extrasKeys") or [])
    veh = policy.get("vehicle") or {}
    vtype = veh.get("vehicleType") or "four_wheeler"
    cc = _int_or_none(veh.get("cubicCapacity"))
    idv = int(policy.get("sumInsured") or 0)
    comps: list[Rec] = []
    dep_b = _basis(rules, "MP-EXC-02")
    tl_b = _basis(rules, "MP-EXC-03")
    months = _age_months(policy, _d(incident_date))
    ctl = claim_type == "own_damage" and idv > 0 and assessed > idv * float(tl_b.get("ctlThreshold", 0.75))
    total_loss = claim_type == "theft" or ctl
    if claim_type in ("own_damage", "windscreen", "theft"):
        if total_loss:
            assessed = idv if (claim_type == "theft" or assessed > idv) else assessed
        elif claim_type == "windscreen":
            comps.append({"ruleId": "MP-EXC-02", "label": "Depreciation on glass", "basis": "Glass is not depreciated", "calculated": 0, "applied": 0,
                          "governedBy": "rate", "waived": False, "waivedBy": None, "working": "Glass parts carry nil depreciation."})
        else:
            split = parts or dep_b.get("defaultSplit") or {"labour": 0.3, "metal": 0.45, "plastic": 0.2, "glass": 0.05}
            itemised = parts is not None
            waived = (dep_b.get("waivedBy") or "zero_dep") in extras
            lines = [("metal", "metal parts", _metal_rate(dep_b, months)),
                     ("plastic", "rubber, nylon and plastic parts", float(dep_b.get("rubberPlastic", 0.5))),
                     ("glass", "glass", float(dep_b.get("glass", 0.0)))]
            for key, label, r_ in lines:
                share = int(split.get(key, 0)) if itemised else int(round(float(split.get(key, 0)) * assessed))
                calc = int(round(share * r_))
                if r_ == 0:
                    continue
                note = "" if itemised else f" ({float(split.get(key, 0)) * 100:g}% of the estimate, the MP-EXC-02 split)"
                comps.append({"ruleId": "MP-EXC-02", "label": f"Depreciation on {label} ({r_ * 100:g}%)",
                              "basis": f"{r_ * 100:g}% of {inr(share)} of {label}{note}",
                              "calculated": calc, "applied": 0 if waived else calc, "governedBy": "waived" if waived else "rate",
                              "waived": waived, "waivedBy": "Zero depreciation" if waived else None,
                              "working": (f"{r_ * 100:g}% of {inr(share)} is {inr(calc)}"
                                          + (f" (the vehicle is {months // 12} year(s) old)" if key == "metal" else "")
                                          + ("; waived because zero depreciation is in force." if waived else "."))})
        amounts = _basis(rules, "MP-EXC-01").get("amounts") or (cfg.get("excesses") or {}).get("compulsory") or {}
        key = "four_wheeler_above_1500cc" if vtype == "four_wheeler" and (cc or 0) > 1500 else vtype
        ded = int(amounts.get(key, amounts.get(vtype, 1000)))
        tail = ""
        if total_loss:
            what = "Theft" if claim_type == "theft" else "A constructive total loss (repair above 75% of the IDV)"
            tail = f" {what} is settled at the IDV of {inr(idv)} with no depreciation (MP-EXC-03)."
        comps.append({"ruleId": "MP-EXC-01", "label": "Compulsory deductible", "basis": f"{inr(ded)} per claim ({vtype.replace('_', ' ')})",
                      "calculated": ded, "applied": ded, "governedBy": "flat", "waived": False, "waivedBy": None,
                      "working": f"The compulsory deductible of {inr(ded)} is taken from every own-damage claim.{tail}"})
    excess = sum(int(c["applied"]) for c in comps) if excess_override is None else int(excess_override)
    raw = assessed - excess - salvage
    cap: int | None = idv or None
    cap_rule, cap_label = "MP-CLM-03", "IDV"
    if claim_type == "third_party":
        cap, cap_label = None, "court award (third-party liability is unlimited)"
    net = max(0, raw)
    capped = cap is not None and net > cap
    if capped and cap is not None:
        net = cap
    limit = int(_basis(rules, "MP-CLM-04").get("authorityLimit") or (cfg.get("thresholds") or {}).get("claimAuthorityLimit", 250000))
    return {
        "assessedAmount": assessed, "excessComponents": comps, "excess": excess, "excessOverridden": excess_override is not None,
        "salvage": salvage, "netBeforeCap": raw, "cap": cap, "capLabel": cap_label, "capRule": cap_rule, "capped": capped, "netPayable": net,
        "totalLoss": total_loss, "constructiveTotalLoss": ctl, "vehicleAgeMonths": months,
        "authorityLimit": limit, "secondApprovalRequired": net > limit,
        "ruleIds": ["MP-CLM-02", cap_rule, "MP-CLM-04"] + sorted({c["ruleId"] for c in comps}),
        "computedAt": iso_now(), "currency": "INR",
    }


def estimate_excess(policy: Rec, claim_type: str, estimated: int, rules: dict[str, Rec], cfg: Rec) -> int:
    return int(compute_settlement(policy, claim_type, max(0, estimated), 0, rules, cfg)["excess"])


def simulated_assessment(claim: Rec, policy: Rec, quotation: int | None) -> Rec:
    """The assessor's report. In production an independent assessor inspects the vehicle; here a deterministic stand-in, labelled as such:
    90% of the quotation (or of the estimate) rounded down to ₹500, the usual trim of a quotation to a fair repair cost."""
    base = quotation if quotation else int(claim.get("estimatedLoss") or 0)
    if claim["claimType"] == "theft":
        si = int(policy.get("sumInsured") or 0)
        amount = (min(base, si) if base else si) // 500 * 500
        notes = f"Vehicle not recovered. Assessed at market value against the sum insured of {inr(si)}."
    else:
        amount = int(base * 0.9) // 500 * 500
        src = f"the garage quotation of {inr(quotation)}" if quotation else f"the estimated loss of {inr(base)} (no quotation on file)"
        notes = f"Inspected against {src}. Labour and parts trimmed to a fair repair cost; damage consistent with the description."
    return {"assessorName": ASSESSOR, "assessedAmount": amount, "notes": notes, "quotationAmount": quotation, "salvage": 0,
            "source": "simulated_assessor", "reportRef": f"MAL/{claim['id'][-5:]}", "at": iso_now(), "edited": False}


# ---------------------------------------------------------------------------
# Duplicate and anomaly signals (patterns for a person to look at, never conclusions about a person)
# ---------------------------------------------------------------------------

def signals_for(claim: Rec, policy: Rec, claims: list[Rec]) -> tuple[bool, list[Rec]]:
    inc = _d(claim.get("incidentDate"))
    others = [c for c in claims if c["id"] != claim["id"] and c.get("policyId") == policy["id"] and c.get("status") != "repudiated"]
    dup = next((c for c in others if inc and _d(c.get("incidentDate")) and abs((_d(c["incidentDate"]) - inc).days) <= 7), None)  # type: ignore[operator]
    sig: list[Rec] = []
    if dup:
        sig.append({"code": "duplicate", "level": "amber", "label": "Possible duplicate", "detail": f"{dup['id']} on the same policy has an incident within 7 days ({dup['incidentDate']}).",
                    "innocent": "Two genuine incidents close together, or the same incident reported twice by mistake."})
    start = _d(policy.get("activatedAt")) or _d(policy.get("periodFrom"))
    if inc and start and 0 <= (inc - start).days <= 30:
        sig.append({"code": "early_claim", "level": "amber", "label": "Early in the policy", "detail": f"The incident is {(inc - start).days} days after cover began.",
                    "innocent": "Accidents happen at any time; new cars and new drivers are often insured just before a first incident."})
    si = int(policy.get("sumInsured") or 0)
    if si and int(claim.get("estimatedLoss") or 0) > 0.8 * si:
        sig.append({"code": "near_total_loss", "level": "amber", "label": "Close to a total loss", "detail": f"The estimate is over 80% of the sum insured ({inr(si)}).",
                    "innocent": "Serious accidents and thefts genuinely are total losses."})
    year_ago = date.today() - timedelta(days=365)
    recent = [c for c in others if (_d(c.get("incidentDate")) or date.min) >= year_ago]
    if len(recent) >= 2:
        sig.append({"code": "frequency", "level": "amber", "label": "Frequent claims", "detail": f"{len(recent)} other claims on this policy in the last 12 months.",
                    "innocent": "A bad year, or a high-mileage vehicle."})
    return bool(dup), sig


# ---------------------------------------------------------------------------
# Visibility and views
# ---------------------------------------------------------------------------

def assert_can_see(user: Rec, claim: Rec) -> None:
    if not can_see(user, claim):
        raise Forbidden("You cannot see that claim.")


async def scoped_claim(user: Rec, claim_id: str) -> Rec:
    claim = next((c for c in await get_store().read("claims") if c["id"] == claim_id), None)
    if not claim:
        raise NotFound("CLAIM_NOT_FOUND", f"No claim {claim_id}")
    assert_can_see(user, claim)
    return claim


def _sla(claim: Rec, cfg: Rec) -> Rec:
    s = dict(claim.get("sla") or {})
    target = int(s.get("targetHours") or (cfg.get("sla") or {}).get("claimAssessmentHours", 72))
    started = s.get("startedAt") or claim.get("intimatedAt")
    try:
        from datetime import datetime, timezone
        t0 = datetime.fromisoformat(str(started).replace("Z", "+00:00"))
        due = t0 + timedelta(hours=target)
        remaining = (due - datetime.now(timezone.utc)).total_seconds() / 3600
    except (TypeError, ValueError):
        return {"targetHours": target, "remainingHours": None, "breached": False, "dueAt": None}
    done = claim["status"] in ("lodged", "awaiting_checker", "approved", "settled", "repudiated")
    return {"targetHours": target, "dueAt": due.isoformat().replace("+00:00", "Z"), "remainingHours": round(remaining, 1),
            "breached": (not done) and remaining < 0, "stopped": done}


def gate_view(user: Rec, claim: Rec, users: dict[str, Rec], cfg: Rec) -> Rec:
    """Gate 8 in the shape the shared HITL gate component reads."""
    g = claim.get("gate8") or {}
    status = claim["status"]
    is_open = status in ("lodged", "awaiting_checker")
    phase = "checker" if status == "awaiting_checker" else "maker"
    maker, checker = g.get("maker"), g.get("checker")
    same = bool(maker and maker.get("by") == user["id"])
    can_decide = is_open and (is_underwriter(user) or is_admin(user)) and not is_customer(user) and (
        phase == "maker" or not same or bool((cfg.get("demo") or {}).get("allowSameUserChecker", True)))
    gstatus = ("approved" if status in ("approved", "settled") else "rejected" if status == "repudiated" else
               "awaiting_checker" if status == "awaiting_checker" else "pending")
    blockers = []
    if is_open and not (claim.get("settlement") or {}).get("netPayable") and (claim.get("settlement") or {}).get("netPayable") != 0:
        blockers.append("There is no settlement figure yet. Run the assessment first.")
    s = claim.get("settlement") or {}
    return {
        "stage": 8, "name": "Claim approval", "subtitle": "APA approves the settlement or repudiates the claim", "actor": "underwriter",
        "status": gstatus, "by": g.get("by"), "byName": users.get(g.get("by") or "", {}).get("displayName"), "at": g.get("at"), "comment": g.get("comment"),
        "modifications": g.get("modifications", []), "requestedItems": [], "history": g.get("history", []), "open": is_open, "canDecide": can_decide,
        "blockers": blockers, "canReopen": False, "phase": phase,
        "makerChecker": {"required": bool(s.get("secondApprovalRequired")), "reasons": ([f"The net payable is above the {inr(int(s.get('authorityLimit') or 250000))} authority limit (MP-CLM-04)"]
                                                                                        if s.get("secondApprovalRequired") else []),
                         "maker": maker, "checker": checker, "makerName": users.get((maker or {}).get("by") or "", {}).get("displayName"),
                         "checkerName": users.get((checker or {}).get("by") or "", {}).get("displayName")} if s.get("secondApprovalRequired") or maker else None,
    }


def claim_view(user: Rec, claim: Rec, *, policy: Rec | None, customer: Rec | None, docs: list[Rec], users: dict[str, Rec], cfg: Rec,
               payment: Rec | None = None) -> Rec:
    pol = policy or {}
    s = claim.get("settlement") or {}
    out: Rec = {
        "id": claim["id"], "policyId": claim["policyId"], "status": claim["status"], "claimType": claim["claimType"],
        "claimTypeLabel": CLAIM_TYPES.get(claim["claimType"], claim["claimType"]), "incidentDate": claim.get("incidentDate"),
        "incidentTime": claim.get("incidentTime"), "incidentLocation": claim.get("incidentLocation"), "description": claim.get("description"),
        "estimatedLoss": claim.get("estimatedLoss"), "intimatedAt": claim.get("intimatedAt"), "customerName": (customer or {}).get("fullName"),
        "step": case_state.claim_customer_step(claim["status"]), "steps": case_state.CLAIM_CUSTOMER_STEPS,
        "statusLabel": case_state.CLAIM_STATES.get(claim["status"], {}).get("label", claim["status"]),
        "policy": {"id": pol.get("id"), "subject": subject_label(pol) if pol else None, "coverType": pol.get("coverType"), "sumInsured": pol.get("sumInsured"),
                   "periodFrom": pol.get("periodFrom"), "periodTo": pol.get("periodTo"), "status": pol.get("status"), "extrasLabels": pol.get("extrasLabels") or []},
        "requiredDocuments": claim.get("requiredDocuments", []), "requestedItems": claim.get("requestedItems", []),
        "requestComment": claim.get("requestComment"),
        "documents": [{"id": d["id"], "filename": d["originalFilename"], "key": d.get("checklistKey"), "uploadedAt": d.get("uploadedAt"),
                       "mimeType": d.get("mimeType"), "label": DOC_LABEL.get(d.get("checklistKey") or "", "Document")} for d in docs],
        "policyValidation": claim.get("policyValidation") or {},
        "settlement": None, "repudiation": claim.get("repudiation"), "timeline": claim.get("timeline", []), "coreRef": claim.get("coreRef"),
        "payment": ({k: payment.get(k) for k in ("id", "status", "amount", "receiptNo", "confirmedAt", "methodLabel", "requestId", "failureReason")}
                    if payment else None),
    }
    if s:
        out["settlement"] = {k: s.get(k) for k in ("assessedAmount", "excess", "salvage", "netPayable", "approvedAt", "expectedPaymentDate", "plainLanguage",
                                                     "excessComponents", "cap", "capLabel", "capped")}
    if is_customer(user) and not (is_admin(user) and user.get("actingAs", "admin") == "admin"):
        # The customer sees the figures only once APA has decided.
        if claim["status"] not in ("approved", "settled") and out["settlement"]:
            out["settlement"] = None
        out["timeline"] = [{"at": t["at"], "label": t["label"]} for t in out["timeline"]]
        return out
    out.update(
        assessment=claim.get("assessment"), validity=claim.get("validity"), documentReadings=claim.get("documentReadings", []),
        settlement=s or None, recommendation=claim.get("recommendation"), duplicateFlag=claim.get("duplicateFlag", False),
        fraudReferral=claim.get("fraudReferral", False), signals=claim.get("signals", []), sla=_sla(claim, cfg),
        gate=gate_view(user, claim, users, cfg), organisationId=claim.get("organisationId"), customerId=claim.get("customerId"),
        lastAssessRunId=claim.get("lastAssessRunId"), lastRegisterRunId=claim.get("lastRegisterRunId"),
    )
    return out


async def _context(claim: Rec) -> tuple[Rec | None, Rec | None, list[Rec], dict[str, Rec], Rec, Rec | None]:
    store = get_store()
    policy = next((p for p in await store.read("policies") if p["id"] == claim["policyId"]), None)
    customer = next((c for c in await store.read("customers") if c["id"] == claim["customerId"]), None)
    docs = [d for d in await store.read("documents") if d.get("claimId") == claim["id"] and not d.get("superseded")]
    docs.sort(key=lambda d: d.get("uploadedAt") or "")
    users = {u["id"]: u for u in await store.read("users")}
    payment = None
    pid = (claim.get("settlement") or {}).get("paymentId")
    if pid:
        payment = next((p for p in await store.read("payments") if p["id"] == pid), None)
    return policy, customer, docs, users, await store.read("config"), payment


async def get_claim(user: Rec, claim_id: str) -> Rec:
    claim = await scoped_claim(user, claim_id)
    policy, customer, docs, users, cfg, payment = await _context(claim)
    return claim_view(user, claim, policy=policy, customer=customer, docs=docs, users=users, cfg=cfg, payment=payment)


async def list_claims(user: Rec, status: str | None = None) -> list[Rec]:
    store = get_store()
    pols = {p["id"]: p for p in await store.read("policies")}
    custs = {c["id"]: c for c in await store.read("customers")}
    cfg = await store.read("config")
    out = []
    for c in await store.read("claims"):
        if not can_see(user, c) or (status and c["status"] != status):
            continue
        pol = pols.get(c["policyId"]) or {}
        s = c.get("settlement") or {}
        row = {"id": c["id"], "policyId": c["policyId"], "subject": subject_label(pol) if pol else None, "customerName": custs.get(c["customerId"], {}).get("fullName"),
               "incidentDate": c.get("incidentDate"), "claimType": c["claimType"], "claimTypeLabel": CLAIM_TYPES.get(c["claimType"], c["claimType"]),
               "estimatedLoss": c.get("estimatedLoss"), "status": c["status"], "netPayable": s.get("netPayable"), "intimatedAt": c.get("intimatedAt"), "updatedAt": c.get("updatedAt") or c.get("intimatedAt"),
               "step": case_state.claim_customer_step(c["status"])}
        if not is_customer(user):
            row.update(sla=_sla(c, cfg), duplicateFlag=c.get("duplicateFlag", False), fraudReferral=c.get("fraudReferral", False))
        out.append(row)
    # Latest activity first, so a claim that just moved is on top.
    out.sort(key=lambda r: r.get("updatedAt") or r.get("intimatedAt") or "", reverse=True)
    return out


# ---------------------------------------------------------------------------
# Intimation
# ---------------------------------------------------------------------------

async def precheck(user: Rec, policy_id: str, incident_date: str | None, claim_type: str, estimated: int) -> Rec:
    store = get_store()
    policy = next((p for p in await store.read("policies") if p["id"] == policy_id), None)
    if not policy or not can_see(user, policy):
        raise NotFound("POLICY_NOT_FOUND", f"No policy {policy_id}")
    if product_of(policy) == LIFE:
        raise ApiError("LIFE_CLAIM", "Life claims go to APA's life claims desk. Motor claims are filed here.", 422)
    if claim_type not in CLAIM_TYPES:
        raise ApiError("BAD_CLAIM_TYPE", "Choose accident, theft, glass or third party.", 422)
    rules, cfg = await rules_by_id(), await store.read("config")
    v = validate_policy(policy, incident_date, claim_type)
    ex = estimate_excess(policy, claim_type, int(estimated or 0), rules, cfg)
    v["excessApplicable"] = ex
    v["checks"].append({"key": "excess", "label": "Excess", "ok": True, "ruleId": "MP-EXC-01" if claim_type != "theft" else "MP-EXC-02",
                        "detail": f"About {inr(ex)} on this estimate; worked out exactly on the assessed amount." if ex else "No excess applies to this type of claim."})
    v["checklist"] = checklist_for(claim_type, cfg, rules)
    return v


async def intimate(user: Rec, body: Rec) -> Rec:
    """File the claim. WF-07 then registers it, checks the documents and the signals, and routes it."""
    if not (is_customer(user) or is_broker(user)):
        raise Forbidden("Only the policyholder or their broker can file a claim.")
    for k in ("policyId", "incidentDate", "claimType", "description", "incidentLocation"):
        if not str(body.get(k) or "").strip():
            raise ApiError("FIELD_REQUIRED", f"Please fill in {'the ' + k.replace('incident', 'incident ').lower()}.", 422)
    if len(str(body["description"]).strip()) < 10:
        raise ApiError("DESCRIPTION_SHORT", "Describe what happened in a sentence or two.", 422)
    estimated = int(body.get("estimatedLoss") or 0)
    if estimated <= 0 and body["claimType"] != "third_party":
        raise ApiError("ESTIMATE_REQUIRED", "Give a rough estimate of the cost.", 422)
    v = await precheck(user, body["policyId"], body["incidentDate"], body["claimType"], estimated)
    store = get_store()
    now = iso_now()
    persona = actor_role(user)
    async with store.transaction(["claims", "policies", "counters", "audit"]) as tx:
        policy = tx.get("policies", body["policyId"])
        cid = next_ref(tx, "claim")
        cfg = await store.read("config")
        claim: Rec = {
            "id": cid, "policyId": policy["id"], "customerId": policy["customerId"], "organisationId": policy["organisationId"], "product": product_of(policy),
            "intimatedBy": user["id"], "intimatedByRole": persona, "intimatedAt": now, "incidentDate": str(body["incidentDate"])[:10],
            "incidentTime": str(body.get("incidentTime") or "")[:5] or None, "incidentLocation": str(body["incidentLocation"]).strip()[:200],
            "description": str(body["description"]).strip()[:2000], "estimatedLoss": estimated, "claimType": body["claimType"], "status": "intimated",
            "documentIds": [], "requiredDocuments": v["checklist"], "requestedItems": [], "requestComment": None,
            "policyValidation": {k: v[k] for k in ("policyActive", "incidentInPeriod", "coverIncludesClaimType", "excessApplicable", "checks")},
            "assessment": None, "settlement": None, "validity": None, "documentReadings": [], "recommendation": None, "gate8": None, "repudiation": None,
            "duplicateFlag": False, "fraudReferral": False, "signals": [],
            "sla": {"startedAt": now, "targetHours": int((cfg.get("sla") or {}).get("claimAssessmentHours", 72)), "breached": False},
            "timeline": [{"at": now, "actor": user["id"], "actorRole": persona, "event": "claim_intimated",
                          "label": f"Claim filed by {'the policyholder' if persona == 'customer' else 'the broker'}", "meta": {}}],
            "createdAt": now, "updatedAt": now,
        }
        tx.insert("claims", claim, action="claim.intimated", summary=f"{cid} filed against {policy['id']}")
        tx.write_audit(action="claim.intimated", entity_type="claim", entity_id=cid, summary=f"{CLAIM_TYPES[claim['claimType']]} · {inr(estimated)}",
                       before={}, after={"status": "intimated", "policyId": policy["id"]})
    if body.get("registerNow", True) is False:
        return {"claimId": cid, "requestId": None, "steps": []}
    return await register(user, cid)


async def register(user: Rec, claim_id: str) -> Rec:
    """Start WF-07 for a filed claim (the wizard files first, uploads the documents, then registers)."""
    from app.workflows import runner

    claim = await scoped_claim(user, claim_id)
    if claim["status"] != "intimated":
        raise ApiError("ALREADY_REGISTERED", "This claim has already been registered.", 409)
    run = await runner.start("WF-07", entity_type="claim", entity_id=claim_id, payload={"claimId": claim_id}, user_id=user["id"],
                             idempotency_key=f"{claim_id}:register")
    async with get_store().transaction(["claims"]) as tx:
        tx.update("claims", claim_id, {"lastRegisterRunId": run["id"]})
    return {"claimId": claim_id, "requestId": run["id"], "steps": [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in run["steps"]]}


def actor_role(user: Rec) -> str:
    """customer for the policyholder (and the admin acting as one); broker otherwise."""
    return "customer" if is_customer(user) and not is_broker(user) else "broker"


def broker_ids(users: list[Rec], org_id: str) -> list[str]:
    return [u["id"] for u in users if "broker_admin" in u.get("roles", []) and "system_admin" not in u.get("roles", []) and u.get("organisationId") == org_id
            and u.get("active", True)]


def uw_ids(users: list[Rec]) -> list[str]:
    return [u["id"] for u in users if "underwriter" in u.get("roles", []) and "system_admin" not in u.get("roles", []) and u.get("active", True)]


def refresh_checklist(claim: Rec, docs: list[Rec]) -> list[Rec]:
    have = {}
    for d in docs:
        if d.get("checklistKey"):
            have.setdefault(d["checklistKey"], d["id"])
    out = []
    for item in claim.get("requiredDocuments", []):
        did = have.get(item["key"])
        out.append({**item, "documentId": did, "status": "present" if did else ("missing" if item.get("required") else "optional")})
    return out


def missing_required(checklist: list[Rec]) -> list[Rec]:
    return [c for c in checklist if c.get("required") and c.get("status") != "present"]


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

async def add_documents(user: Rec, claim_id: str, saved: list[Rec], key: str | None) -> Rec:
    store = get_store()
    async with store.transaction(["claims", "documents", "customers", "users", "notifications", "audit"]) as tx:
        claim = tx.get("claims", claim_id)
        assert_can_see(user, claim)
        if claim["status"] not in UPLOADABLE:
            raise ApiError("UPLOAD_CLOSED", "Documents can't be added to this claim any more.", 409)
        keys = {c["key"] for c in claim.get("requiredDocuments", [])}
        for d in saved:
            d["checklistKey"] = key if key in keys else None
            d["classifiedAs"] = key
            tx.insert("documents", d, action="document.upload", summary=f"{d['originalFilename']} added to {claim_id}")
        docs = [x for x in tx.read("documents") if x.get("claimId") == claim_id and not x.get("superseded")]
        checklist = refresh_checklist(claim, docs)
        patch = {"documentIds": [*claim.get("documentIds", []), *[d["id"] for d in saved]], "requiredDocuments": checklist}
        label = f"{len(saved)} document(s) added" + (f": {DOC_LABEL.get(key or '', key)}" if key else "")
        role = actor_role(user)
        if claim["status"] == "awaiting_documents" and not missing_required(checklist):
            case_state.claim_transition(tx, claim_id, "under_assessment", actor_user_id=user["id"], actor_role=role, event="documents_complete",
                                        label=f"{label}. Every required document is in; ready for assessment",
                                        patch={**patch, "requestedItems": [], "requestComment": None})
            customer = tx.try_get("customers", claim["customerId"]) or {}
            notification_service.notify(tx, "claim_documents_supplied", customer=None, broker_user_ids=broker_ids(tx.read("users"), claim["organisationId"]),
                                        href_customer=None, href_broker=f"/broker/claims/{claim_id}", related=("claim", claim_id), claim=claim_id,
                                        customer_name=customer.get("fullName", "The customer"))
        else:
            case_state.claim_timeline(tx, claim_id, actor_user_id=user["id"], actor_role=role, event="documents_added", label=label, patch=patch)
    return await get_claim(user, claim_id)


async def request_documents(user: Rec, claim_id: str, items: list[str], message: str | None) -> Rec:
    if not is_broker(user):
        raise Forbidden("The broker asks the customer for documents.")
    store = get_store()
    async with store.transaction(["claims", "customers", "notifications", "audit"]) as tx:
        claim = tx.get("claims", claim_id)
        assert_can_see(user, claim)
        if claim["status"] not in ("registered", "under_assessment", "awaiting_documents"):
            raise ApiError("NOT_NOW", "Documents can be requested while the claim is being checked or assessed.", 409)
        known = {c["key"]: c for c in claim.get("requiredDocuments", [])}
        if not items:
            raise ApiError("ITEMS_REQUIRED", "Pick at least one document to ask for.", 422)
        bad = [i for i in items if i not in known]
        if bad:
            raise ApiError("BAD_ITEM", f"Not on this claim's checklist: {', '.join(bad)}.", 422)
        labels = [known[i]["label"] for i in items]
        checklist = [{**c, "required": True if c["key"] in items else c.get("required"), "status": c["status"] if c["status"] == "present" and c["key"] not in items else
                      ("missing" if c["key"] in items else c["status"])} for c in claim["requiredDocuments"]]
        patch = {"requestedItems": items, "requestComment": (message or "").strip() or None, "requiredDocuments": checklist}
        label = "Requested from the customer: " + ", ".join(labels)
        if claim["status"] == "awaiting_documents":
            case_state.claim_timeline(tx, claim_id, actor_user_id=user["id"], actor_role="broker", event="documents_requested", label=label, patch=patch,
                                      meta={"items": items})
        else:
            case_state.claim_transition(tx, claim_id, "awaiting_documents", actor_user_id=user["id"], actor_role="broker", event="documents_requested", label=label,
                                        meta={"items": items}, patch=patch)
        customer = tx.try_get("customers", claim["customerId"])
        notification_service.notify(tx, "claim_documents_requested", customer=customer, broker_user_ids=[], href_customer=f"/customer/claims/{claim_id}",
                                    href_broker=None, related=("claim", claim_id), claim=claim_id, items=", ".join(labels),
                                    message=(" " + patch["requestComment"]) if patch["requestComment"] else "")
    return await get_claim(user, claim_id)


# ---------------------------------------------------------------------------
# Assessment edits, lodging, gate 8
# ---------------------------------------------------------------------------

async def recompute(tx: Tx, claim: Rec, *, assessed: int | None = None, salvage: int | None = None, excess_override: int | None = None,
                    keep_override: bool = True) -> Rec:
    policy = tx.get("policies", claim["policyId"])
    rules, cfg = await rules_by_id(), await get_store().read("config")
    s = claim.get("settlement") or {}
    a = claim.get("assessment") or {}
    assessed = int(assessed if assessed is not None else s.get("assessedAmount") or a.get("assessedAmount") or 0)
    salvage = int(salvage if salvage is not None else s.get("salvage") or a.get("salvage") or 0)
    if excess_override is None and keep_override and s.get("excessOverridden"):
        excess_override = int(s.get("excess") or 0)
    new = compute_settlement(policy, claim["claimType"], assessed, salvage, rules, cfg, excess_override, incident_date=claim.get("incidentDate"))
    keep = {k: s.get(k) for k in ("verification", "plainLanguage", "approvedBy", "approvedAt", "expectedPaymentDate", "paymentId") if s.get(k) is not None}
    if s and (s.get("assessedAmount"), s.get("salvage"), s.get("excess")) != (new["assessedAmount"], new["salvage"], new["excess"]) and keep.get("verification"):
        keep["verification"] = {**keep["verification"], "status": "stale",
                                "summary": "The figures were changed after the independent check. The engine's figures stand; run the assessment again to re-check."}
        keep.pop("plainLanguage", None)
    return {**new, **keep}


async def edit_assessment(user: Rec, claim_id: str, patch_in: Rec) -> Rec:
    """The broker edits the assessor's name, the assessed amount, the notes and the salvage before lodging; the settlement is recomputed."""
    if not is_broker(user):
        raise Forbidden("The broker edits the assessment.")
    store = get_store()
    async with store.transaction(["claims", "policies", "audit"]) as tx:
        claim = tx.get("claims", claim_id)
        assert_can_see(user, claim)
        if claim["status"] != "under_assessment" or not claim.get("assessment"):
            raise ApiError("NOT_EDITABLE", "The assessment can be edited after it has run and before the claim is lodged.", 409)
        a = dict(claim["assessment"])
        before = {k: a.get(k) for k in ("assessorName", "assessedAmount", "notes", "salvage")}
        for k in ("assessorName", "notes"):
            if k in patch_in and patch_in[k] is not None:
                a[k] = str(patch_in[k]).strip()[:1000]
        for k in ("assessedAmount", "salvage"):
            if k in patch_in and patch_in[k] is not None:
                v = int(patch_in[k])
                if v < 0:
                    raise ApiError("BAD_AMOUNT", "Amounts cannot be negative.", 422)
                a[k] = v
        if a["assessedAmount"] <= 0:
            raise ApiError("BAD_AMOUNT", "The assessed amount must be above zero.", 422)
        a["edited"] = True
        claim_now = {**claim, "assessment": a}
        settlement = await recompute(tx, claim_now, assessed=a["assessedAmount"], salvage=int(a.get("salvage") or 0))
        case_state.claim_timeline(tx, claim_id, actor_user_id=user["id"], actor_role="broker", event="assessment_edited",
                                  label=f"Assessment edited: {inr(a['assessedAmount'])} assessed, net payable {inr(settlement['netPayable'])}",
                                  patch={"assessment": a, "settlement": settlement})
        tx.write_audit(action="claim.assessment_edited", entity_type="claim", entity_id=claim_id, summary="Assessment edited", before=before,
                       after={k: a.get(k) for k in before})
    return await get_claim(user, claim_id)


async def lodge(user: Rec, claim_id: str, recommendation: str, comment: str | None) -> Rec:
    """The broker hands the claim file and its recommendation to APA (gate 8 opens on the insurer's side)."""
    if not is_broker(user):
        raise Forbidden("The broker lodges the claim with APA.")
    if recommendation not in ("settle", "repudiate"):
        raise ApiError("BAD_RECOMMENDATION", "Recommend settling or repudiating.", 422)
    if recommendation == "repudiate" and not (comment or "").strip():
        raise ApiError("COMMENT_REQUIRED", "Say why you recommend repudiation.", 422)
    store = get_store()
    async with store.transaction(["claims", "customers", "users", "notifications", "audit"]) as tx:
        claim = tx.get("claims", claim_id)
        assert_can_see(user, claim)
        if claim["status"] != "under_assessment":
            raise ApiError("NOT_READY", "A claim is lodged once it has been assessed.", 409)
        if not claim.get("settlement"):
            raise ApiError("NOT_ASSESSED", "Run the assessment before lodging the claim.", 409)
        now = iso_now()
        rec = {"by": user["id"], "at": now, "recommendation": recommendation, "comment": (comment or "").strip() or None}
        g = {"status": "pending", "by": None, "at": None, "comment": None, "modifications": (claim.get("gate8") or {}).get("modifications", []),
             "history": (claim.get("gate8") or {}).get("history", []), "maker": None, "checker": None}
        net = claim["settlement"]["netPayable"]
        case_state.claim_transition(tx, claim_id, "lodged", actor_user_id=user["id"], actor_role="broker", event="claim_lodged",
                                    label=f"Lodged with APA: the broker recommends {'settling at ' + inr(net) if recommendation == 'settle' else 'repudiation'}",
                                    meta={"recommendation": recommendation}, patch={"recommendation": rec, "gate8": g})
        customer = tx.try_get("customers", claim["customerId"]) or {}
        notification_service.notify(tx, "claim_lodged", customer=None, broker_user_ids=uw_ids(tx.read("users")), href_customer=None,
                                    href_broker=f"/underwriter/claims/{claim_id}", related=("claim", claim_id), claim=claim_id,
                                    customer_name=customer.get("fullName", ""), amount=f"{inr(net)}",
                                    recommendation="settlement" if recommendation == "settle" else "repudiation")
    return await get_claim(user, claim_id)


async def decide(user: Rec, claim_id: str, decision: str, comment: str | None) -> Rec:
    """Gate 8. Approve (with the second approval above the authority limit) or repudiate with a documented reason (MP-CLM-06)."""
    if not (is_underwriter(user) or is_admin(user)) or is_customer(user):
        raise Forbidden("Claim approval is APA's decision.")
    if decision not in ("approve", "reject"):
        raise ApiError("BAD_DECISION", "Approve or reject.", 422)
    comment = (comment or "").strip() or None
    if decision == "reject" and not comment:
        raise ApiError("COMMENT_REQUIRED", "A repudiation needs a documented reason. It is sent to the policyholder in writing (MP-CLM-06).", 422)
    store = get_store()
    cfg = await store.read("config")
    async with store.transaction(["claims", "policies", "customers", "users", "notifications", "audit"]) as tx:
        claim = tx.get("claims", claim_id)
        assert_can_see(user, claim)
        status = claim["status"]
        if status not in ("lodged", "awaiting_checker"):
            raise ApiError("GATE_NOT_OPEN", "This claim is not waiting for APA's decision.", 409)
        s = dict(claim.get("settlement") or {})
        if decision == "approve" and "netPayable" not in s:
            raise ApiError("NOT_ASSESSED", "There is no settlement figure to approve.", 409)
        now = iso_now()
        g = dict(claim.get("gate8") or {})
        users = tx.read("users")
        customer = tx.try_get("customers", claim["customerId"])
        role = user.get("actingAs") or "underwriter"
        entry = {"by": user["id"], "at": now, "decision": decision, "comment": comment}
        base = dict(claim=claim_id, customer_name=(customer or {}).get("fullName", ""))
        if status == "awaiting_checker":
            maker = g.get("maker") or {}
            same = maker.get("by") == user["id"]
            if same and not (cfg.get("demo") or {}).get("allowSameUserChecker", True):
                raise ApiError("SAME_CHECKER", "The second approval must be given by a different person.", 409)
            g["checker"] = {**entry, "sameAsMaker": same}
            if decision == "reject":
                g.update(status="pending", history=[*g.get("history", []), {"status": "returned_by_checker", "by": user["id"], "at": now, "comment": comment}])
                case_state.claim_transition(tx, claim_id, "lodged", actor_user_id=user["id"], actor_role=role, event="checker_returned",
                                            label=f"Second approval withheld: {comment}", patch={"gate8": {**g, "maker": None, "checker": None}})
                notification_service.notify(tx, "claim_checker_returned", customer=None, broker_user_ids=[maker.get("by")] if maker.get("by") else uw_ids(users),
                                            href_customer=None, href_broker=f"/underwriter/claims/{claim_id}", related=("claim", claim_id), comment=comment or "", **base)
                return {"claimId": claim_id}
            return _approve(tx, claim, s, g, user, role, now, comment, customer, users, base, checker=True)
        g["maker"] = entry
        if decision == "reject":
            g.update(status="rejected", by=user["id"], at=now, comment=comment)
            case_state.claim_transition(tx, claim_id, "repudiated", actor_user_id=user["id"], actor_role=role, event="claim_repudiated",
                                        label=f"Repudiated by APA: {comment}", meta={"ruleId": "MP-CLM-06"},
                                        patch={"gate8": g, "repudiation": {"reason": comment, "by": user["id"], "at": now, "ruleId": "MP-CLM-06"}})
            notification_service.notify(tx, "claim_repudiated", customer=customer, broker_user_ids=broker_ids(users, claim["organisationId"]),
                                        href_customer=f"/customer/claims/{claim_id}", href_broker=f"/broker/claims/{claim_id}", related=("claim", claim_id),
                                        reason=comment or "", **base)
            return {"claimId": claim_id}
        if s.get("secondApprovalRequired"):
            g.update(status="awaiting_checker")
            case_state.claim_transition(tx, claim_id, "awaiting_checker", actor_user_id=user["id"], actor_role=role, event="maker_approved",
                                        label=f"Approved by the first approver; {inr(s['netPayable'])} is above the {inr(s['authorityLimit'])} authority limit, so a second approval is needed (MP-CLM-04)",
                                        patch={"gate8": g})
            checkers = [u["id"] for u in users if ("underwriter" in u.get("roles", []) or "system_admin" in u.get("roles", [])) and u["id"] != user["id"]]
            notification_service.notify(tx, "claim_checker", customer=None, broker_user_ids=checkers, href_customer=None, href_broker=f"/underwriter/claims/{claim_id}",
                                        related=("claim", claim_id), amount=f"{inr(s['netPayable'])}", **base)
            return {"claimId": claim_id}
        return _approve(tx, claim, s, g, user, role, now, comment, customer, users, base, checker=False)


def _approve(tx: Tx, claim: Rec, s: Rec, g: Rec, user: Rec, role: str, now: str, comment: str | None, customer: Rec | None, users: list[Rec],
             base: Rec, *, checker: bool) -> Rec:
    expected = (date.today() + timedelta(days=PAYMENT_DAYS)).isoformat()
    s.update(approvedBy=user["id"], approvedAt=now, expectedPaymentDate=expected)
    g.update(status="approved", by=user["id"], at=now, comment=comment)
    case_state.claim_transition(tx, claim["id"], "approved", actor_user_id=user["id"], actor_role=role, event="claim_approved",
                                label=f"Settlement of {inr(s['netPayable'])} approved by APA" + (" (second approval)" if checker else ""),
                                meta={"netPayable": s["netPayable"]}, patch={"gate8": g, "settlement": s})
    notification_service.notify(tx, "claim_approved", customer=customer, broker_user_ids=broker_ids(users, claim["organisationId"]),
                                href_customer=f"/customer/claims/{claim['id']}", href_broker=f"/broker/claims/{claim['id']}", related=("claim", claim["id"]),
                                assessed=f"{inr(s['assessedAmount'])}", excess=f"{inr(s['excess'])}", net=f"{inr(s['netPayable'])}",
                                due=f"{date.fromisoformat(expected):%d %b %Y}", **base)
    return {"claimId": claim["id"]}


async def modify_settlement(user: Rec, claim_id: str, changes: list[Rec]) -> Rec:
    """Gate 8, Modify: adjust the assessed amount, the excess or the salvage. Each change needs a reason and is recorded on the gate."""
    if not (is_underwriter(user) or is_admin(user)) or is_customer(user):
        raise Forbidden("Only APA adjusts the settlement at gate 8.")
    store = get_store()
    async with store.transaction(["claims", "policies", "audit"]) as tx:
        claim = tx.get("claims", claim_id)
        assert_can_see(user, claim)
        if claim["status"] not in ("lodged", "awaiting_checker"):
            raise ApiError("GATE_NOT_OPEN", "The settlement can be adjusted while the claim is with APA for approval.", 409)
        s = claim.get("settlement") or {}
        vals: Rec = {}
        mods = []
        now = iso_now()
        for c in changes:
            path, reason = str(c.get("path") or ""), str(c.get("reason") or "").strip()
            if path not in ("assessedAmount", "excess", "salvage"):
                raise ApiError("BAD_CHANGE", "You can change the assessed amount, the excess or the salvage.", 422)
            if not reason:
                raise ApiError("REASON_REQUIRED", "Every change needs a reason. It is recorded with the change.", 422)
            try:
                after = int(str(c.get("after")).replace(",", ""))
            except (TypeError, ValueError) as e:
                raise ApiError("BAD_AMOUNT", "Enter a whole number of shillings.", 422) from e
            if after < 0 or (path == "assessedAmount" and after == 0):
                raise ApiError("BAD_AMOUNT", "Enter an amount above zero.", 422)
            vals[path] = after
            mods.append({"path": path, "before": s.get(path), "after": after, "reason": reason, "by": user["id"], "at": now})
        if not mods:
            raise ApiError("NO_CHANGES", "Nothing to change.", 422)
        new = await recompute(tx, claim, assessed=vals.get("assessedAmount"), salvage=vals.get("salvage"), excess_override=vals.get("excess"))
        g = dict(claim.get("gate8") or {})
        g["modifications"] = [*g.get("modifications", []), *mods]
        patch: Rec = {"settlement": new, "gate8": g}
        label = "Settlement adjusted at gate 8: " + "; ".join(f"{m['path']} {m['before']} → {m['after']} ({m['reason']})" for m in mods)
        if claim["status"] == "awaiting_checker" and not new["secondApprovalRequired"]:
            case_state.claim_transition(tx, claim_id, "lodged", actor_user_id=user["id"], actor_role="underwriter", event="settlement_adjusted",
                                        label=label + ". Now within the authority limit, so back to a single approval", patch={**patch, "gate8": {**g, "maker": None, "status": "pending"}})
        else:
            case_state.claim_timeline(tx, claim_id, actor_user_id=user["id"], actor_role="underwriter", event="settlement_adjusted", label=label, patch=patch)
        tx.write_audit(action="gate.modify", entity_type="claim", entity_id=claim_id, summary=f"Gate 8: {len(mods)} change(s)", before={}, after={"changes": mods})
    return await get_claim(user, claim_id)


# ---------------------------------------------------------------------------
# Settlement payment (insurer -> broker -> customer), through WF-08
# ---------------------------------------------------------------------------

async def start_settlement(user: Rec, claim_id: str, method: str, method_detail: Rec) -> Rec:
    from app.services import payment_service
    from app.workflows import runner

    if not is_broker(user):
        raise Forbidden("The broker issues the settlement payment to the customer.")
    if method not in ("mpesa", "bank_transfer"):
        raise ApiError("BAD_METHOD", "Pay the settlement by M-PESA or bank transfer.", 422)
    store = get_store()
    async with store.transaction(["claims", "payments", "customers", "counters", "audit"]) as tx:
        claim = tx.get("claims", claim_id)
        assert_can_see(user, claim)
        if claim["status"] != "approved":
            raise ApiError("NOT_APPROVED", "Only an approved claim can be settled.", 409)
        s = claim.get("settlement") or {}
        flying = next((p for p in tx.read("payments") if p.get("claimId") == claim_id and p["status"] in payment_service.IN_FLIGHT), None)
        if flying:
            return {"paymentId": flying["id"], "requestId": flying.get("requestId"), "existing": True}
        attempt = 1 + len([p for p in tx.read("payments") if p.get("claimId") == claim_id and p["status"] == "failed"])
        customer = tx.try_get("customers", claim["customerId"]) or {}
        now = iso_now()
        pid = next_ref(tx, "payment")
        detail = payment_service.clean_method_detail(method, method_detail, [claim_id], "claim_settlement")
        rec: Rec = {
            "id": pid, "leg": "claim_settlement", "debitNoteId": None, "debitNoteIds": [], "policyId": claim["policyId"], "claimId": claim_id,
            "customerId": claim["customerId"], "organisationId": claim["organisationId"], "payerId": "APAG", "payerLabel": "ACMA Insurance General (via Savanna Brokers Ltd)",
            "payeeId": claim["customerId"], "payeeLabel": customer.get("fullName", claim["customerId"]), "amount": int(s["netPayable"]), "currency": "INR",
            "method": method, "methodDetail": detail, "status": "processing", "gatewayRef": None, "receiptNo": None, "initiatedAt": now, "confirmedAt": None,
            "initiatedBy": user["id"], "reconciliation": {"status": "not_applicable", "matchedAt": None, "exceptionReason": None}, "failureReason": None,
            "timeline": [{"at": now, "event": "initiated"}], "idempotencyKey": f"{claim_id}:claim_settlement:{attempt}", "attempt": attempt, "requestId": None,
            "createdAt": now, "updatedAt": now,
        }
        tx.insert("payments", rec, action="payment.initiated", summary=f"{pid}: claim settlement {inr(rec['amount'])} for {claim_id}")
    run = await runner.start("WF-08", entity_type="payment", entity_id=pid, payload={"paymentId": pid}, user_id=user["id"], idempotency_key=f"pay:{rec['idempotencyKey']}")
    async with store.transaction(["payments"]) as tx:
        tx.update("payments", pid, {"requestId": run["id"]})
    return {"paymentId": pid, "requestId": run["id"], "existing": False}


async def apply_settlement(tx: Tx, payment: Rec, receipt_no: str, actor_user_id: str | None) -> None:
    """Called inside WF-08's confirming transaction: the claim is settled and the customer gets the payment advice."""
    claim = tx.get("claims", payment["claimId"])
    if claim["status"] == "settled":
        return
    s = {**(claim.get("settlement") or {}), "paymentId": payment["id"], "paidAt": iso_now(), "receiptNo": receipt_no}
    case_state.claim_transition(tx, claim["id"], "settled", actor_user_id=actor_user_id, actor_role="system", event="claim_settled",
                                label=f"{inr(payment['amount'])} paid to the policyholder ({receipt_no})", meta={"paymentId": payment["id"]}, patch={"settlement": s})
    customer = tx.try_get("customers", claim["customerId"])
    notification_service.notify(tx, "claim_settled", customer=customer, broker_user_ids=broker_ids(tx.read("users"), claim["organisationId"]),
                                href_customer=f"/customer/claims/{claim['id']}", href_broker=f"/broker/claims/{claim['id']}", related=("claim", claim["id"]),
                                claim=claim["id"], amount=f"{inr(payment['amount'])}", receipt=receipt_no, customer_name=(customer or {}).get("fullName", ""))


async def claim_payment_rows(claim_id: str) -> list[Rec]:
    return [p for p in await get_store().read("payments") if p.get("claimId") == claim_id]

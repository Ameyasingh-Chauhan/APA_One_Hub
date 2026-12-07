"""Reports (docs/05 §9): the broker's and the insurer's dashboards, the parameterised reports and their export.

Every figure is counted from the JSON store as it is now: nothing is invented or smoothed. Where the data cannot support a
measure, the measure says what it is instead (extraction accuracy is the share of extracted fields nobody had to correct, with the
average confidence beside it). Each dashboard also returns the rows its charts are drawn from, so a click on a chart filters a
table that is the same data.
"""

from __future__ import annotations

import csv
import io
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.products import product_of, subject_label
from app.services import case_service, case_state
from app.services.scope import is_admin, is_broker, is_underwriter
from app.store.json_store import get_store
from app.money import inr

Rec = dict[str, Any]
WEEKS = 12

FUNNEL = [("intake", "Intake"), ("extracted", "Documents read"), ("underwriting", "With the insurer"), ("quoted", "Quoted"),
          ("issued", "Issued"), ("paid", "Paid")]
_EXTRACTED_NOT = {"draft", "submitted_to_broker", "extracting", "awaiting_customer_docs"}
_UW = {"underwriting_pool", "underwriting_review", "awaiting_checker", "quote_review", "awaiting_customer_quote", "pushing_to_core", "core_error",
       "generating_policy", "issuance_review", "payment_pending", "policy_active", "uw_rejected"}
_QUOTED = _UW - {"underwriting_pool", "underwriting_review", "awaiting_checker", "uw_rejected"}
_ISSUED = {"payment_pending", "policy_active"}
COVER_LABEL = {"comprehensive": "Comprehensive", "own_damage": "Standalone own damage", "third_party": "Third party only", "term": "Term life",
               "whole_life": "Whole life", "endowment": "Endowment", "education": "Education plan", "funeral": "Funeral cover"}
DOC_LABEL = {"logbook": "Registration certificate", "kra_pin": "KRA PIN certificate", "national_id": "National ID", "kyc_id": "KYC ID",
             "risk_note": "Risk note", "proposal_form": "Proposal form", "driving_licence": "Driving licence", "address_proof": "Address proof",
             "valuation": "Valuation report", "life_proposal": "Life proposal", "medical_report": "Medical report", "birth_certificate": "Birth certificate",
             "payslips": "Payslips", "bill_of_purchase": "Bill of purchase", "operating_permit": "Operating permit"}


def _dt(s: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")) if s else None
    except ValueError:
        return None


def _week(d: datetime | date | None) -> str | None:
    if d is None:
        return None
    dd = d.date() if isinstance(d, datetime) else d
    return (dd - timedelta(days=dd.weekday())).isoformat()


def week_starts(n: int = WEEKS, today: date | None = None) -> list[str]:
    t = today or date.today()
    monday = t - timedelta(days=t.weekday())
    return [(monday - timedelta(weeks=i)).isoformat() for i in range(n - 1, -1, -1)]


def _event_at(case: Rec, *events: str, to: tuple[str, ...] = ()) -> datetime | None:
    for t in case.get("timeline", []):
        if t.get("event") in events or (to and (t.get("meta") or {}).get("to") in to):
            return _dt(t["at"])
    return None


def stage_of(case: Rec) -> str:
    s = case["status"]
    if s in _ISSUED:
        return "paid" if s == "policy_active" else "issued"
    if s in _QUOTED:
        return "quoted"
    if s in _UW:
        return "underwriting"
    if s not in _EXTRACTED_NOT or case.get("extractionId"):
        return "extracted"
    return "intake"


def _reached(stage: str) -> set[str]:
    keys = [k for k, _ in FUNNEL]
    return set(keys[: keys.index(stage) + 1])


def _visible_cases(user: Rec, cases: list[Rec]) -> list[Rec]:
    if is_admin(user) and user.get("actingAs", "admin") in ("admin", "underwriter"):
        return cases
    if is_underwriter(user) and not is_broker(user):
        return [c for c in cases if c["status"] in _UW]
    return [c for c in cases if c.get("organisationId") == user.get("organisationId")]


def _visible_policies(user: Rec, policies: list[Rec]) -> list[Rec]:
    if is_admin(user) and user.get("actingAs", "admin") in ("admin", "underwriter"):
        return policies
    if is_underwriter(user) and not is_broker(user):
        return [p for p in policies if p["status"] != "pending_issue"]
    return [p for p in policies if p.get("organisationId") == user.get("organisationId") and p["status"] != "pending_issue"]


def _in_range(d: datetime | None, frm: str | None, to: str | None) -> bool:
    if d is None:
        return not (frm or to)
    day = d.date().isoformat()
    return (not frm or day >= frm) and (not to or day <= to)


async def _base(user: Rec, frm: str | None, to: str | None, product: str | None) -> Rec:
    store = get_store()
    customers = {c["id"]: c for c in await store.read("customers")}
    cases = [c for c in _visible_cases(user, await store.read("cases"))
             if _in_range(_dt(c["createdAt"]), frm, to) and (not product or product_of(c) == product)]
    pols = [p for p in _visible_policies(user, await store.read("policies"))
            if _in_range(_dt(p.get("issuedAt") or p.get("createdAt")), frm, to) and (not product or product_of(p) == product)]
    return {"customers": customers, "cases": cases, "policies": pols, "extractions": await store.read("extractions"),
            "claims": await store.read("claims"), "notes": await store.read("debit_notes"), "payments": await store.read("payments")}


def case_row(c: Rec, customers: dict[str, Rec]) -> Rec:
    created = _dt(c["createdAt"])
    quoted = _event_at(c, "quote_sent", to=("awaiting_customer_quote",))
    issued = _event_at(c, "policy_issued", to=("payment_pending",))
    sla = case_service.sla_info(c)
    cover = (c.get("requestedCover") or {}).get("type") or (c.get("life") or {}).get("planType")
    sent_back = any(t.get("event") == "documents_requested" or (t.get("meta") or {}).get("to") == "awaiting_customer_docs" for t in c.get("timeline", []))
    return {"id": c["id"], "customerName": customers.get(c["customerId"], {}).get("fullName"), "product": product_of(c), "subject": subject_label(c),
            "cover": cover, "coverLabel": COVER_LABEL.get(cover or "", (cover or "—").replace("_", " ").capitalize()), "businessType": c["businessType"],
            "status": c["status"], "statusLabel": case_state.STATES.get(c["status"], {}).get("label", c["status"]), "stage": stage_of(c),
            "stageLabel": dict(FUNNEL)[stage_of(c)], "week": _week(created), "createdAt": c["createdAt"],
            "quoteHours": round((quoted - created).total_seconds() / 3600, 1) if quoted and created else None,
            "issueHours": round((issued - created).total_seconds() / 3600, 1) if issued and created else None,
            "sla": sla["state"], "firstTimeComplete": not sent_back, "channel": c.get("channel")}


def _pct(a: float, b: float) -> float | None:
    return round(a / b, 4) if b else None


def _median(xs: list[float]) -> float | None:
    s = sorted(xs)
    if not s:
        return None
    m = len(s) // 2
    return round(s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2, 1)


# ---------------------------------------------------------------------------
# The broker's dashboard (also the admin's)
# ---------------------------------------------------------------------------

async def dashboard(user: Rec, frm: str | None = None, to: str | None = None, product: str | None = None) -> Rec:
    b = await _base(user, frm, to, product)
    rows = [case_row(c, b["customers"]) for c in b["cases"]]
    weeks = week_starts()
    by_week: dict[str, list[Rec]] = defaultdict(list)
    for r in rows:
        by_week[r["week"] or ""].append(r)
    prem_week: dict[str, int] = defaultdict(int)
    issued_week: Counter[str] = Counter()
    for p in b["policies"]:
        w = _week(_dt(p.get("issuedAt") or p.get("createdAt")))
        if w:
            prem_week[w] += int(p.get("grossPremium") or 0)
            issued_week[w] += 1
    trend = [{"week": w, "submissions": len(by_week.get(w, [])), "issued": issued_week.get(w, 0), "premium": prem_week.get(w, 0),
              "medianQuoteHours": _median([r["quoteHours"] for r in by_week.get(w, []) if r["quoteHours"] is not None])} for w in weeks]

    reached: Counter[str] = Counter()
    for r in rows:
        for k in _reached(r["stage"]):
            reached[k] += 1
    funnel = []
    prev = None
    for k, label in FUNNEL:
        n = reached.get(k, 0)
        funnel.append({"key": k, "label": label, "count": n, "conversion": _pct(n, prev) if prev is not None else None})
        prev = n

    mix: dict[str, Rec] = {}
    for p in b["policies"]:
        cover = p.get("coverType") or "other"
        m = mix.setdefault(cover, {"key": cover, "label": COVER_LABEL.get(cover, cover.replace("_", " ").capitalize()), "product": product_of(p), "count": 0, "premium": 0})
        m["count"] += 1
        m["premium"] += int(p.get("grossPremium") or 0)

    sla_rows = [r for r in rows if r["sla"] in ("on_track", "at_risk", "breached")]
    breached = sum(1 for r in sla_rows if r["sla"] == "breached")

    case_ids = {c["id"] for c in b["cases"]}
    acc: dict[str, Rec] = {}
    for ex in b["extractions"]:
        if ex.get("caseId") not in case_ids:
            continue
        for f in ex.get("fields", []):
            dt = f.get("docType")
            if not dt or dt == "intake":
                continue
            a = acc.setdefault(dt, {"key": dt, "label": DOC_LABEL.get(dt, dt.replace("_", " ").capitalize()), "fields": 0, "corrected": 0, "confidence": 0.0})
            a["fields"] += 1
            a["corrected"] += 1 if f.get("corrected") else 0
            a["confidence"] += float(f.get("confidence") or 0)
    accuracy = sorted([{**a, "accuracy": round(1 - a["corrected"] / a["fields"], 4), "confidence": round(a["confidence"] / a["fields"], 4)}
                       for a in acc.values() if a["fields"]], key=lambda a: a["confidence"])

    quote_hours = [r["quoteHours"] for r in rows if r["quoteHours"] is not None]
    this_w, last_w = trend[-1], trend[-2]
    submitted = [r for r in rows if r["stage"] != "intake" or r["status"] != "draft"]
    ftc = _pct(sum(1 for r in submitted if r["firstTimeComplete"]), len(submitted))
    self_service = _pct(sum(1 for r in rows if r["channel"] == "customer_portal"), len(rows))
    total_premium = sum(int(p.get("grossPremium") or 0) for p in b["policies"])
    fields_total = sum(a["fields"] for a in accuracy)
    acc_overall = _pct(sum(a["fields"] - a["corrected"] for a in accuracy), fields_total)
    conf_overall = round(sum(a["confidence"] * a["fields"] for a in accuracy) / fields_total, 4) if fields_total else None
    kpis = [
        {"key": "submissions", "label": "Submissions", "value": len(rows), "format": "count", "spark": [t["submissions"] for t in trend],
         "delta": _delta(this_w["submissions"], last_w["submissions"]), "deltaLabel": "vs last week", "secondary": f"{this_w['submissions']} this week"},
        {"key": "turnaround", "label": "Median time to quote", "value": _median(quote_hours), "format": "hours",
         "spark": [t["medianQuoteHours"] or 0 for t in trend], "invert": True, "secondary": f"across {len(quote_hours)} quoted applications", "target": "48 h"},
        {"key": "ftc", "label": "First-time complete", "value": ftc, "format": "pct",
         "secondary": "applications never sent back for documents", "target": "80%"},
        {"key": "accuracy", "label": "Extraction accuracy", "value": acc_overall, "format": "pct",
         "secondary": f"fields not corrected · confidence {round((conf_overall or 0) * 100)}%"},
        {"key": "premium", "label": "Premium written", "value": total_premium, "format": "inr", "spark": [t["premium"] for t in trend],
         "delta": _delta(this_w["premium"], last_w["premium"]), "deltaLabel": "vs last week", "secondary": f"{len(b['policies'])} policies"},
        {"key": "selfService", "label": "Customer self-service", "value": self_service, "format": "pct",
         "secondary": "applications started by the customer online"},
    ]
    return {"asOf": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "kpis": kpis, "trend": trend, "funnel": funnel,
            "coverMix": sorted(mix.values(), key=lambda m: -m["count"]),
            "sla": {"compliance": _pct(len(sla_rows) - breached, len(sla_rows)), "breached": breached, "atRisk": sum(1 for r in sla_rows if r["sla"] == "at_risk"),
                    "onTrack": sum(1 for r in sla_rows if r["sla"] == "on_track"), "total": len(sla_rows)},
            "accuracy": accuracy, "rows": sorted(rows, key=lambda r: r["createdAt"], reverse=True),
            "policyRows": [{"id": p["id"], "cover": p.get("coverType"), "coverLabel": COVER_LABEL.get(p.get("coverType") or "", p.get("coverType")),
                            "product": product_of(p), "subject": subject_label(p), "customerName": b["customers"].get(p["customerId"], {}).get("fullName"),
                            "premium": p.get("grossPremium"), "status": p["status"], "issuedAt": p.get("issuedAt") or p.get("createdAt")} for p in b["policies"]]}


def _delta(now: float, before: float) -> float | None:
    return round((now - before) / before, 4) if before else None


# ---------------------------------------------------------------------------
# The insurer's dashboard
# ---------------------------------------------------------------------------

async def insurer(user: Rec, frm: str | None = None, to: str | None = None, product: str | None = None) -> Rec:
    b = await _base(user, frm, to, product)
    store = get_store()
    weeks = week_starts()
    decisions = {w: {"week": w, "accepted": 0, "referred": 0, "declined": 0} for w in weeks}
    uw_hours: list[float] = []
    rows = []
    for c in b["cases"]:
        g = c.get("gates") or {}
        g4, g3 = g.get("4") or {}, g.get("3") or {}
        at = _dt(g4.get("at"))
        outcome = "declined" if c["status"] == "uw_rejected" else "accepted" if g4.get("status") == "approved" else None
        for h in g4.get("history", []):
            w = _week(_dt(h.get("at")))
            if h.get("status") == "rejected" and w in decisions:
                decisions[w]["referred"] += 1
        if outcome:
            w = _week(at or _dt(c["updatedAt"]))
            if w in decisions:
                decisions[w][outcome] += 1
            if at and _dt(g3.get("at")):
                uw_hours.append((at - _dt(g3["at"])).total_seconds() / 3600)  # type: ignore[operator]
        r = case_row(c, b["customers"])
        r["uwOutcome"] = outcome or ("pending" if c["status"] in ("underwriting_pool", "underwriting_review", "awaiting_checker") else None)
        rows.append(r)

    prem = {w: {"week": w, "MOTOR_PRIVATE": 0, "LIFE": 0} for w in weeks}
    for p in b["policies"]:
        w = _week(_dt(p.get("issuedAt") or p.get("createdAt")))
        if w in prem:
            prem[w][product_of(p)] += int(p.get("grossPremium") or 0)

    claims = [c for c in b["claims"] if not product or product_of(c) == product]
    claim_status = Counter(c["status"] for c in claims)
    paid = sum(int((c.get("settlement") or {}).get("netPayable") or 0) for c in claims if c["status"] == "settled")
    approved = sum(int((c.get("settlement") or {}).get("netPayable") or 0) for c in claims if c["status"] == "approved")
    orgs = {o["id"]: o["name"] for o in await store.read("organisations")}
    pols = {p["id"]: p for p in await store.read("policies")}
    by_broker: dict[str, Rec] = {}
    for n in b["notes"]:
        pol = pols.get(n["policyId"]) or {}
        org = orgs.get(pol.get("organisationId") or "", "Unknown")
        # Broker payouts (APA pays them once it has received the premium): paid, due now, or waiting on the customer's premium.
        e = by_broker.setdefault(org, {"broker": org, "paid": 0, "due": 0, "awaiting": 0})
        bp = n.get("brokerPayout") or {}
        amount = int(bp["amount"]) if bp.get("amount") is not None else int(n.get("commission") or 0)
        received = (n.get("customerLeg") or {}).get("status") == "paid"
        e["paid" if bp.get("status") == "paid" else "due" if received else "awaiting"] += amount
    decided = sum(d["accepted"] + d["declined"] for d in decisions.values())
    accepted = sum(d["accepted"] for d in decisions.values())
    pending = sum(1 for r in rows if r["uwOutcome"] == "pending")
    total_premium = sum(int(p.get("grossPremium") or 0) for p in b["policies"])
    kpis = [
        {"key": "pending", "label": "Awaiting underwriting", "value": pending, "format": "count", "secondary": "pool, review and checker"},
        {"key": "acceptance", "label": "Acceptance rate", "value": _pct(accepted, decided), "format": "pct", "secondary": f"{accepted} of {decided} decisions",
         "spark": [d["accepted"] for d in decisions.values()]},
        {"key": "uwTime", "label": "Median underwriting time", "value": _median(uw_hours), "format": "hours", "invert": True, "target": "4 h",
         "secondary": "from proposal to decision"},
        {"key": "premium", "label": "Premium written", "value": total_premium, "format": "inr", "secondary": f"{len(b['policies'])} policies",
         "spark": [w["MOTOR_PRIVATE"] + w["LIFE"] for w in prem.values()]},
        {"key": "claimsPaid", "label": "Claims paid", "value": paid, "format": "inr", "secondary": f"{claim_status.get('settled', 0)} settled · {formatk(approved)} approved, unpaid"},
        {"key": "payoutsDue", "label": "Broker payouts due", "value": sum(e["due"] for e in by_broker.values()), "format": "inr",
         "invert": True, "secondary": f"{formatk(sum(e['paid'] for e in by_broker.values()))} paid · premium received, payout pending"},
    ]
    order = ["intimated", "registered", "awaiting_documents", "under_assessment", "lodged", "awaiting_checker", "approved", "settled", "repudiated"]
    return {"asOf": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "kpis": kpis, "decisions": list(decisions.values()),
            "premium": list(prem.values()),
            "claims": [{"status": s, "label": case_state.CLAIM_STATES[s]["label"], "count": claim_status.get(s, 0)} for s in order if claim_status.get(s)],
            "brokers": sorted(by_broker.values(), key=lambda e: -(e["due"] + e["paid"] + e["awaiting"])),
            "rows": sorted(rows, key=lambda r: r["createdAt"], reverse=True),
            "claimRows": [{"id": c["id"], "status": c["status"], "statusLabel": case_state.CLAIM_STATES.get(c["status"], {}).get("label"), "policyId": c["policyId"],
                           "customerName": b["customers"].get(c["customerId"], {}).get("fullName"), "estimatedLoss": c.get("estimatedLoss"),
                           "netPayable": (c.get("settlement") or {}).get("netPayable"), "incidentDate": c.get("incidentDate")} for c in claims]}


def formatk(v: int) -> str:
    return f"₹{v / 100000:,.2f}L" if v >= 100000 else f"₹{v / 1000:,.0f}K" if v >= 10000 else inr(v)


# ---------------------------------------------------------------------------
# Parameterised reports
# ---------------------------------------------------------------------------

REPORTS = {
    "submissions": "Submissions and statuses",
    "turnaround": "Turnaround",
    "approvals": "Approval and rejection rates",
    "production": "Production (policies issued)",
    "claims": "Claims",
    "collections": "Premium collection",
}


async def report(user: Rec, kind: str, frm: str | None, to: str | None, product: str | None, status: str | None) -> Rec:
    b = await _base(user, frm, to, product)
    cust = b["customers"]
    if kind == "submissions":
        cols = [("id", "Reference"), ("customerName", "Insured"), ("product", "Product"), ("coverLabel", "Cover"), ("businessType", "Type"),
                ("statusLabel", "Status"), ("stageLabel", "Furthest stage"), ("createdAt", "Created")]
        rows = [case_row(c, cust) for c in b["cases"]]
    elif kind == "turnaround":
        cols = [("id", "Reference"), ("customerName", "Insured"), ("product", "Product"), ("quoteHours", "Hours to quote"), ("issueHours", "Hours to issue"),
                ("sla", "SLA"), ("createdAt", "Created")]
        rows = [case_row(c, cust) for c in b["cases"]]
    elif kind == "approvals":
        cols = [("week", "Week"), ("submitted", "Reached the insurer"), ("accepted", "Accepted"), ("declined", "Declined"), ("acceptanceRate", "Acceptance rate")]
        agg: dict[str, Rec] = {}
        for c in b["cases"]:
            if c["status"] not in _UW:
                continue
            w = _week(_dt(c["createdAt"])) or ""
            a = agg.setdefault(w, {"week": w, "submitted": 0, "accepted": 0, "declined": 0, "status": "all"})
            a["submitted"] += 1
            if c["status"] == "uw_rejected":
                a["declined"] += 1
            elif ((c.get("gates") or {}).get("4") or {}).get("status") == "approved":
                a["accepted"] += 1
        rows = sorted(agg.values(), key=lambda a: a["week"])
        for a in rows:
            d = a["accepted"] + a["declined"]
            a["acceptanceRate"] = f"{round(100 * a['accepted'] / d)}%" if d else "—"
    elif kind == "production":
        cols = [("id", "Policy"), ("customerName", "Insured"), ("product", "Product"), ("coverLabel", "Cover"), ("premium", "Premium (with GST)"),
                ("commission", "Broker payout"), ("status", "Status"), ("issuedAt", "Issued")]
        rows = [{"id": p["id"], "customerName": cust.get(p["customerId"], {}).get("fullName"), "product": product_of(p), "coverLabel": COVER_LABEL.get(p.get("coverType") or "", p.get("coverType")),
                 "premium": p.get("grossPremium"), "commission": p.get("commission"), "status": p["status"], "issuedAt": p.get("issuedAt") or p.get("createdAt")} for p in b["policies"]]
    elif kind == "claims":
        cols = [("id", "Claim"), ("policyId", "Policy"), ("customerName", "Insured"), ("claimType", "Type"), ("estimatedLoss", "Estimated loss"),
                ("netPayable", "Net payable"), ("status", "Status"), ("incidentDate", "Incident")]
        vis = {p["id"] for p in b["policies"]} | {p["id"] for p in _visible_policies(user, await get_store().read("policies"))}
        rows = [{"id": c["id"], "policyId": c["policyId"], "customerName": cust.get(c["customerId"], {}).get("fullName"), "claimType": c["claimType"].replace("_", " "),
                 "estimatedLoss": c.get("estimatedLoss"), "netPayable": (c.get("settlement") or {}).get("netPayable"), "status": c["status"], "incidentDate": c.get("incidentDate"),
                 "createdAt": c.get("intimatedAt")} for c in b["claims"] if c["policyId"] in vis and _in_range(_dt(c.get("intimatedAt")), frm, to)]
    elif kind == "collections":
        cols = [("id", "Debit note"), ("policyId", "Policy"), ("customerName", "Insured"), ("gross", "Premium (with GST)"), ("commission", "Broker payout"),
                ("net", "APA's share"), ("customerLeg", "Customer paid APA"), ("payoutStatus", "Payout"), ("dueDate", "Due")]
        pols = {p["id"]: p for p in _visible_policies(user, await get_store().read("policies"))}
        rows = [{"id": n["id"], "policyId": n["policyId"], "customerName": cust.get(pols[n["policyId"]]["customerId"], {}).get("fullName"), "gross": n["grossAmount"],
                 "commission": n["commission"], "net": n["netAmount"], "customerLeg": (n.get("customerLeg") or {}).get("status"),
                 "payoutStatus": (n.get("brokerPayout") or {}).get("status"),
                 "dueDate": n["dueDate"], "status": n.get("status"), "createdAt": n.get("issuedAt")} for n in b["notes"] if n["policyId"] in pols and _in_range(_dt(n.get("issuedAt")), frm, to)]
    else:
        from app.core import ApiError
        raise ApiError("UNKNOWN_REPORT", f"Choose one of: {', '.join(REPORTS)}.", 422)
    if status:
        rows = [r for r in rows if str(r.get("status")) == status]
    return {"kind": kind, "title": REPORTS[kind], "columns": [{"key": k, "label": label} for k, label in cols], "rows": rows,
            "filters": {"from": frm, "to": to, "product": product, "status": status}, "count": len(rows)}


def to_csv(rep: Rec) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c["label"] for c in rep["columns"]])
    for r in rep["rows"]:
        w.writerow(["" if r.get(c["key"]) is None else r.get(c["key"]) for c in rep["columns"]])
    return ("﻿" + buf.getvalue()).encode("utf-8")      # the BOM makes Excel read UTF-8


def to_xlsx(rep: Rec) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = rep["title"][:31]
    ws.append([rep["title"]])
    ws["A1"].font = Font(bold=True, size=13)
    f = rep["filters"]
    ws.append([f"From {f['from'] or 'the start'} to {f['to'] or 'today'}" + (f" · {f['product']}" if f["product"] else "") + (f" · status {f['status']}" if f["status"] else "")])
    ws.append([])
    ws.append([c["label"] for c in rep["columns"]])
    for cell in ws[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="12305F")
        cell.alignment = Alignment(vertical="center")
    for r in rep["rows"]:
        ws.append([r.get(c["key"]) for c in rep["columns"]])
    for i, c in enumerate(rep["columns"], start=1):
        width = max([len(str(c["label"]))] + [len(str(r.get(c["key"]) or "")) for r in rep["rows"][:200]]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(48, width)
        if any(k in c["key"].lower() for k in ("premium", "gross", "net", "commission", "loss", "payable")):
            for row in ws.iter_rows(min_row=5, min_col=i, max_col=i):
                for cell in row:
                    cell.number_format = '"₹"#,##,##0'
    ws.freeze_panes = "A5"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------------------------------------------------------------------------
# The document repository (tab 3): submitted and generated documents, with their DMS index reference
# ---------------------------------------------------------------------------

def dms_ref(doc_id: str, at: str | None) -> str:
    import hashlib

    return f"DMS/{(at or '2026')[:4]}/{int(hashlib.sha1(doc_id.encode()).hexdigest()[:7], 16) % 9_000_000 + 1_000_000}"


async def documents(user: Rec, q: str = "", kind: str | None = None, frm: str | None = None, to: str | None = None) -> Rec:
    store = get_store()
    cases = {c["id"]: c for c in _visible_cases(user, await store.read("cases"))}
    policies = {p["id"]: p for p in _visible_policies(user, await store.read("policies"))}
    claims = {c["id"]: c for c in await store.read("claims") if c["policyId"] in policies}
    customers = {c["id"]: c["fullName"] for c in await store.read("customers")}
    out: list[Rec] = []
    for d in await store.read("documents"):
        owner = cases.get(d.get("caseId") or "") or claims.get(d.get("claimId") or "")
        if not owner or d.get("superseded"):
            continue
        key = d.get("checklistKey") or d.get("classifiedAs") or "other"
        out.append({"id": d["id"], "source": "submitted", "kind": key, "label": DOC_LABEL.get(key, key.replace("_", " ").capitalize()), "filename": d["originalFilename"],
                    "caseId": d.get("caseId"), "claimId": d.get("claimId"), "policyId": owner.get("policyId") if d.get("caseId") else owner.get("policyId"),
                    "customerName": customers.get(owner.get("customerId") or ""), "at": d.get("uploadedAt"), "sizeBytes": d.get("sizeBytes"),
                    "pages": d.get("pageCount"), "mimeType": d.get("mimeType"), "url": f"/api/documents/{d['id']}/file", "thumb": f"/api/documents/{d['id']}/thumb",
                    "dmsRef": dms_ref(d["id"], d.get("uploadedAt"))})
    labels = {"schedule": "Policy schedule", "policy": "Policy document", "certificate": "Certificate", "debitNote": "Debit note"}
    kinds = {"schedule": "schedule", "policy": "policy", "certificate": "certificate", "debitNote": "debit_note"}
    for p in policies.values():
        for k, entry in (p.get("documents") or {}).items():
            if k not in labels or not isinstance(entry, dict):
                continue
            did = f"{p['id']}:{k}"
            out.append({"id": did, "source": "generated", "kind": kinds[k], "label": labels[k], "filename": f"{p['id'].replace('/', '-')}-{kinds[k]}.pdf",
                        "caseId": p.get("caseId"), "claimId": None, "policyId": p["id"], "customerName": customers.get(p["customerId"]), "at": entry.get("generatedAt") or p.get("issuedAt"),
                        "sizeBytes": None, "pages": None, "mimeType": "application/pdf", "url": f"/api/policies/{p['id']}/documents/{kinds[k]}", "thumb": None,
                        "dmsRef": dms_ref(did, entry.get("generatedAt"))})
    needle = q.strip().lower()
    rows = [r for r in out if (not kind or r["kind"] == kind or r["source"] == kind) and _in_range(_dt(r["at"]), frm, to)
            and (not needle or needle in " ".join(str(r.get(k) or "") for k in ("filename", "label", "caseId", "claimId", "policyId", "customerName", "dmsRef")).lower())]
    rows.sort(key=lambda r: r["at"] or "", reverse=True)
    facets = Counter(r["kind"] for r in out)
    return {"rows": rows[:500], "total": len(rows), "kinds": [{"key": k, "label": next((r["label"] for r in out if r["kind"] == k), k), "count": n} for k, n in facets.most_common()]}


async def insurer_threads(user: Rec) -> list[Rec]:
    """Broker <-> insurer conversations, one row per case the user can see, newest message first; cases with no message yet follow."""
    store = get_store()
    cases = {c["id"]: c for c in _visible_cases(user, await store.read("cases"))}
    customers = {c["id"]: c.get("fullName") for c in await store.read("customers")}
    by_case: dict[str, list[Rec]] = defaultdict(list)
    for m in await store.read("messages"):
        if m.get("channel") == "insurer" and m.get("threadId") in cases:
            by_case[m["threadId"]].append(m)
    rows = []
    for cid, c in cases.items():
        msgs = sorted(by_case.get(cid, []), key=lambda m: m.get("sentAt") or "")
        last = msgs[-1] if msgs else None
        unread = sum(1 for m in msgs if not m.get("readAt") and m.get("fromUserId") != user["id"])
        rows.append({"caseId": cid, "customerName": customers.get(c.get("customerId") or ""), "subject": subject_label(c), "product": product_of(c),
                     "status": c["status"], "count": len(msgs), "unread": unread, "lastAt": last.get("sentAt") if last else None,
                     "lastBody": (last.get("body") or "")[:140] if last else None, "lastFromRole": last.get("fromRole") if last else None,
                     "updatedAt": c.get("updatedAt")})
    rows.sort(key=lambda r: (r["lastAt"] is None, "" if r["lastAt"] is None else r["lastAt"]), reverse=False)
    with_msgs = sorted([r for r in rows if r["lastAt"]], key=lambda r: r["lastAt"], reverse=True)
    without = sorted([r for r in rows if not r["lastAt"]], key=lambda r: r["updatedAt"] or "", reverse=True)
    return with_msgs + without

"""Completeness and validation (WF-03 and the `validate` step of WF-02).

Pure functions over the extracted fields — no AI. Produces the `validation` block of the case
(docs/03): completeness, missing mandatory fields, unresolved cross-document mismatches, the
business-rule checks (the "six ticks" on the underwriter workbench plus eligibility flags),
the duplicate check, and the list of things that block approval.

Every rule has a severity: a failed `blocker` stops the OCR-review gate; a failed `warn` is shown
to the human but does not block.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from app.ai.field_sets import CANON, rating_drivers, required_paths
from app.core import iso_now
from app.products import LIFE, product_of
from app.services.case_service import missing_required
from app.money import inr

Rec = dict[str, Any]
KRA_PIN_RE = re.compile(r"^[A-Z]\d{9}[A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}\d{4}[A-Z]$")


def fields_by_path(fields: list[Rec]) -> dict[str, Any]:
    return {f["path"]: f["value"] for f in fields if f.get("value") is not None}


def overall_confidence(fields: list[Rec], third_party: bool = False, product: str = "MOTOR_PRIVATE",
                       business_type: str = "new_business") -> float:
    """Mean confidence of the required fields, ×2 weight for those that drive rating (docs/04 §4).
    A required field that was not found counts as confidence 0 — absent means 0, never a guess."""
    by = {f["path"]: f for f in fields}
    total = weight_sum = 0.0
    drivers = rating_drivers(product)
    for path in required_paths(product, business_type):
        if third_party and path == "cover.sumInsured":
            continue
        w = 2.0 if path in drivers else 1.0
        f = by.get(path)
        total += w * (float(f["confidence"]) if f and f.get("value") is not None else 0.0)
        weight_sum += w
    return round(total / weight_sum, 4) if weight_sum else 0.0


def _rule(rule: str, label: str, passed: bool | None, detail: str | None = None, severity: str = "blocker",
          rule_ids: list[str] | None = None) -> Rec:
    return {"rule": rule, "label": label, "pass": passed, "detail": detail, "severity": severity, "ruleIds": rule_ids or []}


def _as_date(v: Any) -> date | None:
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def _supporting_rules(vals: dict[str, Any], today: date) -> list[Rec]:
    """Checks that apply to the supporting documents of either product: an expired licence or permit, a stale address proof."""
    out: list[Rec] = []
    for path, what in (("driver.licenceExpiry", "Driving licence"), ("vehicle.permitExpiry", "Operating permit")):
        exp = _as_date(vals.get(path))
        if exp is not None:
            ok = exp >= today
            out.append(_rule(path.split(".")[1], f"{what} in date", ok, None if ok else f"The {what.lower()} expired on {exp:%d %b %Y}",
                             rule_ids=["MP-DOC-05"]))
    ad = _as_date(vals.get("addressProof.date"))
    if ad is not None:
        ok = (today - ad).days <= 92
        out.append(_rule("address_proof_recent", "Address proof is recent", ok,
                         None if ok else f"The address proof is dated {ad:%d %b %Y}, over three months ago", severity="warn"))
    return out


def _life_rules(case: Rec, vals: dict[str, Any], th: Rec, today: date) -> list[Rec]:
    """Life business rules (LF-*): entry age, sum assured, beneficiaries, signed declaration and the medical
    referral triggers. Pure functions over the extracted values, no AI."""
    out: list[Rec] = []
    dob = _as_date(vals.get("insured.dateOfBirth"))
    start = _as_date(vals.get("life.commencementDate")) or today
    if dob is None:
        out.append(_rule("entry_age", "Entry age within 18 to 65", False, "No date of birth was found", rule_ids=["LF-UW-02"]))
    else:
        age = _age_on(dob, start)
        term = vals.get("life.termYears")
        maturity = age + int(term) if isinstance(term, (int, float)) else None
        ok = 18 <= age <= 65 and (maturity is None or maturity <= 75)
        why = (None if ok else f"Age {age} at commencement is outside 18 to 65" if not 18 <= age <= 65
               else f"Maturity age {maturity} is over 75")
        out.append(_rule("entry_age", f"Entry age within 18 to 65 (age {age})", ok, why, rule_ids=["LF-UW-02"]))
    sa = vals.get("life.sumAssured")
    out.append(_rule("sum_assured_present", "Sum assured present", sa not in (None, ""),
                     None if sa not in (None, "") else "No sum assured was found"))
    shares = [v for k, v in vals.items() if re.fullmatch(r"beneficiaries\.\d+\.share", k) and isinstance(v, (int, float))]
    if vals.get("beneficiaries.0.fullName") is None and not shares:
        out.append(_rule("beneficiary_shares", "Beneficiary nominated", False,
                         "No beneficiary has been nominated yet. Add the nominee on the proposal before the policy is issued.",
                         severity="warn", rule_ids=["LF-UW-03"]))
    elif shares:
        total = sum(shares)
        out.append(_rule("beneficiary_shares", f"Beneficiary shares total 100% (now {total:g}%)", abs(total - 100) < 0.01,
                         None if abs(total - 100) < 0.01 else f"The shares add up to {total:g}%, not 100%", rule_ids=["LF-UW-03"]))
    has_form = any(c["key"] in ("life_proposal_form", "life_renewal_form") and c["status"] == "present" for c in case.get("checklist", []))
    if has_form:
        signed = vals.get("declaration.signaturePresent")
        out.append(_rule("declaration_signed", "Declaration signed", signed is True,
                         None if signed is True else "The declaration is not signed" if signed is False
                         else "Could not tell whether the declaration is signed", rule_ids=["LF-DOC-01"]))
    out.extend(_supporting_rules(vals, today))
    months = vals.get("income.monthsCovered")
    if "income.monthlyGross" in vals or months is not None:
        ok = isinstance(months, (int, float)) and months >= 3
        out.append(_rule("payslips_three_months", "Payslips cover the last 3 months", ok,
                         None if ok else f"Only {int(months)} month(s) of payslips were found; three are needed" if isinstance(months, (int, float))
                         else "Could not tell how many months of payslips were provided", severity="warn", rule_ids=["LF-DOC-04"]))
    triggers = [label for key, label in (("life.smoker", "smokes"), ("life.existingConditions", "declares a condition"),
                                         ("life.currentMedication", "is on medication"),
                                         ("life.previouslyDeclined", "was previously declined or rated up")) if vals.get(key) not in (None, "", False)
                and str(vals.get(key)).strip().lower() not in ("none", "nil", "no", "n/a")]
    if triggers:
        out.append(_rule("medical_referral", "Medical underwriting referral", False,
                         "The proposer " + ", ".join(triggers) + ". The case is referred for medical underwriting and may be loaded.",
                         severity="warn", rule_ids=["LF-UW-04"]))
    return out


def _intake_vals(case: Rec) -> dict[str, Any]:
    from app.ai.extraction import intake_values
    return intake_values(case)


def evaluate(case: Rec, checklist: list[Rec], fields: list[Rec], mismatches: list[Rec], cross_blockers: list[str], cfg: Rec,
             duplicate: Rec | None, today: date | None = None) -> Rec:
    today = today or date.today()
    vals = {**_intake_vals(case), **fields_by_path(fields)}
    life = product_of(case) == LIFE
    cover_type = vals.get("cover.type") or (case.get("requestedCover") or {}).get("type")
    third_party = (not life) and cover_type == "third_party"
    th = cfg["thresholds"]

    required_items = [c for c in checklist if c["required"]]
    docs_present = sum(1 for c in required_items if c["status"] == "present")
    doc_completeness = docs_present / len(required_items) if required_items else 1.0
    needed = [p for p in required_paths(product_of(case), case.get("businessType", "new_business"))
              if not (third_party and p == "cover.sumInsured")]
    missing_fields = [p for p in needed if vals.get(p) in (None, "")]
    field_completeness = 1 - len(missing_fields) / len(needed) if needed else 1.0
    missing_docs = missing_required(checklist)

    rules: list[Rec] = []
    rules.append(_rule("required_documents_complete", "Required documents complete", not missing_docs,
                       f"Missing: {', '.join(missing_docs)}" if missing_docs else None,
                       rule_ids=["LF-DOC-01" if life else "MP-DOC-01"]))
    pin = vals.get("insured.kraPin")
    if pin:
        # A KRA PIN (one letter, nine digits, one letter) or an Indian PAN (five letters, four digits, one letter) is accepted;
        # the tax number is optional now that a national ID, Aadhaar or passport can serve as the KYC document.
        pin_ok = bool(KRA_PIN_RE.match(str(pin).upper()) or PAN_RE.match(str(pin).upper()))
        rules.append(_rule("kra_pin_format", "Tax number format valid", pin_ok, None if pin_ok
                           else f"'{pin}' is not a KRA PIN (one letter, nine digits, one letter) or a PAN"))
    unresolved = [m for m in mismatches if not m.get("resolved")]
    rules.append(_rule("cross_document_match", "Cross-document fields match", not unresolved,
                       f"{len(unresolved)} field(s) differ between documents" if unresolved else None))
    if not life:
        d_from, d_to = _as_date(vals.get("cover.periodFrom")), _as_date(vals.get("cover.periodTo"))
        if d_from and d_to:
            days = (d_to - d_from).days
            ok_len = 360 <= days <= 370
            rules.append(_rule("period_dates_valid", "Period dates valid", d_to > d_from and ok_len,
                               None if d_to > d_from and ok_len else
                               f"Cover runs {days} days, expected about a year" if d_to > d_from else "The end date is before the start"))
            if d_from < today:
                rules.append(_rule("start_date_not_past", "Cover starts today or later", False,
                                   f"Cover is requested from {d_from:%d %b %Y}, which is in the past. Confirm before backdating.",
                                   severity="warn"))
        else:
            rules.append(_rule("period_dates_valid", "Period dates valid", False, "The cover period was not found on the documents"))
        rules.append(_rule("rating_tables_applied", "Rating tables available", bool(cover_type and (cover_type in cfg["rating"])),
                           None if cover_type else "The cover type is not known yet"))
        if not third_party:
            rules.append(_rule("sum_insured_present", "Sum insured present", vals.get("cover.sumInsured") not in (None, ""),
                               None if vals.get("cover.sumInsured") not in (None, "") else "No sum insured was found"))
        # Declaration: new business cannot proceed on an unsigned proposal form (extract_proposal_form).
        has_proposal = any(c["key"] == "proposal_form" and c["status"] == "present" for c in checklist)
        if case.get("businessType") == "new_business" and has_proposal:
            signed = vals.get("declaration.signaturePresent")
            rules.append(_rule("declaration_signed", "Proposal form signed", signed is True,
                               None if signed is True else "The declaration is not signed" if signed is False
                               else "Could not tell whether the declaration is signed", rule_ids=["MP-DOC-01"]))
        # Eligibility: fare-paying passengers / hire-and-reward cannot be Motor Private (MP-UW-03).
        for path, what in (("use.carriageOfFarePayingPassengers", "carrying fare-paying passengers"),
                           ("use.carriageOfGoodsForHire", "carrying goods for hire or reward")):
            # a commercial or passenger vehicle is rated and permitted for exactly that use (MP-CLASS-01), so it is not "private"
            if vals.get(path) is True and vals.get("vehicle.vehicleType") not in ("commercial", "psv"):
                rules.append(_rule("eligible_use", "Eligible for Motor Private", False,
                                   f"The proposal form declares use for {what}, which Motor Private does not cover.",
                                   rule_ids=["MP-UW-03"]))
        rules.extend(_supporting_rules(vals, today))
        if any(p.startswith(("vehicle.1.", "vehicles.1.")) for p in vals):
            rules.append(_rule("single_vehicle", "One vehicle per submission", False,
                               "The form lists more than one vehicle; only the first is rated. Submit the others separately.",
                               severity="warn"))
        mv, si = vals.get("valuation.marketValue"), vals.get("cover.sumInsured")
        if isinstance(mv, (int, float)) and isinstance(si, (int, float)) and mv > 0 and si > mv * 1.10:
            rules.append(_rule("sum_vs_valuation", "Sum insured within 10% of valuation", False,
                               f"Sum insured {inr(int(si))} is over valuation {inr(int(mv))} by "
                               f"{(si / mv - 1) * 100:.0f}%. Referral required.", severity="warn", rule_ids=["MP-UW-04"]))

    else:
        rules.extend(_life_rules(case, vals, th, today))
    corrected = [f for f in fields if f.get("corrected")]
    rules.append(_rule("corrections_logged", f"Corrections logged ({len(corrected)})", True,
                       "Every correction is recorded in the audit trail", severity="info"))

    # Confidence bands (docs/02 §1). Below the block threshold the field must be touched before approval.
    low_review, low_block = [], []
    for f in fields:
        if f.get("value") is None or f["path"] not in CANON:
            continue
        if f.get("corrected") or f.get("confirmed"):
            continue                                   # a person has looked at it
        c = float(f["confidence"])
        if c < th["confidenceBlockBelow"]:
            low_block.append(f["path"])
        elif c < th["confidenceReviewBelow"]:
            low_review.append(f["path"])

    blockers = [f"{r['label']}: {r['detail']}" for r in rules if r["pass"] is False and r["severity"] == "blocker" and r["detail"]]
    blockers += [b for b in cross_blockers if b not in blockers]
    return {
        "completeness": round((doc_completeness + field_completeness) / 2, 4),
        "documentCompleteness": round(doc_completeness, 4), "fieldCompleteness": round(field_completeness, 4),
        "mandatoryFieldsMissing": missing_fields, "missingDocuments": missing_docs,
        "mismatches": mismatches, "businessRules": rules, "duplicateCheck": duplicate or {"run": False},
        "lowConfidence": {"review": low_review, "block": low_block}, "blockers": blockers,
        "advisoryOnly": not th.get("completenessIsHardGate", False), "evaluatedAt": iso_now(),
    }

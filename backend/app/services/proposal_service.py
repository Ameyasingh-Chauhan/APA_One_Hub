"""The insurer's proposal form (gate 3): the broker completes it, reviews it, and submits it; the underwriter reads it.

The form is not a second copy of the data. Every value on it is the verified extracted value for that canonical path (or, when
no document supplied it, what the applicant declared at intake), so a change the broker makes on the form is a correction to the
extracted data (`extraction_edit.edit_field`) and shows up everywhere at once.

Reviewing the form takes a snapshot of it (what the underwriter will read), stamps who reviewed it, and renders it as a PDF.
The snapshot carries a fingerprint of the values: if anything changes after the review, the review is stale and gate 3 asks for
it again, so the broker never submits something they have not looked at.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.ai import field_sets as fs
from app.ai.extraction import intake_values
from app.core import ApiError, Forbidden, iso_now
from app.products import LIFE, LIFE_PLAN_LABEL, product_label, product_of, vehicle_type_label
from app.services import case_service, case_state
from app.services.scope import is_broker, is_customer
from app.store.json_store import get_store

Rec = dict[str, Any]

# Section id, title, the canonical paths it holds (in the order the insurer's form asks for them).
MOTOR_FORM: list[tuple[str, str, list[str]]] = [
    ("proposer", "Proposer", [
        "insured.fullName", "insured.type", "insured.dateOfBirth", "insured.sex", "insured.occupation", "insured.kraPin",
        "insured.nationalId", "insured.phone", "insured.email", "insured.physicalAddress", "insured.town", "insured.postalCode"]),
    ("vehicle", "The vehicle", [
        "vehicle.vehicleType", "vehicle.registrationNo", "vehicle.make", "vehicle.model", "vehicle.bodyType",
        "vehicle.yearOfManufacture", "vehicle.cubicCapacity", "vehicle.seatingCapacity", "vehicle.chassisNo", "vehicle.engineNo",
        "vehicle.fuelType", "vehicle.colour", "vehicle.registrationDate", "vehicle.ownerName", "vehicle.registeredInProposerName",
        "vehicle.financierInterest"]),
    ("use", "Use and security", [
        "vehicle.antiTheftDevice", "vehicle.trackingSystem", "vehicle.overnightParking", "vehicle.permitNumber", "vehicle.permitType",
        "vehicle.permitExpiry"]),
    ("cover", "Cover requested", ["cover.type", "cover.sumInsured", "cover.periodFrom", "cover.periodTo", "purchase.price"]),
    ("driver", "Driver", ["driver.licenceNumber", "driver.licenceClass", "driver.licenceIssued", "driver.licenceExpiry"]),
    ("declaration", "Declaration", ["declaration.signaturePresent", "declaration.date"]),
]

LIFE_FORM: list[tuple[str, str, list[str]]] = [
    ("proposer", "Proposer (the life assured)", [
        "insured.fullName", "insured.dateOfBirth", "insured.sex", "insured.maritalStatus", "insured.nationality", "insured.nationalId",
        "insured.kraPin", "insured.phone", "insured.email", "insured.physicalAddress", "insured.town", "insured.placeOfBirth",
        "insured.birthCertificateNo"]),
    ("occupation", "Occupation and income", [
        "insured.occupation", "insured.employer", "insured.annualIncome", "income.monthlyGross", "income.monthlyNet",
        "income.monthsCovered"]),
    ("plan", "The plan", [
        "life.planType", "life.sumAssured", "life.termYears", "life.premiumFrequency", "life.commencementDate", "life.policyNumber",
        "life.renewalDate"]),
    ("health", "Health and lifestyle", [
        "life.heightCm", "life.weightKg", "life.smoker", "life.alcohol", "life.hazardousPursuits", "life.existingConditions",
        "life.currentMedication", "life.familyHistory", "life.previouslyDeclined", "life.healthChange"]),
    ("medical", "Medical examination", [
        "medical.examDate", "medical.examinerName", "medical.heightCm", "medical.weightKg", "medical.bloodPressure",
        "medical.conditionsFound", "medical.recommendation"]),
    ("beneficiaries", "Beneficiaries", [
        "beneficiaries.0.fullName", "beneficiaries.0.relationship", "beneficiaries.0.share", "beneficiaries.1.fullName",
        "beneficiaries.1.relationship", "beneficiaries.1.share"]),
    ("declaration", "Declaration", ["declaration.signaturePresent", "declaration.date"]),
]

# Sections shown only when something in them is filled (a medical report is needed only for a large sum assured).
OPTIONAL_SECTIONS = {"medical"}
# Fields shown only when filled or when the vehicle class needs them.
PERMIT_PATHS = {"vehicle.permitNumber", "vehicle.permitType", "vehicle.permitExpiry"}
RENEWAL_ONLY = {"life.policyNumber", "life.renewalDate", "life.healthChange"}

PROPOSAL_STATUSES = {"proposal_review"}


def form_layout(case: Rec) -> list[tuple[str, str, list[str]]]:
    return LIFE_FORM if product_of(case) == LIFE else MOTOR_FORM


def _display(path: str, value: Any) -> str | None:
    """The value as the form prints it. Money and dates stay raw here; the screen and the PDF format them."""
    if value in (None, ""):
        return None
    if path == "vehicle.vehicleType":
        return vehicle_type_label(str(value)) or str(value)
    if path == "life.planType":
        return LIFE_PLAN_LABEL.get(str(value), str(value))
    if path == "cover.type":
        labels = {"comprehensive": "Comprehensive", "own_damage": "Own damage only", "third_party": "Third party only"}
        return labels.get(str(value), str(value))
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return None


def build(case: Rec, extraction: Rec | None) -> Rec:
    """The proposal form as it stands now, section by section, every field with where its value came from."""
    fields = {f["path"]: f for f in (extraction or {}).get("fields", [])}
    intake = intake_values(case)
    product = product_of(case)
    business = case.get("businessType", "new_business")
    required = set(fs.required_paths(product, business))
    missing = set((case.get("validation") or {}).get("mandatoryFieldsMissing") or [])
    needs_permit = (case.get("vehicle") or {}).get("vehicleType") in ("commercial", "psv")
    sections: list[Rec] = []
    filled = total_required = filled_required = 0
    for sid, title, paths in form_layout(case):
        rows: list[Rec] = []
        for path in paths:
            d = fs.CANON.get(path)
            if d is None:
                continue
            f = fields.get(path)
            value = f.get("value") if f else intake.get(path)
            if path in PERMIT_PATHS and not needs_permit and value in (None, ""):
                continue
            if path in RENEWAL_ONLY and business != "renewal" and value in (None, ""):
                continue
            if f is None and value in (None, ""):
                source: Rec = {"kind": "empty"}
            elif f is None or f.get("source") == "intake" or f.get("docType") == "intake":
                source = {"kind": "intake"}
            elif f.get("source") == "manual" or f.get("docType") == "manual":
                source = {"kind": "broker"}
            else:
                source = {"kind": "document", "docType": f.get("docType"), "documentId": f.get("documentId"),
                          "docLabel": fs.CATEGORY_LABEL.get(str(f.get("docType")), "Document"), "confidence": f.get("confidence"),
                          "corrected": bool(f.get("corrected")), "page": f.get("sourcePage")}
            is_req = path in required
            has = value not in (None, "")
            filled += has
            total_required += is_req
            filled_required += is_req and has
            rows.append({"path": path, "label": d.label, "kind": d.kind, "value": value, "display": _display(path, value),
                         "required": is_req, "missing": path in missing or (is_req and not has), "source": source})
        if sid in OPTIONAL_SECTIONS and not any(r["value"] not in (None, "") for r in rows):
            continue
        if rows:
            sections.append({"id": sid, "title": title, "fields": rows})
    return {
        "product": product, "productLabel": product_label(case), "businessType": business, "sections": sections,
        "filled": filled, "requiredTotal": total_required, "requiredFilled": filled_required,
        "fingerprint": fingerprint(sections, case),
    }


def fingerprint(sections: list[Rec], case: Rec) -> str:
    vals = {r["path"]: r["value"] for s in sections for r in s["fields"]}
    raw = json.dumps({"v": vals, "cover": case.get("requestedCover") or {}}, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def review_state(case: Rec, extraction: Rec | None) -> Rec:
    """Has the broker reviewed the form as it stands now?"""
    p = case.get("proposal") or {}
    if not p.get("reviewedAt"):
        return {"reviewed": False, "stale": False}
    current = build(case, extraction)["fingerprint"]
    return {"reviewed": True, "stale": current != p.get("fingerprint")}


def blocker(case: Rec, extraction: Rec | None) -> str | None:
    """Gate 3: the broker must have reviewed the completed form, as it is now, before it can be submitted."""
    st = review_state(case, extraction)
    if not st["reviewed"]:
        return "Review the completed proposal form before submitting it"
    if st["stale"]:
        return "The proposal form changed after you reviewed it: review it again"
    return None


def _pdf_rel(case_id: str) -> str:
    return f"generated/proposals/{case_id}-proposal.pdf"


async def get(user: Rec, case_id: str) -> Rec:
    if is_customer(user):
        raise Forbidden("The proposal form is between your broker and the insurer.")
    store = get_store()
    case = await case_service.scoped_case(user, case_id)
    ext = case_service.latest_extraction(await store.read("extractions"), case)
    names = {u["id"]: u["displayName"] for u in await store.read("users")}
    p = case.get("proposal") or {}
    live = build(case, ext) if ext else None
    editing = case["status"] in PROPOSAL_STATUSES and is_broker(user)
    stale = bool(p.get("reviewedAt") and live and live["fingerprint"] != p.get("fingerprint"))
    return {
        "caseId": case_id, "form": live, "editable": editing,
        "submitted": p.get("snapshot") if p.get("submittedAt") or case["status"] not in PROPOSAL_STATUSES else None,
        "review": {"reviewedAt": p.get("reviewedAt"), "reviewedBy": names.get(p.get("reviewedBy") or ""), "stale": stale,
                   "submittedAt": p.get("submittedAt"), "hasPdf": bool(p.get("pdf"))},
    }


async def review(user: Rec, case_id: str) -> Rec:
    """The broker has read the completed form: freeze it as the version the insurer gets, and print it."""
    if not is_broker(user):
        raise Forbidden("The broker reviews the proposal form.")
    store = get_store()
    async with store.transaction(["cases", "extractions", "customers", "organisations", "audit"]) as tx:
        case = tx.get("cases", case_id)
        case_service.assert_can_see(user, case)
        if case["status"] not in PROPOSAL_STATUSES:
            raise ApiError("NOT_IN_PROPOSAL", "The proposal form can be reviewed while the case is at the proposal stage.", 409)
        ext = case_service.latest_extraction(tx.read("extractions"), case)
        if ext is None:
            raise ApiError("NO_EXTRACTION", "The documents have not been read yet.", 409)
        form = build(case, ext)
        missing = [r["label"] for s in form["sections"] for r in s["fields"] if r["missing"]]
        if missing:
            raise ApiError("PROPOSAL_INCOMPLETE", "Fill in what the insurer requires first: " + ", ".join(missing), 409)
        customer = tx.get("customers", case["customerId"])
        org = tx.get("organisations", case["organisationId"])
        now = iso_now()
        rel = _pdf_rel(case_id)
        from app.config import settings
        from app.pdf.documents import render_proposal
        render_proposal(settings.data_path / rel, case, form, customer, org,
                        reviewed_by=user.get("displayName") or user["id"], reviewed_at=now)
        record = {"reviewedAt": now, "reviewedBy": user["id"], "fingerprint": form["fingerprint"], "snapshot": form, "pdf": rel,
                  "submittedAt": None}
        case_state.append_timeline(tx, case_id, actor_user_id=user["id"], actor_role="broker", event="proposal_reviewed",
                                   label="Proposal form reviewed by the broker", meta={"fingerprint": form["fingerprint"]},
                                   patch={"proposal": record})
        tx.write_audit(action="proposal.review", entity_type="case", entity_id=case_id, summary="Proposal form reviewed",
                       before={"reviewedAt": (case.get("proposal") or {}).get("reviewedAt")},
                       after={"reviewedAt": now, "fingerprint": form["fingerprint"]})
    return await get(user, case_id)


def mark_submitted(case: Rec, now: str) -> Rec | None:
    """Gate 3 approved: the reviewed snapshot is what went to the insurer."""
    p = case.get("proposal")
    return {**p, "submittedAt": now} if p else None


async def pdf_path(user: Rec, case_id: str) -> tuple[Any, str]:
    if is_customer(user):
        raise Forbidden("The proposal form is between your broker and the insurer.")
    case = await case_service.scoped_case(user, case_id)
    rel = (case.get("proposal") or {}).get("pdf")
    from app.config import settings
    path = settings.data_path / rel if rel else None
    if not path or not path.exists():
        raise ApiError("NO_PROPOSAL_PDF", "The proposal form is printed when the broker reviews it.", 404)
    return path, f"{case_id}-proposal-form.pdf"

"""Field sets per document type (docs/04 §4) and the canonical field catalogue.

Each extraction prompt returns fields under that document's own names (`chassisNumber` on a
logbook, `vehicle.0.chassisNumber` on a proposal form). This module maps them onto ONE set of
canonical paths (`vehicle.chassisNo`) — the paths the OCR-review screen, the rating engine
and the case record all use — and supplies each field's label, group, type and whether it is
required or cross-checked.

Canonical group is one of: customer · vehicle · cover · drivers · history · premium · declaration.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any


@dataclass(frozen=True)
class FieldDef:
    path: str
    label: str
    group: str
    kind: str = "str"            # str | int | money | date | bool | enum
    required: bool = False
    cross: str | None = None     # cross-check name, when reconciled across documents


def _f(path: str, label: str, group: str, kind: str = "str", required: bool = False, cross: str | None = None) -> tuple[str, FieldDef]:
    return path, FieldDef(path, label, group, kind, required, cross)


CANON: dict[str, FieldDef] = dict([
    # customer
    _f("insured.fullName", "Insured name", "customer", required=True, cross="insuredName"),
    _f("insured.companyName", "Company name", "customer"),
    _f("insured.type", "Customer type", "customer"),
    _f("insured.kraPin", "KRA PIN / PAN", "customer", cross="kraPin"),
    _f("insured.nationalId", "National ID", "customer", cross="nationalId"),
    _f("insured.companyRegNo", "Company registration no.", "customer"),
    _f("insured.dateOfBirth", "Date of birth", "customer", "date"),
    _f("insured.sex", "Sex", "customer"),
    _f("insured.age", "Age", "customer", "int"),
    _f("insured.phone", "Mobile", "customer"),
    _f("insured.landline", "Landline", "customer"),
    _f("insured.email", "Email", "customer"),
    _f("insured.postalAddress", "Postal address", "customer"),
    _f("insured.postalCode", "Postal code", "customer"),
    _f("insured.town", "Town", "customer"),
    _f("insured.physicalAddress", "Physical address", "customer"),
    _f("insured.occupation", "Trade / occupation", "customer"),
    # vehicle
    _f("vehicle.vehicleType", "Vehicle type", "vehicle", "enum"),
    _f("vehicle.registrationNo", "Registration number", "vehicle", required=True, cross="registrationNumber"),
    _f("vehicle.make", "Make", "vehicle"),
    _f("vehicle.model", "Model", "vehicle"),
    _f("vehicle.bodyType", "Body type", "vehicle"),
    _f("vehicle.chassisNo", "Chassis number", "vehicle", required=True, cross="chassisNumber"),
    _f("vehicle.engineNo", "Engine number", "vehicle", required=True, cross="engineNumber"),
    _f("vehicle.yearOfManufacture", "Year of manufacture", "vehicle", "int", required=True, cross="yearOfManufacture"),
    _f("vehicle.yearOfFirstRegistration", "Year of first registration", "vehicle", "int"),
    _f("vehicle.cubicCapacity", "Engine capacity (cc)", "vehicle", "int", cross="cubicCapacity"),
    _f("vehicle.seatingCapacity", "Seating capacity", "vehicle", "int"),
    _f("vehicle.colour", "Colour", "vehicle"),
    _f("vehicle.fuelType", "Fuel type", "vehicle"),
    _f("vehicle.registrationDate", "Registration date", "vehicle", "date"),
    _f("vehicle.datePurchased", "Date purchased", "vehicle", "date"),
    _f("vehicle.ownerName", "Logbook owner", "vehicle"),
    _f("vehicle.ownerPin", "Logbook owner PIN", "vehicle"),
    _f("vehicle.ownerAddress", "Logbook owner address", "vehicle"),
    _f("vehicle.previousOwnerName", "Previous owner", "vehicle"),
    _f("vehicle.logbookNumber", "Logbook certificate no.", "vehicle"),
    _f("vehicle.tareWeight", "Tare weight (kg)", "vehicle", "int"),
    _f("vehicle.grossWeight", "Gross weight (kg)", "vehicle", "int"),
    _f("vehicle.antiTheftDevice", "Anti-theft device", "vehicle"),
    _f("vehicle.trackingSystem", "Tracking system", "vehicle"),
    _f("vehicle.overnightParking", "Overnight parking", "vehicle", "enum"),
    _f("vehicle.financierInterest", "Financier / encumbrance", "vehicle"),
    _f("vehicle.registeredInProposerName", "Registered in proposer's name", "vehicle", "bool"),
    _f("vehicle.isLeftHandDrive", "Left-hand drive", "vehicle", "bool"),
    _f("vehicle.isReconditionedImport", "Reconditioned import", "vehicle", "bool"),
    _f("vehicle.importOrigin", "Import origin", "vehicle"),
    _f("vehicle.certificateNumber", "Certificate number", "vehicle"),
    # cover
    _f("cover.type", "Cover type", "cover", "enum", required=True, cross="coverType"),
    _f("cover.periodFrom", "Period from", "cover", "date", required=True, cross="periodFrom"),
    _f("cover.periodTo", "Period to", "cover", "date", required=True, cross="periodTo"),
    _f("cover.sumInsured", "Sum insured", "cover", "money", required=True, cross="sumInsured"),
    _f("valuation.marketValue", "Market value (valuation)", "cover", "money"),
    _f("valuation.forcedSaleValue", "Forced-sale value (valuation)", "cover", "money"),
    _f("valuation.valuationDate", "Valuation date", "cover", "date"),
    _f("valuation.valuerName", "Valuer", "cover"),
    # life: the proposer as the life assured
    _f("insured.maritalStatus", "Marital status", "customer"),
    _f("insured.nationality", "Nationality", "customer"),
    _f("insured.employer", "Employer", "customer"),
    _f("insured.annualIncome", "Annual income", "customer", "money"),
    # life: the plan
    _f("life.planType", "Plan type", "plan", "enum", cross="planType"),
    _f("life.sumAssured", "Sum assured", "plan", "money", cross="sumAssured"),
    _f("life.termYears", "Term (years)", "plan", "int"),
    _f("life.premiumFrequency", "Premium frequency", "plan"),
    _f("life.commencementDate", "Commencement date", "plan", "date"),
    _f("life.policyNumber", "Existing policy number", "plan"),
    _f("life.renewalDate", "Renewal date", "plan", "date"),
    _f("life.premiumDue", "Premium due", "plan", "money"),
    _f("life.reinstatement", "Reinstatement of a lapsed policy", "plan", "bool"),
    # life: health and lifestyle declared by the proposer
    _f("life.heightCm", "Height (cm)", "health", "int", cross="heightCm"),
    _f("life.weightKg", "Weight (kg)", "health", "int", cross="weightKg"),
    _f("life.smoker", "Smoker", "health", "bool"),
    _f("life.alcohol", "Alcohol", "health"),
    _f("life.hazardousPursuits", "Hazardous pursuits", "health"),
    _f("life.existingConditions", "Existing conditions", "health"),
    _f("life.currentMedication", "Current medication", "health"),
    _f("life.familyHistory", "Family history", "health"),
    _f("life.previouslyDeclined", "Previously declined or rated up", "health", "bool"),
    _f("life.healthChange", "Change in health since last renewal", "health", "bool"),
    # life: beneficiaries (the first three are catalogued; more fall through to the generic path)
    _f("beneficiaries.0.fullName", "Beneficiary 1: name", "beneficiaries"),
    _f("beneficiaries.0.relationship", "Beneficiary 1: relationship", "beneficiaries"),
    _f("beneficiaries.0.share", "Beneficiary 1: share (%)", "beneficiaries", "int"),
    _f("beneficiaries.0.dateOfBirth", "Beneficiary 1: date of birth", "beneficiaries", "date"),
    _f("beneficiaries.0.idNumber", "Beneficiary 1: ID number", "beneficiaries"),
    _f("beneficiaries.1.fullName", "Beneficiary 2: name", "beneficiaries"),
    _f("beneficiaries.1.relationship", "Beneficiary 2: relationship", "beneficiaries"),
    _f("beneficiaries.1.share", "Beneficiary 2: share (%)", "beneficiaries", "int"),
    _f("beneficiaries.1.dateOfBirth", "Beneficiary 2: date of birth", "beneficiaries", "date"),
    _f("beneficiaries.1.idNumber", "Beneficiary 2: ID number", "beneficiaries"),
    # life: medical examination
    _f("medical.examDate", "Examination date", "medical", "date"),
    _f("medical.examinerName", "Examining doctor", "medical"),
    _f("medical.facility", "Facility", "medical"),
    _f("medical.heightCm", "Height measured (cm)", "medical", "int", cross="heightCm"),
    _f("medical.weightKg", "Weight measured (kg)", "medical", "int", cross="weightKg"),
    _f("medical.bmi", "BMI", "medical"),
    _f("medical.bloodPressure", "Blood pressure", "medical"),
    _f("medical.pulse", "Pulse", "medical"),
    _f("medical.urinalysis", "Urinalysis", "medical"),
    _f("medical.conditionsFound", "Conditions found", "medical"),
    _f("medical.recommendation", "Examiner's recommendation", "medical"),
    # supporting documents (both products)
    _f("driver.licenceNumber", "Driving licence number", "drivers"),
    _f("driver.licenceClass", "Licence class", "drivers"),
    _f("driver.licenceIssued", "Licence issued", "drivers", "date"),
    _f("driver.licenceExpiry", "Licence expiry", "drivers", "date"),
    _f("addressProof.documentType", "Address proof: document", "customer"),
    _f("addressProof.issuer", "Address proof: issued by", "customer"),
    _f("addressProof.date", "Address proof: document date", "customer", "date"),
    _f("purchase.seller", "Seller / dealer", "vehicle"),
    _f("purchase.buyerName", "Buyer named on the bill", "vehicle"),
    _f("purchase.invoiceNumber", "Bill number", "vehicle"),
    _f("purchase.price", "Purchase price", "vehicle", "money"),
    _f("vehicle.permitNumber", "Permit / fitness certificate number", "vehicle"),
    _f("vehicle.permitType", "Permit type", "vehicle"),
    _f("vehicle.permitExpiry", "Permit expiry", "vehicle", "date"),
    _f("insured.placeOfBirth", "Place of birth", "customer"),
    _f("insured.fatherName", "Father's name", "customer"),
    _f("insured.motherName", "Mother's name", "customer"),
    _f("insured.birthCertificateNo", "Birth certificate number", "customer"),
    _f("income.monthlyGross", "Monthly gross pay", "customer", "money"),
    _f("income.monthlyNet", "Monthly net pay", "customer", "money"),
    _f("income.monthsCovered", "Payslips provided (months)", "customer", "int"),
    _f("income.payPeriods", "Pay periods covered", "customer"),
    # declaration
    _f("declaration.signaturePresent", "Declaration signed", "declaration", "bool"),
    _f("declaration.date", "Declaration date", "declaration", "date"),
])

# Fields whose absence blocks completeness (drives `mandatoryFieldsMissing`) and the weighting ×2
# for fields that drive rating (docs/04 §4).
REQUIRED_PATHS = [p for p, d in CANON.items() if d.required]          # Motor
RATING_DRIVERS = {"cover.sumInsured", "cover.type", "vehicle.registrationNo", "vehicle.yearOfManufacture"}

# Life: what must be on the file before the proposal can go to the underwriter.
LIFE_REQUIRED_NEW = ["insured.fullName", "insured.dateOfBirth", "life.planType", "life.sumAssured", "income.monthlyGross"]
LIFE_REQUIRED_RENEWAL = ["insured.fullName", "life.policyNumber", "life.renewalDate"]
LIFE_RATING_DRIVERS = {"life.sumAssured", "life.planType", "insured.dateOfBirth"}


def required_paths(product: str = "MOTOR_PRIVATE", business_type: str = "new_business") -> list[str]:
    if product == "LIFE":
        return list(LIFE_REQUIRED_RENEWAL if business_type == "renewal" else LIFE_REQUIRED_NEW)
    return list(REQUIRED_PATHS)


def rating_drivers(product: str = "MOTOR_PRIVATE") -> set[str]:
    return set(LIFE_RATING_DRIVERS) if product == "LIFE" else set(RATING_DRIVERS)

# Fields the cross-check prompt reconciles → canonical paths that feed each one.
CROSS_FIELDS: dict[str, list[str]] = {
    "registrationNumber": ["vehicle.registrationNo"],
    "chassisNumber": ["vehicle.chassisNo"],
    "engineNumber": ["vehicle.engineNo"],
    "kraPin": ["insured.kraPin", "vehicle.ownerPin"],
    "nationalId": ["insured.nationalId"],
    "insuredName": ["insured.fullName"],
    "makeModel": ["vehicle.make", "vehicle.model"],
    "yearOfManufacture": ["vehicle.yearOfManufacture"],
    "cubicCapacity": ["vehicle.cubicCapacity"],
    "sumInsured": ["cover.sumInsured", "valuation.marketValue"],
    "periodFrom": ["cover.periodFrom"],
    "periodTo": ["cover.periodTo"],
    "coverType": ["cover.type"],
    # life
    "dateOfBirth": ["insured.dateOfBirth"],
    "sumAssured": ["life.sumAssured"],
    "planType": ["life.planType"],
    "heightCm": ["life.heightCm", "medical.heightCm"],
    "weightKg": ["life.weightKg", "medical.weightKg"],
}
# The single canonical field each cross-checked name resolves onto. `makeModel` is anchored on
# vehicle.model for display of a mismatch only — its resolved value is never written back
# (the case keeps make and model separately).
CROSS_CANON: dict[str, str] = {
    "registrationNumber": "vehicle.registrationNo", "chassisNumber": "vehicle.chassisNo", "engineNumber": "vehicle.engineNo",
    "kraPin": "insured.kraPin", "nationalId": "insured.nationalId", "insuredName": "insured.fullName",
    "makeModel": "vehicle.model", "yearOfManufacture": "vehicle.yearOfManufacture", "cubicCapacity": "vehicle.cubicCapacity",
    "sumInsured": "cover.sumInsured", "periodFrom": "cover.periodFrom", "periodTo": "cover.periodTo", "coverType": "cover.type",
    "dateOfBirth": "insured.dateOfBirth", "sumAssured": "life.sumAssured", "planType": "life.planType",
    "heightCm": "life.heightCm", "weightKg": "life.weightKg",
}
# Source authority when documents disagree (docs/10 cross_check_fields). First match wins.
AUTHORITY: dict[str, list[str]] = {
    "registrationNumber": ["logbook"], "chassisNumber": ["logbook"], "engineNumber": ["logbook"], "makeModel": ["logbook"],
    "yearOfManufacture": ["logbook"], "cubicCapacity": ["logbook"], "kraPin": ["kra_pin"], "nationalId": ["national_id"],
    "insuredName": ["national_id", "driving_licence", "birth_certificate"], "sumInsured": ["valuation", "risk_note", "proposal_form"],
    "periodFrom": ["proposal_form", "risk_note"], "periodTo": ["proposal_form", "risk_note"],
    "coverType": ["proposal_form", "risk_note"],
    "dateOfBirth": ["national_id", "birth_certificate", "driving_licence", "medical_report"], "heightCm": ["medical_report"], "weightKg": ["medical_report"],
    "sumAssured": ["life_proposal_form", "life_renewal_form"], "planType": ["life_proposal_form", "life_renewal_form"],
}

# Document category → the extraction prompt that reads it (docs/10 §1). Categories without a
# prompt (anti_theft, prior_policy, other) are recorded on the checklist but not extracted.
EXTRACTOR: dict[str, str] = {
    "proposal_form": "extract_proposal_form",
    "risk_note": "extract_risk_note",
    "logbook": "extract_logbook",
    "kra_pin": "extract_identity",
    "national_id": "extract_identity",
    "valuation": "extract_valuation",
    "life_proposal_form": "extract_life_proposal",
    "life_renewal_form": "extract_life_proposal",
    "medical_report": "extract_medical_report",
    "driving_licence": "extract_supporting_document",
    "address_proof": "extract_supporting_document",
    "purchase_bill": "extract_supporting_document",
    "commercial_permit": "extract_supporting_document",
    "birth_certificate": "extract_supporting_document",
    "income_proof": "extract_supporting_document",
}

# Document category → checklist key.
CHECKLIST_KEY: dict[str, str] = {
    "proposal_form": "proposal_form", "risk_note": "risk_note", "logbook": "logbook", "kra_pin": "kyc_id",
    "national_id": "kyc_id", "address_proof": "address_proof", "purchase_bill": "purchase_bill",
    "commercial_permit": "commercial_permit", "birth_certificate": "birth_certificate", "income_proof": "income_proof", "valuation": "valuation", "anti_theft": "anti_theft", "prior_policy": "prior_policy",
    "police_abstract": "police_abstract", "damage_photo": "damage_photos", "repair_quotation": "repair_quotation",
    "driving_licence": "driving_licence", "life_proposal_form": "life_proposal_form",
    "life_renewal_form": "life_renewal_form", "medical_report": "medical_report", "beneficiary_form": "beneficiary_form",
    "bank_mandate": "bank_mandate",
}

CATEGORY_LABEL = {
    "proposal_form": "Proposal form", "risk_note": "Risk note", "logbook": "Registration certificate (RC)", "valuation": "Valuation report",
    "anti_theft": "Anti-theft certificate", "kra_pin": "KRA PIN / PAN card", "national_id": "National ID / Aadhaar",
    "address_proof": "Address proof", "purchase_bill": "Bill of purchase", "commercial_permit": "Operating permit",
    "birth_certificate": "Birth certificate", "income_proof": "Payslips",
    "prior_policy": "Prior policy", "police_abstract": "Police abstract", "damage_photo": "Damage photo",
    "repair_quotation": "Repair quotation", "driving_licence": "Driving licence", "other": "Other document",
    "unreadable": "Unreadable",
    "life_proposal_form": "Life proposal form", "life_renewal_form": "Renewal notice", "medical_report": "Medical report",
    "beneficiary_form": "Beneficiary form", "bank_mandate": "Premium mandate",
}

# ---------------------------------------------------------------------------
# Raw → canonical mapping, per extraction prompt
# ---------------------------------------------------------------------------

_PROPOSAL = {
    "proposer.fullName": "insured.fullName", "proposer.companyName": "insured.companyName",
    "proposer.postalAddress": "insured.postalAddress", "proposer.postalCode": "insured.postalCode",
    "proposer.town": "insured.town", "proposer.telephoneMobile": "insured.phone",
    "proposer.telephoneLandline": "insured.landline", "proposer.tradeOrBusiness": "insured.occupation",
    "proposer.email": "insured.email", "proposer.kraPin": "insured.kraPin", "proposer.nationalId": "insured.nationalId",
    "proposer.physicalAddress": "insured.physicalAddress", "proposer.age": "insured.age",
    "proposer.periodFrom": "cover.periodFrom", "proposer.periodTo": "cover.periodTo", "proposer.policyType": "cover.type",
    "vehicle.0.registrationMarks": "vehicle.registrationNo", "vehicle.0.makeAndModel": "@makeModel",
    "vehicle.0.bodyType": "vehicle.bodyType", "vehicle.0.engineNumber": "vehicle.engineNo",
    "vehicle.0.chassisNumber": "vehicle.chassisNo", "vehicle.0.yearOfManufacture": "vehicle.yearOfManufacture",
    "vehicle.0.cubicCapacity": "vehicle.cubicCapacity", "vehicle.0.seatingCapacity": "vehicle.seatingCapacity",
    "vehicle.0.datePurchased": "vehicle.datePurchased", "vehicle.0.estimatedValueIncludingAccessories": "cover.sumInsured",
    "vehicle.0.antiTheftDeviceDetails": "vehicle.antiTheftDevice", "vehicle.0.trackingSystemDetails": "vehicle.trackingSystem",
    "vehicle.0.overnightParking": "vehicle.overnightParking", "vehicle.0.isLeftHandDrive": "vehicle.isLeftHandDrive",
    "vehicle.0.isReconditionedImport": "vehicle.isReconditionedImport", "vehicle.0.importOrigin": "vehicle.importOrigin",
    "ownership.financierInterest": "vehicle.financierInterest",
    "ownership.registeredInProposerName": "vehicle.registeredInProposerName",
}
_RISK_NOTE = {
    "customer.insuredName": "insured.fullName", "customer.insuredType": "insured.type", "customer.kraPin": "insured.kraPin",
    "customer.postalAddress": "insured.postalAddress", "customer.town": "insured.town", "customer.telephone": "insured.phone",
    "customer.email": "insured.email",
    "vehicles.0.registrationNumber": "vehicle.registrationNo", "vehicles.0.makeModel": "@makeModel",
    "vehicles.0.engineNumber": "vehicle.engineNo", "vehicles.0.chassisNumber": "vehicle.chassisNo",
    "vehicles.0.cubicCapacity": "vehicle.cubicCapacity", "vehicles.0.yearOfManufacture": "vehicle.yearOfManufacture",
    "vehicles.0.seatingCapacity": "vehicle.seatingCapacity", "vehicles.0.sumInsured": "cover.sumInsured",
    "vehicles.0.certificateNumber": "vehicle.certificateNumber",
    "schedule.periodFrom": "cover.periodFrom", "schedule.periodTo": "cover.periodTo", "schedule.scopeOfCover": "cover.type",
}
_LOGBOOK = {
    "registrationNumber": "vehicle.registrationNo", "chassisNumber": "vehicle.chassisNo", "engineNumber": "vehicle.engineNo",
    "make": "vehicle.make", "model": "vehicle.model", "bodyType": "vehicle.bodyType",
    "yearOfManufacture": "vehicle.yearOfManufacture", "yearOfFirstRegistration": "vehicle.yearOfFirstRegistration",
    "cubicCapacity": "vehicle.cubicCapacity", "fuelType": "vehicle.fuelType", "seatingCapacity": "vehicle.seatingCapacity",
    "colour": "vehicle.colour", "registeredOwnerName": "vehicle.ownerName", "registeredOwnerPin": "vehicle.ownerPin",
    "registeredOwnerAddress": "vehicle.ownerAddress", "previousOwnerName": "vehicle.previousOwnerName",
    "registrationDate": "vehicle.registrationDate", "certificateNumber": "vehicle.logbookNumber",
    "tareWeight": "vehicle.tareWeight", "grossWeight": "vehicle.grossWeight", "encumbrance": "vehicle.financierInterest",
}
_KRA = {
    "pin": "insured.kraPin", "taxpayerName": "insured.fullName", "taxpayerType": "insured.type", "email": "insured.email",
    "mobileNumber": "insured.phone", "postalAddress": "insured.postalAddress", "physicalAddress": "insured.physicalAddress",
}
_NATIONAL_ID = {
    "idNumber": "insured.nationalId", "fullName": "insured.fullName", "dateOfBirth": "insured.dateOfBirth",
    "sex": "insured.sex", "companyName": "insured.fullName", "registrationNumber": "insured.companyRegNo",
}
_VALUATION = {
    "marketValue": "valuation.marketValue", "forcedSaleValue": "valuation.forcedSaleValue",
    "valuationDate": "valuation.valuationDate", "valuerName": "valuation.valuerName",
    "registrationNumber": "vehicle.registrationNo", "makeModel": "@makeModel", "chassisNumber": "vehicle.chassisNo",
    "engineNumber": "vehicle.engineNo", "yearOfManufacture": "vehicle.yearOfManufacture", "cubicCapacity": "vehicle.cubicCapacity",
    "colour": "vehicle.colour",
}
_LIFE_PROPOSAL = {
    "proposer.fullName": "insured.fullName", "proposer.dateOfBirth": "insured.dateOfBirth", "proposer.sex": "insured.sex",
    "proposer.maritalStatus": "insured.maritalStatus", "proposer.nationality": "insured.nationality",
    "proposer.nationalId": "insured.nationalId", "proposer.kraPin": "insured.kraPin", "proposer.occupation": "insured.occupation",
    "proposer.employer": "insured.employer", "proposer.annualIncome": "insured.annualIncome",
    "proposer.telephoneMobile": "insured.phone", "proposer.email": "insured.email",
    "proposer.postalAddress": "insured.postalAddress", "proposer.postalCode": "insured.postalCode",
    "proposer.town": "insured.town", "proposer.physicalAddress": "insured.physicalAddress",
    "plan.planType": "life.planType", "plan.sumAssured": "life.sumAssured", "plan.termYears": "life.termYears",
    "plan.premiumFrequency": "life.premiumFrequency", "plan.commencementDate": "life.commencementDate",
    "lifestyle.heightCm": "life.heightCm", "lifestyle.weightKg": "life.weightKg", "lifestyle.smoker": "life.smoker",
    "lifestyle.alcohol": "life.alcohol", "lifestyle.hazardousPursuits": "life.hazardousPursuits",
    "health.existingConditions": "life.existingConditions", "health.currentMedication": "life.currentMedication",
    "health.familyHistory": "life.familyHistory", "health.previouslyDeclined": "life.previouslyDeclined",
    "renewal.policyNumber": "life.policyNumber", "renewal.renewalDate": "life.renewalDate",
    "renewal.premiumDue": "life.premiumDue", "renewal.healthChange": "life.healthChange",
    "renewal.reinstatement": "life.reinstatement",
    "declaration.signaturePresent": "declaration.signaturePresent", "declaration.date": "declaration.date",
}
_MEDICAL = {
    "patient.fullName": "insured.fullName", "patient.dateOfBirth": "insured.dateOfBirth", "patient.nationalId": "insured.nationalId",
    "exam.examDate": "medical.examDate", "exam.examinerName": "medical.examinerName", "exam.facility": "medical.facility",
    "exam.heightCm": "medical.heightCm", "exam.weightKg": "medical.weightKg", "exam.bmi": "medical.bmi",
    "exam.bloodPressure": "medical.bloodPressure", "exam.pulse": "medical.pulse", "exam.urinalysis": "medical.urinalysis",
    "exam.conditionsFound": "medical.conditionsFound", "exam.recommendation": "medical.recommendation",
}
_DRIVING_LICENCE = {
    "licenceNumber": "driver.licenceNumber", "holderName": "insured.fullName", "dateOfBirth": "insured.dateOfBirth",
    "licenceClass": "driver.licenceClass", "issueDate": "driver.licenceIssued", "expiryDate": "driver.licenceExpiry",
}
_ADDRESS_PROOF = {
    "holderName": "insured.fullName", "address": "insured.physicalAddress", "documentType": "addressProof.documentType",
    "issuer": "addressProof.issuer", "documentDate": "addressProof.date",
}
_PURCHASE_BILL = {
    "sellerName": "purchase.seller", "buyerName": "purchase.buyerName", "invoiceNumber": "purchase.invoiceNumber",
    "invoiceDate": "vehicle.datePurchased", "purchasePrice": "purchase.price", "registrationNumber": "vehicle.registrationNo",
    "chassisNumber": "vehicle.chassisNo", "engineNumber": "vehicle.engineNo", "makeModel": "@makeModel",
    "yearOfManufacture": "vehicle.yearOfManufacture",
}
_PERMIT = {
    "permitNumber": "vehicle.permitNumber", "permitType": "vehicle.permitType", "expiryDate": "vehicle.permitExpiry",
    "registrationNumber": "vehicle.registrationNo", "ownerName": "vehicle.ownerName",
}
_BIRTH_CERT = {
    "fullName": "insured.fullName", "dateOfBirth": "insured.dateOfBirth", "placeOfBirth": "insured.placeOfBirth",
    "fatherName": "insured.fatherName", "motherName": "insured.motherName", "certificateNumber": "insured.birthCertificateNo",
    "sex": "insured.sex",
}
_INCOME = {
    "employeeName": "insured.fullName", "employer": "insured.employer", "monthlyGross": "income.monthlyGross",
    "monthlyNet": "income.monthlyNet", "monthsCovered": "income.monthsCovered", "payPeriods": "income.payPeriods",
    "kraPin": "insured.kraPin", "occupation": "insured.occupation",
}
SOURCE_MAP: dict[str, dict[str, str]] = {
    "driving_licence": _DRIVING_LICENCE, "address_proof": _ADDRESS_PROOF, "purchase_bill": _PURCHASE_BILL,
    "commercial_permit": _PERMIT, "birth_certificate": _BIRTH_CERT, "income_proof": _INCOME,
    "proposal_form": _PROPOSAL, "risk_note": _RISK_NOTE, "logbook": _LOGBOOK,
    "kra_pin": _KRA, "national_id": _NATIONAL_ID, "valuation": _VALUATION,
    "life_proposal_form": _LIFE_PROPOSAL, "life_renewal_form": _LIFE_PROPOSAL, "medical_report": _MEDICAL,
}
# Life forms list beneficiaries as `beneficiaries.N.field`; the catalogue uses the same paths.

# Groups for paths with no explicit catalogue entry, by raw prefix.
_PREFIX_GROUP = {
    "proposer": "customer", "customer": "customer", "vehicle": "vehicle", "vehicles": "vehicle", "ownership": "vehicle",
    "drivers": "drivers", "driversAndExtras": "drivers", "use": "cover", "extraBenefits": "cover", "schedule": "cover",
    "limitsOfLiability": "cover", "excesses": "cover", "clausesAndConditions": "cover", "history": "history",
    "premiumComputation": "premium", "leviesAndDuties": "premium", "totals": "premium", "declaration": "declaration",
    "issue": "declaration", "valuation": "cover",
    "plan": "plan", "lifestyle": "health", "health": "health", "beneficiaries": "beneficiaries", "renewal": "plan",
    "patient": "customer", "exam": "medical",
}
_MONEY_HINT = re.compile(r"(value|premium|amount|total|levy|duty|subtotal|sumInsured|sumAssured|limit|cost|price|income)", re.I)
_DATE_HINT = re.compile(r"(date|period(from|to)|dob)$|^date", re.I)
_INT_NAMES = {"age", "seatingCapacity", "cubicCapacity", "yearOfManufacture", "yearOfFirstRegistration", "heightCm",
              "weightKg", "termYears", "share"}
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def humanize(raw: str) -> str:
    last = raw.split(".")[-1] if not raw.split(".")[-1].isdigit() else raw.split(".")[-2]
    return _CAMEL.sub(" ", last).strip().capitalize()


def resolve_def(doc_type: str, raw_path: str) -> tuple[FieldDef, str | None]:
    """→ (canonical field definition, special-handling marker like '@makeModel')."""
    mapped = SOURCE_MAP.get(doc_type, {}).get(raw_path)
    special = None
    if mapped and mapped.startswith("@"):
        special, mapped = mapped, "vehicle.make"
    if mapped and mapped in CANON:
        return CANON[mapped], special
    # Generic: keep the raw path, derive group/label/kind.
    top = raw_path.split(".")[0]
    default_group = {"logbook": "vehicle", "kra_pin": "customer", "national_id": "customer", "medical_report": "medical",
                     "life_proposal_form": "plan", "life_renewal_form": "plan"}.get(doc_type, "cover")
    group = _PREFIX_GROUP.get(top, default_group)
    last = raw_path.split(".")[-1]
    kind = ("int" if last in _INT_NAMES else "money" if _MONEY_HINT.search(raw_path)
            else "date" if _DATE_HINT.search(last) else "str")
    # Bare names from single-purpose documents get their owner as a prefix: dateOfIssue → insured.dateOfIssue.
    prefix = {"logbook": "vehicle", "kra_pin": "insured", "national_id": "insured", "valuation": "valuation", "birth_certificate": "insured", "income_proof": "income"}.get(doc_type)
    if prefix and "." not in raw_path:
        raw_path = f"{prefix}.{raw_path}"
        group = {"insured": "customer", "vehicle": "vehicle", "valuation": "cover", "income": "customer"}[prefix]
    label = humanize(raw_path)
    idx = re.search(r"\.([1-9]\d*)\.", raw_path)                      # second+ vehicle / driver
    if idx:
        head = raw_path.split(".")[0]
        owner = "Beneficiary" if head == "beneficiaries" else head.rstrip("s").title()
        label = f"{label} ({owner} {int(idx.group(1)) + 1})"
    return FieldDef(raw_path, label, group, kind), special


# ---------------------------------------------------------------------------
# Typing and normalisation
# ---------------------------------------------------------------------------

_TRUE = {"true", "yes", "y", "1"}
_FALSE = {"false", "no", "n", "0"}


def coerce(value: str | None, kind: str) -> Any:
    """Turn the model's string value into a typed value. Never invents: unparseable → keep the string."""
    if value is None:
        return None
    v = value.strip()
    if v == "":
        return None
    if kind == "bool":
        return True if v.lower() in _TRUE else False if v.lower() in _FALSE else v
    if kind in ("int", "money"):
        digits = re.sub(r"[,\s]|kes|kshs?\.?", "", v, flags=re.I)
        if re.fullmatch(r"-?\d+(\.\d+)?", digits):
            f = float(digits)
            return int(f) if f == int(f) else f
        return v
    if kind == "date":
        return to_iso_date(v) or v
    return v


def to_iso_date(v: str) -> str | None:
    v = v.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return v
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", v)   # DD/MM/YYYY (Kenyan order)
    if m:
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
        y += 2000 if y < 100 else 0
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            return None
    for fmt in ("%d %b %Y", "%d %B %Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(v, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def split_make_model(v: str) -> tuple[str, str]:
    parts = v.strip().split(None, 1)
    return (parts[0], parts[1]) if len(parts) == 2 else (parts[0] if parts else "", "")


# ---- comparison normalisation for cross-checking ----------------------------

CONFUSABLE = {frozenset(p) for p in [("0", "O"), ("1", "I"), ("1", "L"), ("5", "S"), ("8", "B"), ("2", "Z"), ("6", "G")]}


def _alnum(v: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", v).upper()


def normalise(cross: str, v: Any) -> str:
    if v is None:
        return ""
    s = str(v)
    if cross in ("registrationNumber", "chassisNumber", "engineNumber", "kraPin", "nationalId"):
        return _alnum(s)
    if cross == "dateOfBirth":
        return to_iso_date(s) or s
    if cross == "planType":
        return _alnum(s)
    if cross == "insuredName":
        return " ".join(sorted(re.sub(r"[^A-Za-z0-9 ]", "", s).upper().split()))
    if cross == "makeModel":
        return _alnum(s)
    if cross in ("yearOfManufacture", "cubicCapacity", "sumInsured", "sumAssured", "heightCm", "weightKg"):
        return re.sub(r"\D", "", s.split(".")[0])
    if cross in ("periodFrom", "periodTo"):
        return to_iso_date(s) or s
    return s.strip().lower()


def classify_difference(cross: str, a: Any, b: Any) -> str:
    """identical | formatting | name_order | transcription | substantive  (deterministic)."""
    if a in (None, "") or b in (None, ""):
        return "missing"
    if str(a) == str(b):
        return "identical"
    na, nb = normalise(cross, a), normalise(cross, b)
    if na == nb:
        if cross == "insuredName" and _alnum(str(a)) != _alnum(str(b)) and sorted(str(a).upper().split()) == sorted(str(b).upper().split()):
            return "name_order" if str(a).upper().split() != str(b).upper().split() else "formatting"
        return "formatting"
    if cross == "insuredName" and sorted(na.split()) == sorted(nb.split()):
        return "name_order"
    if len(na) == len(nb) and na:
        diffs = [(x, y) for x, y in zip(na, nb, strict=True) if x != y]
        # Up to two positions differ, and every difference is a known confusable pair (8/B, 0/O …).
        if 1 <= len(diffs) <= 2 and all(frozenset(d) in CONFUSABLE for d in diffs):
            return "transcription"
    return "substantive"

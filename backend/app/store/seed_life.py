"""Life cases for the demo data: one at every stage of the journey, so Life can be shown beside Motor.

Built through the app's own services, never by hand: the checklist (`case_service.compute_checklist`), validation
(`validation_service.evaluate`), the Life rating engine (`rating_rules.build_life_options`), the policy record
(`policy_service.build_policy`) and the proposal form (`proposal_service`). Every premium, loading, blocker and flag on
screen is the engine's own figure.

These cases are generated after all the Motor data, so every Motor reference stays the same. None belongs to the
customer login (Ameya Chauhan, CUS-1001): that account is kept clean for the live demo.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.ai.field_sets import CANON
from app.money import inr, rs
from app.products import LIFE_PLAN_LABEL

if TYPE_CHECKING:
    from app.store.seed import _Seeder

Rec = dict[str, Any]

BROKER, UW = "USR-001", "USR-003"

# One case per stage. Ages follow the customers' dates of birth (Achieng 31, Otieno 47, Njeri 38, Mutua 43, Wanjiru 40,
# Fatuma 36, Kiprotich 51).
LIFE_CASES: list[Rec] = [
    {  # a fresh application from the customer portal, waiting for the broker to read it
        "status": "submitted_to_broker",
        "cust": "CUS-1006",
        "plan": "term",
        "sa": 7_500_000,
        "term": 25,
        "freq": "monthly",
        "riders": ["accidental_death"],
        "created": 0.15,
        "channel": "customer_portal",
        "employer": "Safaricom PLC",
        "gross": 245_000,
        "net": 188_400,
        "marital": "Single",
        "height": 165,
        "weight": 61,
        "smoker": False,
        "alcohol": "Occasional",
        "conditions": "None",
        "medication": "None",
        "family": "Father: type 2 diabetes, diagnosed at 58",
        "bens": [("Janet Ouma", "Parent", 60), ("Brian Ouma", "Sibling", 40)],
        "bp": "118/76",
    },
    {  # read and confirmed; the broker completes and reviews the proposal form at gate 3
        "status": "proposal_review",
        "cust": "CUS-1003",
        "plan": "endowment",
        "sa": 2_500_000,
        "term": 15,
        "freq": "annual",
        "riders": [],
        "created": 2.6,
        "channel": "broker_upload",
        "employer": "Kisumu County Government",
        "gross": 210_000,
        "net": 158_900,
        "marital": "Married",
        "height": 176,
        "weight": 82,
        "smoker": False,
        "alcohol": "Occasional",
        "conditions": "None",
        "medication": "None",
        "family": "No significant history",
        "bens": [("Grace Odhiambo", "Spouse", 50), ("Daniel Odhiambo", "Child", 50)],
    },
    {  # in the insurer's pool: a large sum assured, so a checker will be needed (LF-UW-05)
        "status": "underwriting_pool",
        "cust": "CUS-1008",
        "plan": "term",
        "sa": 15_000_000,
        "term": 30,
        "freq": "annual",
        "riders": ["critical_illness"],
        "created": 3.4,
        "channel": "customer_portal",
        "sla_minutes": 110,
        "employer": "Mwangi & Associates Advocates",
        "gross": 620_000,
        "net": 452_000,
        "marital": "Married",
        "height": 168,
        "weight": 64,
        "smoker": False,
        "alcohol": "Occasional",
        "conditions": "None",
        "medication": "None",
        "family": "Mother: breast cancer at 61",
        "bens": [("David Mwangi", "Spouse", 70), ("Wanjiku Mwangi", "Child", 30)],
        "bp": "122/80",
    },
    {  # picked up by the underwriter: a declared smoker on blood-pressure medication, so the engine loads it (LF-LOAD-01/03)
        "status": "underwriting_review",
        "cust": "CUS-1007",
        "plan": "education",
        "sa": 2_000_000,
        "term": 15,
        "freq": "quarterly",
        "riders": ["waiver_of_premium"],
        "created": 2.9,
        "channel": "broker_upload",
        "sla_minutes": 75,
        "employer": "Teachers Service Commission",
        "gross": 128_000,
        "net": 97_600,
        "marital": "Married",
        "height": 172,
        "weight": 86,
        "smoker": True,
        "alcohol": "Weekly, 4 to 6 units",
        "conditions": "Hypertension, diagnosed 2022, controlled",
        "medication": "Amlodipine 5 mg daily",
        "family": "Father: hypertension",
        "bens": [("Mwende Kilonzo", "Child", 100)],
    },
    {  # the insurer has priced it and the broker has sent it: waiting for the customer to choose
        "status": "awaiting_customer_quote",
        "cust": "CUS-1002",
        "plan": "term",
        "sa": 5_000_000,
        "term": 20,
        "freq": "monthly",
        "riders": [],
        "created": 4.2,
        "channel": "customer_portal",
        "employer": "Goodlife Pharmacy Ltd",
        "gross": 185_000,
        "net": 141_700,
        "marital": "Married",
        "height": 163,
        "weight": 66,
        "smoker": False,
        "alcohol": "None",
        "conditions": "None",
        "medication": "None",
        "family": "No significant history",
        "bens": [("Peter Kamau", "Spouse", 100)],
    },
    {  # issued through the portal; the customer paid APA and APA paid the broker's payout
        "status": "policy_active",
        "cust": "CUS-1004",
        "plan": "whole_life",
        "sa": 2_000_000,
        "term": None,
        "freq": "annual",
        "riders": [],
        "created": 24.0,
        "issued": 20.0,
        "dn": ("settled", "upi", "bank_transfer"),
        "channel": "broker_upload",
        "employer": "Nyali Freight Forwarders",
        "gross": 165_000,
        "net": 126_300,
        "marital": "Married",
        "height": 160,
        "weight": 58,
        "smoker": False,
        "alcohol": "None",
        "conditions": "None",
        "medication": "None",
        "family": "No significant history",
        "bens": [("Ali Hassan", "Spouse", 50), ("Amina Hassan", "Child", 50)],
    },
    {  # issued this week; the payment link is with the customer and not paid yet
        "status": "policy_active",
        "cust": "CUS-1003",
        "plan": "term",
        "sa": 4_000_000,
        "term": 15,
        "freq": "annual",
        "riders": ["accidental_death"],
        "created": 8.0,
        "issued": 5.0,
        "dn": ("outstanding", None, None),
        "channel": "broker_upload",
        "employer": "Kisumu County Government",
        "gross": 210_000,
        "net": 158_900,
        "marital": "Married",
        "height": 176,
        "weight": 82,
        "smoker": False,
        "alcohol": "Occasional",
        "conditions": "None",
        "medication": "None",
        "family": "No significant history",
        "bens": [("Grace Odhiambo", "Spouse", 100)],
    },
    {  # declined: the medical report shows uncontrolled diabetes and a BMI of 34
        "status": "uw_rejected",
        "cust": "CUS-1005",
        "plan": "term",
        "sa": 6_000_000,
        "term": 20,
        "freq": "annual",
        "riders": [],
        "created": 16.0,
        "channel": "broker_upload",
        "employer": "Langat Agri Supplies (self-employed)",
        "gross": 380_000,
        "net": 301_000,
        "marital": "Married",
        "height": 171,
        "weight": 99,
        "smoker": False,
        "alcohol": "Occasional",
        "conditions": "Type 2 diabetes, diagnosed 2019",
        "medication": "Metformin 1000 mg twice daily",
        "family": "Mother: type 2 diabetes",
        "bens": [("Ruth Langat", "Spouse", 60), ("Kevin Langat", "Child", 40)],
        "bp": "148/94",
        "medical_finding": "HbA1c 9.8% (uncontrolled). Fasting glucose 212 mg/dL. Microalbuminuria present.",
        "recommendation": "Postpone: re-examine after 6 months of supervised treatment",
        "reject": (
            "The medical report shows uncontrolled type 2 diabetes (HbA1c 9.8%, microalbuminuria) and a measured BMI of 33.9. "
            "This is outside the loadings LF-LOAD-02 and LF-LOAD-03 can carry (LF-UW-04), so we decline it now. "
            "We will look again after six months of supervised treatment with a fresh medical report."
        ),
    },
]

_FREQ_LABEL = {"annual": "Annual", "half_yearly": "Half-yearly", "quarterly": "Quarterly", "monthly": "Monthly"}


def add_life_cases(s: _Seeder) -> None:
    """Append the Life cases (and their documents, extractions, quotes, policies, debit notes and payments) to the seed."""
    from app.services import case_service, proposal_service, quote_service, validation_service
    from app.services import rating_rules as rr
    from app.services.policy_service import build_policy
    from app.store.seed import ORGANISATION

    saved_rng = s.rng
    s.rng = random.Random(5150)  # its own stream: nothing here changes what the Motor data drew
    book = json.loads((Path(__file__).parent / "seed_assets" / "rules.json").read_text(encoding="utf-8"))
    rcfg = rr.rating_config(book, s.cfg)
    try:
        for spec in LIFE_CASES:
            _one(s, spec, rcfg, case_service, proposal_service, quote_service, validation_service, rr, build_policy, ORGANISATION)
    finally:
        s.rng = saved_rng
    s.c["cases"].sort(key=lambda c: c["id"])


def _one(
    s: _Seeder,
    spec: Rec,
    rcfg: Rec,
    case_service: Any,
    proposal_service: Any,
    quote_service: Any,
    validation_service: Any,
    rr: Any,
    build_policy: Any,
    org: Rec,
) -> None:
    cust = s.customers[spec["cust"]]
    status = spec["status"]
    issued_at: datetime | None = s.ago(spec["issued"], hours=3) if spec.get("issued") else None
    created = s.ago(spec["created"])
    case_id = s.ref("case", created)
    commencement = ((issued_at or created) + timedelta(days=3 if issued_at else 10)).date()
    life = {"planType": spec["plan"], "sumAssured": spec["sa"], "premiumFrequency": spec["freq"]}
    if spec["term"]:
        life["termYears"] = spec["term"]
    case: Rec = {
        "id": case_id,
        "channel": spec["channel"],
        "businessType": "new_business",
        "product": "LIFE",
        "insurerCode": "APAG",
        "renewalOfPolicyId": None,
        "customerId": cust["id"],
        "organisationId": "ORG-SAVANNA",
        "assignedBrokerUserId": BROKER,
        "assignedUnderwriterUserId": None,
        "status": status,
        "stage": 1,
        "priority": "high" if spec["sa"] > 10_000_000 else "normal",
        "requestedCover": {
            "type": None,
            "periodFrom": s.d(commencement),
            "periodTo": None,
            "sumInsured": spec["sa"],
            "extras": list(spec["riders"]),
        },
        "vehicle": {},
        "life": life,
        "drivers": [],
        "documentIds": [],
        "extractionId": None,
        "quoteIds": [],
        "selectedQuoteOptionId": None,
        "policyId": None,
        "debitNoteId": None,
        "checklist": [],
        "validation": None,
        "gates": {},
        "sla": None,
        "timeline": [],
        "seeded": True,
        "createdAt": s.iso(created),
        "updatedAt": s.iso(created),
    }
    first = cust["fullName"].split()[0]
    dob = cust["dateOfBirth"]
    medical = spec["sa"] > 5_000_000
    plan_label = LIFE_PLAN_LABEL[spec["plan"]]
    uploader = BROKER
    bmi = rr.bmi_of(spec["height"], spec["weight"])

    # ---- documents -----------------------------------------------------------------------------------------------
    docs: dict[str, str] = {}

    def doc(kind: str, fname: str, lines: list[tuple[str, str]]) -> None:
        docs[kind] = s.add_doc(created, kind, cust["fullName"], case_id=case_id, lines=lines, fname=fname, uploaded_by=uploader)

    doc(
        "national_id",
        "aadhaar_card.jpg",
        [
            ("Name", cust["fullName"]),
            ("ID number", cust["nationalId"]),
            ("Date of birth", dob),
            ("Sex", "Female" if first in ("Achieng", "Njeri", "Wanjiru", "Fatuma") else "Male"),
        ],
    )
    doc(
        "address_proof",
        "electricity_bill.pdf",
        [
            ("Customer", cust["fullName"]),
            ("Document", "Electricity bill"),
            ("Address", cust["physicalAddress"]),
            ("Bill date", s.d(created - timedelta(days=18))),
        ],
    )
    doc(
        "birth_certificate",
        "birth_certificate.pdf",
        [
            ("Name", cust["fullName"]),
            ("Date of birth", dob),
            ("Place of birth", cust["town"]),
            ("Certificate no.", f"BC-{dob[:4]}-{s.rng.randint(100000, 999999)}"),
        ],
    )
    months = [(created - timedelta(days=30 * i)).strftime("%b %Y") for i in (3, 2, 1)]
    doc(
        "income_proof",
        "payslips_last_3_months.pdf",
        [
            ("Employee", cust["fullName"]),
            ("Employer", spec["employer"]),
            ("Months", ", ".join(months)),
            ("Gross per month", rs(spec["gross"])),
            ("Net per month", rs(spec["net"])),
        ],
    )
    doc(
        "life_proposal_form",
        "life_proposal_form_signed.pdf",
        [
            ("Proposer", cust["fullName"]),
            ("Plan", plan_label),
            ("Sum assured", rs(spec["sa"])),
            ("Term", f"{spec['term']} years" if spec["term"] else "Whole of life"),
            ("Premium frequency", _FREQ_LABEL[spec["freq"]]),
            ("Smoker", "Yes" if spec["smoker"] else "No"),
            ("Signed", "Yes"),
        ],
    )
    doc("beneficiary_form", "nominee_form.pdf", [(f"Nominee {i + 1}", f"{n} ({r}, {sh}%)") for i, (n, r, sh) in enumerate(spec["bens"])])
    if medical:
        doc(
            "medical_report",
            "medical_examination_report.pdf",
            [
                ("Patient", cust["fullName"]),
                ("Examined at", "Aga Khan University Hospital"),
                ("Height / weight", f"{spec['height']} cm / {spec['weight']} kg"),
                ("Blood pressure", spec.get("bp", "120/80")),
                ("Findings", spec.get("medical_finding", "No abnormality detected")),
            ],
        )
    case["documentIds"] = list(docs.values())

    # ---- the extracted data (what Gemini would read from those documents) -------------------------------------------
    fields: list[Rec] = []

    def f(path: str, value: Any, kind: str) -> None:
        d = CANON[path]
        conf = round(s.rng.uniform(0.88, 0.99), 2)
        fields.append(
            {
                "path": path,
                "label": d.label,
                "group": d.group,
                "kind": d.kind,
                "value": value,
                "confidence": conf,
                "documentId": docs.get(kind),
                "docType": kind,
                "sourcePage": 1,
                "verbatim": str(value),
                "box": None,
                "originalValue": value,
                "corrected": False,
                "correctedBy": None,
                "source": "seeded",
                "rawPath": path,
                "sources": [],
                "needsConfirmation": False,
                "resolution": None,
            }
        )

    sex = "Female" if first in ("Achieng", "Njeri", "Wanjiru", "Fatuma") else "Male"
    f("insured.fullName", cust["fullName"], "national_id")
    f("insured.nationalId", cust["nationalId"], "national_id")
    f("insured.dateOfBirth", dob, "national_id")
    f("insured.sex", sex, "national_id")
    f("insured.physicalAddress", cust["physicalAddress"], "address_proof")
    f("addressProof.documentType", "Electricity bill", "address_proof")
    f("addressProof.issuer", "Kenya Power", "address_proof")
    f("addressProof.date", s.d(created - timedelta(days=18)), "address_proof")
    f("insured.placeOfBirth", cust["town"], "birth_certificate")
    f("insured.birthCertificateNo", f"BC-{dob[:4]}-{s.rng.randint(100000, 999999)}", "birth_certificate")
    f("insured.employer", spec["employer"], "income_proof")
    f("income.monthlyGross", spec["gross"], "income_proof")
    f("income.monthlyNet", spec["net"], "income_proof")
    f("income.monthsCovered", 3, "income_proof")
    f("income.payPeriods", ", ".join(months), "income_proof")
    f("life.planType", spec["plan"], "life_proposal_form")
    f("life.sumAssured", spec["sa"], "life_proposal_form")
    if spec["term"]:
        f("life.termYears", spec["term"], "life_proposal_form")
    f("life.premiumFrequency", spec["freq"], "life_proposal_form")
    f("life.commencementDate", s.d(commencement), "life_proposal_form")
    f("insured.maritalStatus", spec["marital"], "life_proposal_form")
    f("insured.nationality", "Kenyan", "life_proposal_form")
    f("insured.occupation", cust["occupation"], "life_proposal_form")
    f("insured.annualIncome", spec["gross"] * 12, "life_proposal_form")
    f("insured.phone", cust["phone"], "life_proposal_form")
    f("insured.email", cust["email"], "life_proposal_form")
    f("insured.kraPin", cust["kraPin"], "life_proposal_form")
    f("life.heightCm", spec["height"], "life_proposal_form")
    f("life.weightKg", spec["weight"], "life_proposal_form")
    f("life.smoker", spec["smoker"], "life_proposal_form")
    f("life.alcohol", spec["alcohol"], "life_proposal_form")
    f("life.hazardousPursuits", "None", "life_proposal_form")
    f("life.existingConditions", spec["conditions"], "life_proposal_form")
    f("life.currentMedication", spec["medication"], "life_proposal_form")
    f("life.familyHistory", spec["family"], "life_proposal_form")
    f("life.previouslyDeclined", False, "life_proposal_form")
    f("declaration.signaturePresent", True, "life_proposal_form")
    f("declaration.date", s.d(created - timedelta(days=1)), "life_proposal_form")
    for i, (n, r, sh) in enumerate(spec["bens"][:2]):
        f(f"beneficiaries.{i}.fullName", n, "beneficiary_form")
        f(f"beneficiaries.{i}.relationship", r, "beneficiary_form")
        f(f"beneficiaries.{i}.share", sh, "beneficiary_form")
    if medical:
        f("medical.examDate", s.d(created - timedelta(days=4)), "medical_report")
        f("medical.examinerName", "Dr. S. Kariuki", "medical_report")
        f("medical.facility", "Aga Khan University Hospital", "medical_report")
        f("medical.heightCm", spec["height"], "medical_report")
        f("medical.weightKg", spec["weight"], "medical_report")
        f("medical.bmi", str(bmi), "medical_report")
        f("medical.bloodPressure", spec.get("bp", "120/80"), "medical_report")
        f("medical.conditionsFound", spec.get("medical_finding", "No abnormality detected"), "medical_report")
        f("medical.recommendation", spec.get("recommendation", "Standard rates"), "medical_report")
    vals = {x["path"]: x["value"] for x in fields}

    # ---- checklist and validation, exactly as the app works them out --------------------------------------------------
    case_docs = [d for d in s.c["documents"] if d.get("caseId") == case_id]
    case["checklist"] = case_service.compute_checklist(s.cfg, "new_business", case_docs, case, vals)

    # ---- the timeline and the gates, walked forward from creation ------------------------------------------------------
    t = created
    tl = case["timeline"]
    end = issued_at or s.now
    step = max(30.0, (end - created).total_seconds() / 60.0) / 9

    def ev(minutes: float, actor: str | None, role: str, event: str, label: str, meta: Rec | None = None) -> datetime:
        nonlocal t
        t = min(t + timedelta(minutes=minutes), s.now - timedelta(minutes=1))
        tl.append({"at": s.iso(t), "actor": actor, "actorRole": role, "event": event, "label": label, "meta": meta or {}})
        return t

    def gate(stage: int, at: datetime, st: str = "approved", comment: str | None = None, by: str = BROKER) -> None:
        case["gates"][str(stage)] = {"status": st, "by": by, "at": s.iso(at), "comment": comment, "modifications": [], "history": []}

    pending: Rec = {"status": "pending", "by": None, "at": None, "comment": None, "modifications": [], "history": []}
    tl.append(
        {
            "at": s.iso(created),
            "actor": BROKER,
            "actorRole": "customer" if spec["channel"] == "customer_portal" else "broker",
            "event": "case_created",
            "label": "Application submitted to broker" if spec["channel"] == "customer_portal" else "Submission created by broker",
            "meta": {"channel": spec["channel"], "product": "LIFE"},
        }
    )
    s.audit(
        created,
        BROKER,
        "broker",
        "case.create",
        "case",
        case_id,
        f"Life case created via {spec['channel'].replace('_', ' ')}",
        {},
        {"status": "submitted_to_broker"},
    )

    order = [
        "submitted_to_broker",
        "proposal_review",
        "underwriting_pool",
        "underwriting_review",
        "awaiting_customer_quote",
        "policy_active",
    ]
    reach = 3 if status == "uw_rejected" else order.index(status)
    case["stage"] = {0: 1, 1: 3, 2: 4, 3: 4, 4: 5, 5: 8}[reach]
    if status == "submitted_to_broker":
        case["gates"]["1"] = dict(pending)
        case["sla"] = {
            "startedAt": case["createdAt"],
            "targetMinutes": s.cfg["sla"]["quoteMinutes"],
            "breached": False,
            "pausedForBrokerInput": False,
        }

    extraction: Rec | None = None
    if reach >= 1:
        a = ev(step * 0.6, BROKER, "broker", "gate_approved", "Document set approved", {"stage": 1})
        gate(1, a)
        ev(step * 0.1, BROKER, "broker", "extraction_completed", f"Documents read and data extracted ({len(fields)} fields)")
        extraction = {
            "id": s.uid("EXT"),
            "caseId": case_id,
            "runAt": s.iso(a + timedelta(minutes=2)),
            "source": "seeded",
            "model": None,
            "durationMs": s.rng.randint(7200, 12800),
            "overallConfidence": round(sum(x["confidence"] for x in fields) / len(fields), 2),
            "fields": fields,
            "mismatches": [],
            "missingItems": [],
            "rawResponsePath": None,
            "crossCheck": {"blockers": []},
            "seeded": True,
            "createdAt": s.iso(a),
            "updatedAt": s.iso(a),
        }
        s.c["extractions"].append(extraction)
        case["extractionId"] = extraction["id"]
        duplicate = {
            "run": True,
            "duplicateFound": False,
            "matchedPolicyNo": None,
            "note": "No other life policy in force for this life assured in the core",
        }
        case["validation"] = validation_service.evaluate(case, case["checklist"], fields, [], [], s.cfg, duplicate, today=s.now.date())
        a = ev(step * 0.6, BROKER, "broker", "gate_approved", "Extracted data confirmed", {"stage": 2})
        gate(2, a)
    if status == "proposal_review":
        case["gates"]["3"] = dict(pending)
    elif reach >= 2:
        a = ev(step * 0.5, BROKER, "broker", "proposal_reviewed", "Proposal form reviewed by the broker")
        form = proposal_service.build(case, extraction)
        rel = f"generated/proposals/{case_id}-proposal.pdf"
        from app.pdf.documents import render_proposal

        render_proposal(s.dir / rel, case, form, cust, org, reviewed_by="Santosh Kute", reviewed_at=s.iso(a))
        a = ev(step * 0.2, BROKER, "broker", "gate_approved", "Proposal pack submitted to underwriting", {"stage": 3})
        case["proposal"] = {
            "reviewedAt": s.iso(a - timedelta(minutes=3)),
            "reviewedBy": BROKER,
            "fingerprint": form["fingerprint"],
            "snapshot": form,
            "pdf": rel,
            "submittedAt": s.iso(a),
        }
        gate(3, a)
        case["sla"] = {
            "startedAt": s.iso(a),
            "targetMinutes": s.cfg["sla"]["underwritingMinutes"],
            "breached": False,
            "pausedForBrokerInput": False,
        }
    if status in ("underwriting_pool", "underwriting_review"):
        case["gates"]["4"] = dict(pending)
        mins = spec.get("sla_minutes", 60)
        case["sla"] = {
            "startedAt": s.iso(s.ago(minutes=mins)),
            "targetMinutes": s.cfg["sla"]["underwritingMinutes"],
            "breached": mins > s.cfg["sla"]["underwritingMinutes"],
            "pausedForBrokerInput": False,
        }
    if reach >= 3:
        ev(step * 0.3, UW, "underwriter", "picked_up", "Picked up by the underwriter")
        case["assignedUnderwriterUserId"] = UW
    if status == "uw_rejected":
        a = ev(step * 0.6, UW, "underwriter", "gate_rejected", "Declined by the underwriter", {"stage": 4, "comment": spec["reject"]})
        gate(4, a, "rejected", spec["reject"], by=UW)
        s.audit(
            a,
            UW,
            "underwriter",
            "gate.reject",
            "case",
            case_id,
            "Underwriting declined",
            {"status": "underwriting_review"},
            {"status": "uw_rejected"},
        )

    quote: Rec | None = None
    if reach >= 4:
        a = ev(step * 0.4, UW, "underwriter", "quotes_generated", "Quotes generated by the underwriter")
        inp = quote_service.pricing_input(case, vals, {})
        options = rr.build_life_options(rcfg, inp)
        qid = s.ref("quote", a)
        quote = {
            "id": qid,
            "caseId": case_id,
            "product": "LIFE",
            "generatedAt": s.iso(a),
            "generatedBy": UW,
            "validUntil": s.d(a + timedelta(days=s.cfg["payments"]["quoteValidDays"])),
            "options": options,
            "status": "sent_to_customer",
            "amendments": {},
            "amended": False,
            "makerChecker": {"required": False, "reasons": []},
            "ruleBookVersion": rcfg.get("ruleBookVersion"),
            "customerDecision": {"optionId": None, "at": None, "comment": None},
            "explanation": None,
            "rationale": {},
            "coveringNote": "Your life cover options from ACMA Insurance. Happy to talk you through them.",
            "sentAt": None,
            "sentBy": BROKER,
            "seeded": True,
            "createdAt": s.iso(a),
            "updatedAt": s.iso(a),
        }
        s.c["quotes"].append(quote)
        case["quoteIds"].append(qid)
        a = ev(
            step * 0.2, UW, "underwriter", "gate_approved", "Risk accepted by the underwriter; quote issued", {"stage": 4, "quoteId": qid}
        )
        gate(4, a, by=UW)
        a = ev(step * 0.4, BROKER, "broker", "quote_sent", "Quote sent to the customer", {"quoteId": qid})
        quote["sentAt"] = s.iso(a)
        if status == "awaiting_customer_quote":
            case["gates"]["5"] = {**pending, "status": "awaiting_customer", "brokerApproval": {"by": BROKER, "at": s.iso(a)}}
        else:
            opt = options[0]
            c_at = ev(step * 0.8, None, "customer", "quote_accepted", f"Customer accepted {opt['name']}", {"optionId": opt["id"]})
            gate(5, c_at)
            case["gates"]["5"]["brokerApproval"] = {"by": BROKER, "at": s.iso(a)}
            quote["status"] = "customer_approved"
            quote["customerDecision"] = {"optionId": opt["id"], "at": s.iso(c_at), "comment": None}
            case["selectedQuoteOptionId"] = opt["id"]

    if status == "policy_active":
        assert issued_at is not None and quote is not None
        ev(step * 0.2, None, "system", "core_pushed", "Submission accepted by APAG core")
        opt = quote["options"][0]
        pno = s.ref("lifePolicy", issued_at)
        pol = build_policy(case, quote, opt, vals, pno, "pending", s.iso(issued_at))
        lines = [
            ("Life assured", cust["fullName"]),
            ("Plan", plan_label),
            ("Sum assured", rs(opt["sumInsured"])),
            ("Term", f"{spec['term']} years" if spec["term"] else "Whole of life"),
            ("Premium (with GST)", f"{rs(opt['breakdown']['totalPayable'])} a year"),
        ]
        pol.update(
            status="active",
            issuedAt=s.iso(issued_at),
            issuedBy=UW,
            documents=s.policy_docs(pno, issued_at, lines, life=True),
            wordingSource="seeded",
            source="portal",
            seeded=True,
            createdAt=s.iso(issued_at),
            updatedAt=s.iso(issued_at),
        )
        s.c["policies"].append(pol)
        case["policyId"] = pno
        a = ev(10, UW, "underwriter", "gate_approved", "Policy issued by the underwriter and documents released", {"stage": 6})
        gate(6, a, by=UW)
        a = ev(5, BROKER, "broker", "gate_approved", "Payment link sent to the customer", {"stage": 7})
        gate(7, a)
        dn = s.make_debit_note(pol, case, spec["dn"], issued_at)
        if dn["customerLeg"]["status"] == "paid":
            tl.append(
                {
                    "at": dn["customerLeg"]["paidAt"],
                    "actor": None,
                    "actorRole": "customer",
                    "event": "payment_confirmed",
                    "label": "Premium paid: policy active",
                    "meta": {},
                }
            )
        tl.append(
            {
                "at": s.iso(issued_at),
                "actor": UW,
                "actorRole": "underwriter",
                "event": "policy_issued",
                "label": f"Policy {pno} issued",
                "meta": {"policyId": pno},
            }
        )
        _complete(s, case, pol, dn, quote, cust, org, spec, bmi, created, issued_at)

    tl.sort(key=lambda e: e["at"])
    case["updatedAt"] = tl[-1]["at"]
    s.c["cases"].append(case)

    # ---- who has been told -------------------------------------------------------------------------------------------
    href_b = f"/broker/submissions/{case_id}"
    if status == "submitted_to_broker":
        s.notify(
            created,
            BROKER,
            "case",
            "info",
            "New life submission",
            f"{cust['fullName']} applied for {plan_label.lower()} cover of {inr(spec['sa'])}. Documents are ready to read.",
            href_b,
            "Open the case",
            "case",
            case_id,
            False,
        )
    if status == "underwriting_pool":
        s.notify(
            s.ago(minutes=spec.get("sla_minutes", 60)),
            UW,
            "case",
            "info",
            "Life proposal ready for underwriting",
            f"{cust['fullName']}: {plan_label.lower()}, sum assured {inr(spec['sa'])}. Above the maker-checker limit.",
            f"/underwriter/cases/{case_id}",
            "Open the case",
            "case",
            case_id,
            False,
        )


def _complete(
    s: _Seeder,
    case: Rec,
    pol: Rec,
    dn: Rec,
    quote: Rec,
    cust: Rec,
    org: Rec,
    spec: Rec,
    bmi: float | None,
    created: datetime,
    issued_at: datetime,
) -> None:
    """Fill an issued Life case the way a live run fills it: the policy wording, the four real PDFs, the customer's quote
    explanation, a rule-based risk briefing, the decision comments and the conversations on the case."""
    from app.ai import pricing_ai
    from app.ai import wording as wd
    from app.config import settings
    from app.services import policy_service

    plan_label = LIFE_PLAN_LABEL[spec["plan"]]
    first = cust["fullName"].split()[0]
    opt = next(o for o in quote["options"] if o["id"] == case["selectedQuoteOptionId"])
    total = opt["breakdown"]["totalPayable"]

    # Wording and certificate: the insurer's standard life wording, every figure a token filled from the accepted quote.
    pol["wording"] = wd.static_wording(pol)
    pol["certificate"] = wd.static_certificate(pol)
    pol.update(
        wordingSource="fallback",
        wordingNote="Standard ACMA life wording; every figure is inserted from the accepted quote.",
        rationaleStatus="n/a",
        draftedAt=s.iso(issued_at - timedelta(minutes=25)),
    )
    # The four documents, rendered by the same code as a live issuance (into this seed's data folder).
    saved = settings.data_dir
    settings.data_dir = str(s.dir)
    try:
        pol["documents"] = policy_service.render_documents(pol, policy_service.party_of(case, cust, org), dn)
    finally:
        settings.data_dir = saved
    for entry in pol["documents"].values():
        entry["generatedAt"] = s.iso(issued_at)

    # What the customer was shown beside the quote (plain words, built only from the quote's own figures).
    quote["explanation"] = pricing_ai.static_explanation(case, quote)

    # The underwriter's briefing: prepared from the rule book (no AI), so it says so.
    income_multiple = round(spec["sa"] / (spec["gross"] * 12), 1)
    case["riskSummary"] = {
        "source": "fallback",
        "generatedAt": s.iso(issued_at - timedelta(hours=6)),
        "summary": (
            f"Every rule check passed. {first} is a non-smoker with a measured BMI of {bmi}, no declared conditions or medication, "
            f"and a sum assured of {income_multiple} times annual income, inside the usual limits. Standard terms are supported."
        ),
        "findings": [],
        "scoring": None,
        "recommendation": "accept_standard",
        "recommendationReasoning": (
            "No loading applies: not a smoker (LF-LOAD-01), BMI within 18.5 to 30 (LF-LOAD-02), nothing declared "
            "(LF-LOAD-03, LF-UW-04). Entry and maturity ages are within LF-UW-02. Beneficiary shares total 100% (LF-UW-03)."
        ),
        "suggestedAmendments": [],
        "informationToRequest": [],
        "makerCheckerRequired": False,
        "makerCheckerTriggers": [],
        "positiveFactors": [
            "Date of birth on the KYC ID matches the birth certificate (LF-ID-01)",
            f"Three months' payslips from {spec['employer']} support the declared income (LF-DOC-04)",
            f"Sum assured is {income_multiple}x annual income",
            "Non-smoker, no hazardous pursuits",
            "No other life policy in force for this life assured",
        ],
        "questionsForUnderwriter": [],
        "confidenceInAssessment": None,
        "limitationsOfThisAssessment": ['Prepared from the rule book without AI. Press "Write it again" for the AI briefing.'],
        "rationaleStatus": "n/a",
    }

    # Decision comments, as the people at each gate would have written them.
    case["gates"]["3"]["comment"] = (
        "Pack complete: KYC, address proof, birth certificate, three months' payslips, signed proposal and nominee form."
    )
    case["gates"]["4"]["comment"] = "Clean risk. Non-smoker, BMI normal, nothing declared. Accepted at standard terms; quotes issued."
    case["gates"]["5"]["comment"] = f"{first} chose {opt['name']}."
    case["gates"]["6"]["comment"] = "Schedule, policy document, certificate and debit note checked. Issued."
    case["gates"]["7"]["comment"] = "APA's payment link forwarded to the customer."

    # The conversations on the case: customer and broker, broker and underwriter.
    def msg(at: datetime, channel: str, frm: str | None, role: str, body: str) -> None:
        s.c["messages"].append(
            {
                "id": s.uid("MSG"),
                "threadType": "case",
                "threadId": case["id"],
                "channel": channel,
                "fromUserId": frm,
                "fromRole": role,
                "toUserId": None,
                "body": body,
                "attachmentDocumentIds": [],
                "requestType": None,
                "requestedItems": [],
                "resolved": True,
                "sentAt": s.iso(at),
                "readAt": s.iso(at + timedelta(minutes=7)),
                "seeded": True,
            }
        )

    nominees = " and ".join(f"{n} ({r.lower()})" for n, r, _ in spec["bens"])
    span = issued_at - created
    at = lambda frac: created + span * frac  # noqa: E731 — a point along the case's life
    msg(
        at(0.03),
        "customer",
        None,
        "customer",
        f"Hello, I'd like a {plan_label.lower()} plan of {inr(spec['sa'])} with {nominees} as "
        f"nominee{'s' if len(spec['bens']) > 1 else ''}. I've attached my documents.",
    )
    msg(
        at(0.08),
        "customer",
        BROKER,
        "broker",
        f"Thank you {first}. Everything is here, including your payslips. I'll prepare the proposal for ACMA Insurance today.",
    )
    msg(
        at(0.30),
        "insurer",
        BROKER,
        "broker",
        f"Proposal attached for {cust['fullName']}: {plan_label.lower()}, {inr(spec['sa'])}. "
        "Below ₹50 lakh, so no medical report is needed (LF-DOC-02).",
    )
    msg(at(0.48), "insurer", UW, "underwriter", "Thanks Santosh. Clean risk, standard terms. The quote options are with you now.")
    msg(
        at(0.55),
        "customer",
        BROKER,
        "broker",
        f"Your quote from ACMA Insurance is ready: three options. The Standard option is exactly what you asked for "
        f"at {inr(total)} a year with GST.",
    )
    msg(at(0.66), "customer", None, "customer", "I've accepted the Standard option. Thank you for explaining the riders.")
    paid = dn["customerLeg"].get("paidAt")
    if paid:
        msg(
            datetime.fromisoformat(paid.replace("Z", "+00:00")) + timedelta(minutes=20),
            "customer",
            BROKER,
            "broker",
            f"Payment received by ACMA Insurance. Your policy {pol['id']} is active and the documents are in your portal.",
        )
    msg(
        issued_at + timedelta(minutes=30),
        "insurer",
        UW,
        "underwriter",
        f"Policy {pol['id']} issued and the documents released. The payout will follow once the premium is in.",
    )

    s.audit(
        issued_at,
        UW,
        "underwriter",
        "policy.issue",
        "policy",
        pol["id"],
        f"Life policy {pol['id']} issued",
        {"status": "pending_issue"},
        {"status": "active"},
    )

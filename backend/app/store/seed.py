"""Seed data for the demo (docs/03 §3).

`build_seed()` writes a complete, internally consistent data set:
4 users · 1 broker organisation · 9 customers · 32 cases (24 Motor, 8 Life: see `seed_life.py`) · 26 policies · 4 claims ·
14 debit notes · 12 payments · 6 service tickets · notifications, messages, audit and
a handful of historical workflow runs — plus placeholder PDFs/PNGs for every seeded
document so links open.

Everything is relative to "now" so the charts always show the last ten weeks.
Every name, registration, PIN and phone number is fictitious (555 phone ranges,
`.example` email domains).

Seeded extraction records are labelled `"source": "seeded"` — the live demo journey
always uses genuinely uploaded files and genuine Vertex extraction.
"""

from __future__ import annotations

import json
import os
import random
import shutil
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from app.ai.field_sets import CANON, CHECKLIST_KEY
from app.core import to_iso, utc_now
from app.products import LIFE_PLAN_LABEL
from app.money import inr, rs
from app.services.rating_service import RatingInput, build_options
from app.store.counters import INITIAL_COUNTERS, format_ref
from app.store.default_config import DEFAULT_CONFIG
from app.store.seed_docs import make_image, make_pdf, make_thumb

SEED_ASSETS = Path(__file__).resolve().parent / "seed_assets"

Rec = dict[str, Any]

# ---------------------------------------------------------------------------
# People
# ---------------------------------------------------------------------------

# DEMO ONLY: passwords are stored in plaintext on purpose. This is a demonstration
# build with two fixed personas; there is deliberately no real credential handling.
USERS: list[Rec] = [
    {
        "id": "USR-001", "username": "Santosh Kute", "password": "123",
        "displayName": "Santosh Kute", "initials": "SK",
        "email": "santosh.kute@savannabrokers.example", "phone": "+254 722 555 410",
        "roles": ["broker_admin"], "defaultContext": "broker",
        "organisationId": "ORG-SAVANNA", "jobTitle": "Principal Officer",
        "demoTile": {"label": "Broker",
                     "description": "Processes submissions, quotes customers, collects premium and settles with APA",
                     "accent": "primary"},
        "active": True,
    },
    {
        "id": "USR-002", "username": "Ameya Chauhan", "password": "1234",
        "displayName": "Ameya Chauhan", "initials": "AC",
        "email": "ameya.chauhan@example.com", "phone": "+254 711 555 982",
        "roles": ["customer"], "customerId": "CUS-1001",
        "demoTile": {"label": "Customer",
                     "description": "Buys motor cover, pays the broker and files claims",
                     "accent": "blue"},
        "active": True,
    },
    {
        "id": "USR-003", "username": "Piraji", "password": "12",
        "displayName": "Piraji", "initials": "PI",
        "email": "piraji@apainsurance.example", "phone": "+254 20 555 2200",
        "roles": ["underwriter"], "defaultContext": "underwriter",
        "organisationId": "ORG-APA", "jobTitle": "Senior Underwriter, Motor",
        "demoTile": {"label": "Underwriter",
                     "description": "ACMA Insurance: reviews broker submissions, accepts risk, issues policies and settles claims",
                     "accent": "info"},
        "active": True,
    },
    {
        "id": "USR-004", "username": "Sushil", "password": "11",
        "displayName": "Sushil", "initials": "SU",
        "email": "sushil@apa-onehub.example", "phone": "+254 20 555 0001",
        "roles": ["system_admin", "broker_admin", "underwriter", "customer"], "defaultContext": "admin",
        # The admin acts on behalf of the demo broker and the demo customer; see auth_service.effective_user.
        "organisationId": "ORG-SAVANNA", "customerId": "CUS-1001", "jobTitle": "System Administrator",
        "demoTile": {"label": "Manager / Admin",
                     "description": "Full access: runs the whole journey as customer, broker and underwriter, and observes everything",
                     "accent": "violet"},
        "active": True,
    },
]

INSURER: Rec = {
    "id": "ORG-APA", "name": "ACMA Insurance", "type": "insurer", "insurerCode": "APAG",
    "iraLicence": {"number": "IRA/INS/0007", "expiry": "2027-12-31"},
    "contact": {"email": "motor.uw@apainsurance.example", "phone": "+254 20 555 2200",
                "address": "Apollo Centre, Westlands, Nairobi", "postalCode": "00100"},
}

ORGANISATION: Rec = {
    "id": "ORG-SAVANNA", "name": "Savanna Brokers Ltd", "type": "broker",
    "iraLicence": {"number": "IRA/BR/2019/0442", "expiry": "2027-03-31"},
    "kraPin": "P051234567X",
    "contact": {"email": "ops@savannabrokers.example", "phone": "+254 20 555 1180",
                "address": "Riverside Drive, Nairobi", "postalCode": "00100"},
    "banking": {"bank": "HDFC Bank", "branch": "Baner, Pune",
                "accountName": "Savanna Brokers Ltd", "accountNumber": "0170•••••4418"},
    "commissionRate": 0.15,
    "insurer": {"code": "APAG", "name": "ACMA Insurance"},
    "submissionEmail": "submissions@apa-onehub.example",
}

# (id, name, type, kraPin, nationalId, dob, phone, town, physical, occupation)
_CUSTOMERS = [
    ("CUS-1001", "Ameya Chauhan", "individual", "A003491291Z", "32145678", "1991-04-18",
     "+254 711 555 982", "Nairobi", "Kilimani, Nairobi", "Software Consultant"),
    ("CUS-1002", "Wanjiru Kamau", "individual", "A004118273K", "28451903", "1986-09-02",
     "+254 722 555 104", "Nairobi", "Lavington, Nairobi", "Pharmacist"),
    ("CUS-1003", "Otieno Odhiambo", "individual", "A002987364M", "25119874", "1979-01-23",
     "+254 733 555 219", "Kisumu", "Milimani, Kisumu", "Civil Engineer"),
    ("CUS-1004", "Fatuma Hassan", "individual", "A005220918P", "30987412", "1990-06-11",
     "+254 701 555 336", "Mombasa", "Nyali, Mombasa", "Accountant"),
    ("CUS-1005", "Kiprotich Langat", "individual", "A001876543R", "22340981", "1975-12-30",
     "+254 712 555 447", "Eldoret", "Elgon View, Eldoret", "Agribusiness Owner"),
    ("CUS-1006", "Achieng Ouma", "individual", "A006334109T", "33876120", "1995-03-08",
     "+254 740 555 558", "Nairobi", "South B, Nairobi", "Marketing Manager"),
    ("CUS-1007", "Mutua Kilonzo", "individual", "A003765210W", "27654398", "1983-08-19",
     "+254 723 555 669", "Machakos", "Machakos Town", "Teacher"),
    ("CUS-1008", "Njeri Mwangi", "individual", "A004890176Y", "29033187", "1988-11-27",
     "+254 714 555 770", "Nairobi", "Runda, Nairobi", "Advocate"),
    ("CUS-1009", "Baraka Logistics Ltd", "company", "P052219874B", None, None,
     "+254 20 555 8890", "Nairobi", "Industrial Area, Nairobi", "Logistics"),
]


def _customers() -> list[Rec]:
    out = []
    for i, (cid, name, typ, pin, nid, dob, phone, town, phys, occ) in enumerate(_CUSTOMERS):
        slug = name.lower().replace(" ", ".").replace(".ltd", "")
        out.append({
            "id": cid, "userId": "USR-002" if cid == "CUS-1001" else None,
            "type": typ, "fullName": name, "kraPin": pin, "nationalId": nid,
            "companyRegNo": "PVT-2016-55821" if typ == "company" else None,
            "dateOfBirth": dob, "email": f"{slug}@example.com", "phone": phone,
            "postalAddress": f"P.O. Box {48292 + i * 1137}", "postalCode": "00100",
            "town": town, "physicalAddress": phys, "occupation": occ,
            "brokerOrganisationId": "ORG-SAVANNA",
        })
    return out


# ---------------------------------------------------------------------------
# Scenario tables
# ---------------------------------------------------------------------------

# Vehicle: (reg, make, model, body, year, cc, value, antiTheft)
# Issued cases — issueDaysAgo drives the debit-note story (see _DN_PLAN).
_ISSUED = [
    # cust, vehicle, cover, extras, issueDaysAgo, businessType
    ("CUS-1002", ("KCY 118B", "Toyota", "Axio", "Saloon", 2016, 1500, 1150000, "Tracker — Cartrack"), "comprehensive", ["rsa"], 67, "new_business"),
    ("CUS-1003", ("KDB 642K", "Subaru", "Forester", "SUV", 2018, 2000, 2350000, "Tracker — Ctrack"), "comprehensive", ["zero_dep", "rsa"], 61, "new_business"),
    ("CUS-1001", ("KDA 771P", "Mazda", "CX-5", "SUV", 2019, 2000, 2650000, "Tracker — Cartrack"), "comprehensive", ["zero_dep", "engine_protect", "rsa"], 55, "new_business"),
    ("CUS-1004", ("KCR 509W", "Nissan", "Note", "Hatchback", 2013, 1200, 650000, None), "own_damage", [], 49, "new_business"),
    ("CUS-1005", ("KDC 233Q", "Toyota", "Land Cruiser Prado", "SUV", 2017, 2800, 4800000, "Tracker — Cartrack"), "comprehensive", ["zero_dep", "engine_protect", "rsa", "consumables"], 44, "new_business"),
    ("CUS-1006", ("KDE 905M", "Honda", "Vezel", "SUV", 2018, 1500, 1900000, "Tracker — Ctrack"), "comprehensive", ["rsa", "zero_dep"], 38, "renewal"),
    ("CUS-1007", ("KCS 377D", "Toyota", "Probox", "Station Wagon", 2012, 1500, 520000, None), "third_party", [], 31, "new_business"),
    ("CUS-1008", ("KDF 148A", "Volkswagen", "Polo", "Hatchback", 2019, 1400, 1350000, "Tracker — Cartrack"), "comprehensive", ["engine_protect"], 13, "new_business"),
    ("CUS-1009", ("KDG 761C", "Toyota", "Hilux Double Cab", "Pick-up", 2021, 2400, 3900000, "Tracker — Cartrack"), "comprehensive", ["zero_dep", "rsa"], 10, "new_business"),
    ("CUS-1002", ("KDH 220J", "Suzuki", "Swift", "Hatchback", 2020, 1200, 980000, None), "comprehensive", ["rsa"], 7, "new_business"),
    ("CUS-1003", ("KDK 554F", "Mercedes-Benz", "C200", "Saloon", 2017, 2000, 3200000, "Tracker — Ctrack"), "comprehensive", ["zero_dep", "engine_protect", "rsa"], 4, "new_business"),
    ("CUS-1005", ("KDL 019R", "Mitsubishi", "Outlander", "SUV", 2018, 2000, 2100000, "Tracker — Cartrack"), "comprehensive", ["rsa", "zero_dep"], 2, "new_business"),
]

# Debit-note outcome per issued case, in the order above.
# settled: the customer paid APA and APA paid the broker's payout · overdue: the customer paid APA, the payout is decided and
# past its due date · part: the customer paid APA, the payout is not yet decided · outstanding: the customer has not paid yet.
_DN_PLAN = [
    ("settled", "upi", "bank_transfer"),
    ("overdue", "card", None),
    ("settled", "upi", "bank_transfer"),       # Ameya
    ("overdue", "upi", None),
    ("part", "bank_transfer", None),
    ("part", "card", None),
    ("part_pending_match", "bank_transfer", None),
    ("outstanding_failed", "upi", None),
    ("outstanding", None, None),
    ("outstanding", None, None),
    ("outstanding", None, None),
    ("outstanding", None, None),
]

# Open / closed cases that are not issued: (status, cust, vehicle, cover, extras, createdDaysAgo, businessType, channel)
_OTHER = [
    ("submitted_to_broker", "CUS-1006", ("KDM 310H", "Nissan", "X-Trail", "SUV", 2017, 2000, 1750000, "Tracker — Ctrack"), "comprehensive", ["rsa", "zero_dep"], 0.2, "new_business", "customer_portal"),
    ("submitted_to_broker", "CUS-1007", ("KDN 882L", "Toyota", "Axio", "Saloon", 2016, 1500, 1050000, None), "own_damage", [], 1.1, "new_business", "email_to_portal"),
    ("proposal_review", "CUS-1004", ("KDP 447G", "Honda", "CR-V", "SUV", 2018, 2400, 2200000, "Tracker — Cartrack"), "comprehensive", ["zero_dep", "engine_protect", "rsa"], 3.2, "new_business", "broker_upload"),
    ("underwriting_pool", "CUS-1008", ("KDQ 600T", "Land Rover", "Range Rover Evoque", "SUV", 2019, 2000, 5600000, "Tracker — Cartrack"), "comprehensive", ["zero_dep", "engine_protect", "rsa"], 4.3, "new_business", "customer_portal"),
    ("underwriting_pool", "CUS-1002", ("KCZ 731N", "Toyota", "Vitz", "Hatchback", 2015, 1000, 720000, None), "comprehensive", ["rsa"], 2.1, "renewal", "broker_upload"),
    ("underwriting_review", "CUS-1003", ("KDR 128U", "Subaru", "Outback", "Station Wagon", 2018, 2500, 2450000, "Tracker — Ctrack"), "comprehensive", ["zero_dep", "rsa"], 3.0, "new_business", "customer_portal"),
    ("awaiting_checker", "CUS-1005", ("KDS 909V", "Lexus", "RX 350", "SUV", 2020, 3500, 6200000, "Tracker — Cartrack"), "comprehensive", ["zero_dep", "engine_protect", "rsa", "consumables"], 5.0, "new_business", "broker_upload"),
    ("awaiting_customer_quote", "CUS-1001", ("KDT 415Y", "Mazda", "Demio", "Hatchback", 2017, 1300, 820000, None), "comprehensive", ["rsa"], 2.4, "new_business", "customer_portal"),
    ("awaiting_customer_quote", "CUS-1009", ("KDU 702Z", "Toyota", "Noah", "Minivan", 2018, 2000, 1600000, "Tracker — Ctrack"), "comprehensive", ["zero_dep", "rsa"], 5.3, "new_business", "email_to_portal"),
    ("uw_rejected", "CUS-1007", ("KCT 551E", "Toyota", "HiAce", "Van", 2013, 2700, 1400000, None), "comprehensive", ["rsa"], 20.0, "new_business", "broker_upload"),
    ("uw_rejected", "CUS-1002", ("KDV 338A", "Nissan", "Juke", "SUV", 2014, 1600, 1800000, None), "comprehensive", ["zero_dep"], 35.0, "new_business", "customer_portal"),
    ("withdrawn", "CUS-1004", ("KCV 204B", "Suzuki", "Alto", "Hatchback", 2015, 800, 420000, None), "own_damage", [], 27.0, "new_business", "customer_portal"),
]

_REJECT_REASONS = {
    "KCT 551E": ("The proposal form declares use for carrying fare-paying passengers on weekends, "
                 "which is outside Motor Private cover (MP-UW-03). Please place this under a PSV/commercial product."),
    "KDV 338A": ("The declared value of ₹18,00,000 is more than 10% above the valuation report figure "
                 "of ₹12,50,000 (MP-UW-04). Re-submit at the valued amount."),
}

# Legacy policies migrated from core (no case in the portal):
# (cust, vehicle, cover, extras, issuedDaysAgo, status)
_LEGACY = [
    ("CUS-1001", ("KCU 305T", "Honda", "Fit", "Hatchback", 2014, 1300, 780000, None), "comprehensive", ["rsa"], 325, "active"),     # Ameya — renewal due
    ("CUS-1009", ("KCW 990F", "Isuzu", "D-Max", "Pick-up", 2016, 2500, 1650000, "Tracker — Ctrack"), "comprehensive", ["zero_dep"], 344, "active"),  # renewal due
    ("CUS-1004", ("KCX 412G", "Toyota", "RAV4", "SUV", 2015, 2000, 1450000, "Tracker — Cartrack"), "comprehensive", ["rsa", "engine_protect"], 200, "active"),
    ("CUS-1007", ("KCQ 118S", "Nissan", "Tiida", "Hatchback", 2011, 1500, 480000, None), "own_damage", [], 150, "active"),
    ("CUS-1003", ("KCN 207P", "Toyota", "Premio", "Saloon", 2010, 1800, 690000, None), "comprehensive", [], 400, "lapsed"),
    ("CUS-1005", ("KCP 640K", "Toyota", "Corolla", "Saloon", 2012, 1600, 750000, None), "comprehensive", ["rsa"], 240, "cancelled"),
]

_CUST_NAMES = {c[0]: c[1] for c in _CUSTOMERS}
_EXTRA_CLAUSES = {
    "zero_dep": "Zero depreciation",
    "engine_protect": "Engine protection",
    "rsa": "Roadside assistance",
    "consumables": "Consumables",
    "return_to_invoice": "Return to invoice",
}
_COVER_LABEL = {"comprehensive": "Comprehensive (package)", "own_damage": "Standalone own damage", "third_party": "Third-party only"}

# Customer-facing five-step mapping is derived in the API; gate stage per status lives here.
_STAGE = {
    "submitted_to_broker": 1, "proposal_review": 3, "underwriting_pool": 4, "underwriting_review": 4,
    "awaiting_checker": 4, "awaiting_customer_quote": 5, "uw_rejected": 4, "withdrawn": 5,
    "policy_active": 8,
}


class _Seeder:
    def __init__(self, data_dir: Path) -> None:
        self.dir = data_dir
        self.now = utc_now().replace(microsecond=0)
        self.rng = random.Random(4127)
        self.cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        self.c: dict[str, list[Rec]] = {k: [] for k in (
            "users", "sessions", "organisations", "customers", "cases", "documents", "extractions",
            "quotes", "policies", "claims", "payments", "debit_notes", "notifications", "messages",
            "tickets", "audit", "workflow_runs", "ai_outputs")}
        self.seq = {k: v - 40 for k, v in INITIAL_COUNTERS.items()}
        self.seq.update({"case": INITIAL_COUNTERS["case"] - 24, "policy": INITIAL_COUNTERS["policy"] - 18,
                         "claim": INITIAL_COUNTERS["claim"] - 4, "debitNote": INITIAL_COUNTERS["debitNote"] - 12,
                         "payment": INITIAL_COUNTERS["payment"] - 10, "receipt": INITIAL_COUNTERS["receipt"] - 10,
                         "ticket": INITIAL_COUNTERS["ticket"] - 6, "quote": INITIAL_COUNTERS["quote"] - 16,
                         "workflowRun": INITIAL_COUNTERS["workflowRun"] - 12})
        self.customers = {c["id"]: c for c in _customers()}

    # ---- small helpers ---------------------------------------------------
    def ago(self, days: float = 0, hours: float = 0, minutes: float = 0) -> datetime:
        return self.now - timedelta(days=days, hours=hours, minutes=minutes)

    def ref(self, kind: str, at: datetime | None = None) -> str:
        n = self.seq[kind]
        self.seq[kind] += 1
        ref = format_ref(kind, n)
        if at is not None and kind in ("policy", "lifePolicy", "claim", "debitNote", "quote"):
            yy = at.strftime("%y")
            ref = ref.replace(f"/{self.now:%y}/", f"/{yy}/").replace(f"-{self.now:%y}-", f"-{yy}-")
        if at is not None and kind == "case":
            ref = ref.replace(f"SUB-{self.now:%Y}-", f"SUB-{at:%Y}-")
        return ref

    @staticmethod
    def iso(dt: datetime) -> str:
        return to_iso(dt)

    @staticmethod
    def d(dt: datetime | date) -> str:
        return dt.strftime("%Y-%m-%d")

    def uid(self, prefix: str) -> str:
        return f"{prefix}-{uuid.UUID(int=self.rng.getrandbits(128)).hex[:8]}"

    def audit(self, at: datetime, actor: str | None, role: str, action: str, etype: str, eid: str,
              summary: str, before: Rec | None = None, after: Rec | None = None) -> None:
        self.c["audit"].append({
            "id": self.uid("AUD"), "at": self.iso(at), "actorUserId": actor, "actorRole": role,
            "action": action, "entityType": etype, "entityId": eid, "summary": summary,
            "before": before or {}, "after": after or {},
            "correlationId": self.uid("seed")[5:9] + "-" + self.uid("x")[2:6] + "-" + self.uid("x")[2:6],
            "ip": "127.0.0.1", "seeded": True,
        })

    def notify(self, at: datetime, user: str, category: str, severity: str, title: str, body: str,
               href: str | None, label: str | None, rtype: str | None, rid: str | None, read: bool,
               channels: tuple[str, ...] = ("in_app",)) -> None:
        for ch in channels:
            rec: Rec = {
                "id": self.uid("NTF"), "recipientUserId": user, "channel": ch, "category": category,
                "severity": severity, "title": title, "body": body, "actionLabel": label, "actionHref": href,
                "relatedType": rtype, "relatedId": rid, "read": read if ch == "in_app" else True,
                "createdAt": self.iso(at), "deliveredAt": self.iso(at + timedelta(seconds=4)),
                "seeded": True,
            }
            if ch == "email":
                rec["renderedSubject"] = f"ACMA One Hub — {title.lower()}"
                rec["renderedBody"] = f"Dear customer,\n\n{body}\n\nSavanna Brokers Ltd · via ACMA One Hub"
            if ch == "sms":
                rec["renderedBody"] = f"ACMA One Hub: {body}"[:160]
            self.c["notifications"].append(rec)

    # ---- documents -------------------------------------------------------
    def add_doc(self, at: datetime, kind: str, owner: str, *, case_id: str | None = None,
                claim_id: str | None = None, lines: list[tuple[str, str]], fname: str, uploaded_by: str) -> str:
        doc_id = self.uid("DOC")
        image = kind in ("logbook", "national_id", "damage_photo", "driving_licence")
        ext = ".jpg" if image else ".pdf"
        stored = self.dir / "uploads" / f"{doc_id}{ext}"
        title = kind.replace("_", " ").title()
        size = (make_image(stored, title, lines) if image
                else make_pdf(stored, title, lines, subtitle=owner))
        make_thumb(self.dir / "uploads" / f"{doc_id}.thumb.png", fname, kind)
        self.c["documents"].append({
            "id": doc_id, "caseId": case_id, "claimId": claim_id, "uploadedBy": uploaded_by,
            "uploadedAt": self.iso(at), "originalFilename": fname,
            "storedPath": f"uploads/{doc_id}{ext}",
            "mimeType": "image/jpeg" if image else "application/pdf", "sizeBytes": size,
            "pageCount": 1, "classifiedAs": kind,
            "classificationConfidence": round(self.rng.uniform(0.91, 0.99), 2),
            "extractionStatus": "extracted" if case_id else "queued",
            "thumbnailPath": f"uploads/{doc_id}.thumb.png", "checklistKey": CHECKLIST_KEY.get(kind, kind),
            "seeded": True, "createdAt": self.iso(at), "updatedAt": self.iso(at),
        })
        return doc_id

    # ---- the case factory ------------------------------------------------
    def make_case(self, status: str, cust_id: str, veh: tuple, cover: str, extras: list[str],
                  created: datetime, business: str, channel: str, issued_at: datetime | None = None) -> Rec:
        cust = self.customers[cust_id]
        reg, make, model, body, yom, cc, value, anti = veh
        case_id = self.ref("case", created)
        period_from = (issued_at or created) + timedelta(days=3 if issued_at else 7)
        period_to = period_from + timedelta(days=364)
        driver_age = 0 if cust["type"] == "company" else (self.now.year - int(cust["dateOfBirth"][:4]))
        drivers = [{
            "name": cust["fullName"] if cust["type"] == "individual" else "Nominated driver — J. Mwita",
            "age": driver_age or 41, "occupation": cust["occupation"],
            "licenceIssueDate": f"{self.now.year - self.rng.randint(6, 18)}-0{self.rng.randint(1, 9)}-1{self.rng.randint(0, 9)}",
            "licenceType": "full", "convictionsLast5Years": False,
        }]
        vehicle = {
            "vehicleType": "four_wheeler", "registrationNo": reg, "make": make, "model": model, "bodyType": body,
            "engineNo": f"{make[:2].upper()}{yom % 100:02d}-{self.rng.randint(1000000, 9999999)}",
            "chassisNo": f"{model[:3].upper().replace(' ', '')}{self.rng.randint(100, 999)}-{self.rng.randint(1000000, 9999999)}",
            "yearOfManufacture": yom, "cubicCapacity": cc, "seatingCapacity": 5 if body != "Minivan" else 8,
            "estimatedValue": value, "antiTheftDevice": anti,
            "overnightParking": self.rng.choice(["locked_garage", "compound", "locked_garage"]),
            "isLeftHandDrive": False, "financierInterest": None,
        }
        broker = "USR-001"
        uw = "USR-003"
        actor_c = "USR-002" if cust_id == "CUS-1001" else None
        case: Rec = {
            "id": case_id, "channel": channel, "businessType": business, "product": "MOTOR_PRIVATE",
            "insurerCode": "APAG", "customerId": cust_id, "organisationId": "ORG-SAVANNA",
            "assignedBrokerUserId": broker, "assignedUnderwriterUserId": None,
            "status": status, "stage": _STAGE.get(status, 1),
            "priority": "high" if value > 3000000 else "normal",
            "requestedCover": {"type": cover, "periodFrom": self.d(period_from), "periodTo": self.d(period_to),
                               "sumInsured": value if cover != "third_party" else 0, "extras": extras},
            "vehicle": vehicle, "drivers": drivers,
            "documentIds": [], "extractionId": None, "quoteIds": [], "selectedQuoteOptionId": None,
            "policyId": None, "debitNoteId": None, "checklist": [], "validation": None,
            "gates": {}, "sla": None, "timeline": [], "seeded": True,
            "createdAt": self.iso(created), "updatedAt": self.iso(created),
        }

        # Documents + checklist
        kinds = (["risk_note", "logbook", "kra_pin", "national_id"] if business == "renewal"
                 else ["logbook", "national_id", "kra_pin", "driving_licence", "address_proof", "purchase_bill"])
        if value > 2000000 and business == "new_business":
            kinds.append("valuation")
        doc_by_kind: dict[str, str] = {}
        all_ids: list[str] = []
        for k in kinds:
            lines = {
                "proposal_form": [("Proposer", cust["fullName"]), ("Registration", reg), ("Make / model", f"{make} {model}"),
                                  ("Cover", _COVER_LABEL[cover]), ("Ex-showroom value", rs(value)), ("Signed", "Yes")],
                "risk_note": [("Insured", cust["fullName"]), ("Registration", reg), ("Cover", _COVER_LABEL[cover]),
                              ("Ex-showroom value", rs(value))],
                "logbook": [("Registration", reg), ("Make", make), ("Model", model), ("Body", body),
                            ("Year", str(yom)), ("Chassis", vehicle["chassisNo"]), ("Owner", cust["fullName"])],
                "kra_pin": [("Taxpayer", cust["fullName"]), ("PIN", cust["kraPin"])],
                "national_id": [("Name", cust["fullName"]), ("ID number", cust["nationalId"] or cust.get("companyRegNo") or "—"),
                                ("Date of birth", cust["dateOfBirth"] or "—")],
                "driving_licence": [("Holder", cust["fullName"]), ("Licence no.", f"DL-{self.rng.randint(1000000, 9999999)}"),
                                    ("Class", "BCE"), ("Expiry", f"{self.now.year + 3}-06-30")],
                "address_proof": [("Customer", cust["fullName"]), ("Document", "KPLC electricity bill"),
                                  ("Address", cust.get("physicalAddress") or cust.get("town") or "Nairobi"), ("Bill date", self.d(created - timedelta(days=20)))],
                "purchase_bill": [("Seller", "Toyota Kenya Ltd"), ("Buyer", cust["fullName"]), ("Vehicle", f"{reg} {make} {model}"),
                                  ("Price", rs(value))],
                "valuation": [("Valuer", "Regent Valuers Ltd"), ("Vehicle", f"{reg} {make} {model}"),
                              ("Market value", rs(value)), ("Forced-sale value", rs(int(value * 0.7)))],
            }[k]
            fname = {"proposal_form": "proposal_form_signed.pdf", "risk_note": f"risk_note_{reg.replace(' ', '')}.pdf",
                     "logbook": f"logbook_{reg.replace(' ', '')}.jpg", "kra_pin": "kra_pin_certificate.pdf",
                     "national_id": "national_id.jpg", "valuation": "valuation_report.pdf",
                     "driving_licence": "driving_licence.jpg", "address_proof": "kplc_electricity_bill.pdf",
                     "purchase_bill": "vehicle_purchase_invoice.pdf"}[k]
            new_id = self.add_doc(created, k, cust["fullName"], case_id=case_id, lines=lines,
                                  fname=fname, uploaded_by=actor_c or broker)
            doc_by_kind.setdefault(CHECKLIST_KEY.get(k, k), new_id)
            all_ids.append(new_id)
        case["documentIds"] = all_ids
        checklist_cfg = self.cfg["checklists"]["MOTOR_PRIVATE"][business]
        for item in checklist_cfg:
            key = item["key"]
            required = item["required"] or (key == "valuation" and value > 2000000)
            entry: Rec = {"key": key, "label": item["label"], "required": required}
            if key in doc_by_kind:
                entry.update(status="present", documentId=doc_by_kind[key])
            elif key == "valuation":
                entry.update(status="not_applicable", note="Sum insured below threshold")
            else:
                entry.update(status="not_applicable" if not required else "missing")
            case["checklist"].append(entry)

        # Timeline + gates, walked forward from creation.
        t = created
        tl = case["timeline"]

        def ev(delta_min: float, actor: str | None, role: str, event: str, label: str, meta: Rec | None = None) -> datetime:
            nonlocal t
            t = t + timedelta(minutes=delta_min)
            if t > self.now:
                t = self.now - timedelta(minutes=1)
            tl.append({"at": self.iso(t), "actor": actor, "actorRole": role, "event": event, "label": label, "meta": meta or {}})
            return t

        def gate(stage: int, at: datetime, status_: str = "approved", comment: str | None = None, by: str = broker) -> None:
            case["gates"][str(stage)] = {"status": status_, "by": by, "at": self.iso(at), "comment": comment, "modifications": []}

        tl.append({"at": self.iso(created), "actor": actor_c or broker, "actorRole": "customer" if actor_c else "broker",
                   "event": "case_created",
                   "label": "Application submitted to broker" if channel == "customer_portal" else
                   ("Submission received by email" if channel == "email_to_portal" else "Submission created by broker"),
                   "meta": {"channel": channel}})
        self.audit(created, actor_c or broker, "customer" if actor_c else "broker", "case.create", "case", case_id,
                   f"Case created via {channel.replace('_', ' ')}", {}, {"status": "submitted_to_broker"})

        # Flow B: the broker submits the proposal, the underwriter accepts and issues the FINAL quote,
        # the broker sends it, the customer accepts, then the policy is issued.
        order = ["submitted_to_broker", "proposal_review", "underwriting_pool", "underwriting_review",
                 "awaiting_checker", "awaiting_customer_quote", "policy_active"]
        reach = {"withdrawn": 5, "uw_rejected": 3}.get(status, order.index(status) if status in order else 0)
        span_min = max(30.0, ((issued_at or self.now) - created).total_seconds() / 60.0)
        step = span_min / 9
        pending: Rec = {"status": "pending", "by": None, "at": None, "comment": None, "modifications": []}

        if status == "submitted_to_broker":
            case["gates"]["1"] = dict(pending)
        if reach >= 1:
            a = ev(step * 0.6, broker, "broker", "gate_approved", "Document set approved", {"stage": 1})
            gate(1, a)
            ev(step * 0.1, broker, "broker", "extraction_completed", "Documents read and data extracted")
            extraction = self.make_extraction(case, cust, a + timedelta(minutes=2))
            case["extractionId"] = extraction["id"]
            a = ev(step * 0.6, broker, "broker", "gate_approved", "Extracted data confirmed", {"stage": 2})
            gate(2, a)
            case["validation"] = {
                "completeness": 1.0, "mandatoryFieldsMissing": [], "mismatches": [],
                "businessRules": [{"rule": "required_documents_complete", "label": "Required documents complete", "pass": True, "severity": "blocker", "detail": None, "ruleIds": []},
                                  {"rule": "kra_pin_format", "label": "KRA PIN format valid", "pass": True, "severity": "blocker", "detail": None, "ruleIds": []},
                                  {"rule": "cross_document_match", "label": "Cross-document fields match", "pass": True, "severity": "blocker", "detail": None, "ruleIds": []},
                                  {"rule": "period_dates_valid", "label": "Period dates valid", "pass": True, "severity": "blocker", "detail": None, "ruleIds": []},
                                  {"rule": "sum_insured_present", "label": "Sum insured present", "pass": True, "severity": "blocker", "detail": None, "ruleIds": []},
                                  {"rule": "rating_tables_applied", "label": "Rating tables available", "pass": True, "severity": "blocker", "detail": None, "ruleIds": []}],
                "duplicateCheck": {"run": True, "duplicateFound": False, "matchedPolicyNo": None, "note": "No active policy for this vehicle in the core"},
                "lowConfidence": {"review": [], "block": []}, "blockers": [], "missingDocuments": [],
            }
        if status == "proposal_review":
            case["gates"]["3"] = dict(pending)
        elif reach >= 2:
            a = ev(step * 0.5, broker, "broker", "gate_approved", "Proposal pack submitted to underwriting", {"stage": 3})
            gate(3, a)
            case["sla"] = {"startedAt": self.iso(a), "targetMinutes": self.cfg["sla"]["underwritingMinutes"],
                           "breached": False, "pausedForBrokerInput": False}
        if status in ("underwriting_pool", "underwriting_review"):
            case["gates"]["4"] = dict(pending)
        if reach >= 3:
            ev(step * 0.3, uw, "underwriter", "picked_up", "Picked up by underwriter")
            case["assignedUnderwriterUserId"] = uw
        if status == "awaiting_checker":
            a = ev(step * 0.4, uw, "underwriter", "maker_accepted", "Risk accepted by underwriter (maker)", {"stage": 4})
            case["gates"]["4"] = {"status": "awaiting_checker", "by": uw, "at": self.iso(a),
                                  "comment": "Clean risk; tracker fitted. Accept at standard terms.", "modifications": [],
                                  "makerChecker": {"required": True,
                                                   "reasons": ["IDV above ₹25,00,000 (MP-UW-02)"],
                                                   "maker": {"by": uw, "at": self.iso(a), "decision": "approve"},
                                                   "checker": None}}
            pq = self.make_quote(case, cust, a + timedelta(minutes=5))
            pq.update(status="pending_checker", sentAt=None, sentBy=None,
                      makerChecker={"required": True, "reasons": ["IDV above ₹25,00,000 (MP-UW-02)"]})
            case["gates"]["4"]["quoteId"] = pq["id"]
        if status == "uw_rejected":
            reason = _REJECT_REASONS.get(reg, "Risk declined.")
            a = ev(step * 0.6, uw, "underwriter", "gate_rejected", "Declined by underwriter", {"stage": 4, "comment": reason})
            gate(4, a, "rejected", reason, by=uw)
            self.audit(a, uw, "underwriter", "gate.reject", "case", case_id, "Underwriting declined",
                       {"status": "underwriting_review"}, {"status": "uw_rejected"})
        if reach >= 5:
            a = ev(step * 0.4, uw, "underwriter", "gate_approved", "Risk accepted by underwriter", {"stage": 4})
            gate(4, a, by=uw)
            quote = self.make_quote(case, cust, a + timedelta(minutes=10))
            a = ev(step * 0.4, uw, "underwriter", "quote_issued", "Final quote issued by underwriter", {"quoteId": quote["id"]})
            a = ev(step * 0.3, broker, "broker", "quote_sent", "Quote sent to customer", {"quoteId": quote["id"]})
            if status == "withdrawn":
                case["gates"]["5"] = {"status": "pending", "by": None, "at": None, "comment": None, "modifications": [],
                                      "brokerApproval": {"by": broker, "at": self.iso(a)}}
                w = ev(step, None, "customer", "case_withdrawn", "Application withdrawn by customer",
                       {"reason": "Customer sold the vehicle"})
                quote["status"] = "expired"
                self.audit(w, broker, "broker", "case.withdraw", "case", case_id, "Withdrawn at customer's request",
                           {"status": "awaiting_customer_quote"}, {"status": "withdrawn"})
            elif status == "awaiting_customer_quote":
                case["gates"]["5"] = {"status": "awaiting_customer", "by": None, "at": None, "comment": None,
                                      "modifications": [], "brokerApproval": {"by": broker, "at": self.iso(a)}}
                quote["status"] = "sent_to_customer"
            else:
                c_at = ev(step * 0.8, None, "customer", "quote_accepted",
                          f"Customer accepted {quote['options'][0]['name']}", {"optionId": quote["options"][0]["id"]})
                gate(5, c_at)
                case["gates"]["5"]["brokerApproval"] = {"by": broker, "at": self.iso(a)}
                quote["status"] = "customer_approved"
                quote["customerDecision"] = {"optionId": quote["options"][0]["id"], "at": self.iso(c_at), "comment": None}
                case["selectedQuoteOptionId"] = quote["options"][0]["id"]
        if status == "policy_active":
            ev(step * 0.2, None, "system", "core_pushed", "Submission accepted by APAG core")
            assert issued_at is not None
            t = issued_at - timedelta(minutes=20)
            a = ev(10, uw, "underwriter", "gate_approved", "Policy issued by underwriter and documents released", {"stage": 6})
            gate(6, a, by=uw)
            a = ev(5, broker, "broker", "gate_approved", "Payment link sent to customer", {"stage": 7})
            gate(7, a)
        case["updatedAt"] = tl[-1]["at"]
        return case

    def make_extraction(self, case: Rec, cust: Rec, at: datetime) -> Rec:
        v = case["vehicle"]
        rc = case["requestedCover"]

        def f(path: str, label: str, group: str, value: Any, kind: str) -> Rec:
            conf = round(self.rng.uniform(0.86, 0.99), 2)
            d = CANON.get(path)
            return {"path": path, "label": label, "group": group, "kind": d.kind if d else "str", "value": value, "confidence": conf,
                    "documentId": next((c.get("documentId") for c in case["checklist"] if c["key"] == CHECKLIST_KEY.get(kind, kind)), None),
                    "docType": kind, "sourcePage": 1, "verbatim": str(value), "originalValue": value, "corrected": False,
                    "correctedBy": None, "source": "seeded", "sources": [], "needsConfirmation": False, "resolution": None}

        proposal = "risk_note" if case["businessType"] == "renewal" else "intake"
        fields = [
            f("insured.fullName", "Insured name", "customer", cust["fullName"], proposal),
            f("insured.kraPin", "KRA PIN", "customer", cust["kraPin"], "kra_pin"),
            f("insured.nationalId", "National ID", "customer", cust["nationalId"], "national_id"),
            f("insured.phone", "Phone", "customer", cust["phone"], proposal),
            f("vehicle.registrationNo", "Registration number", "vehicle", v["registrationNo"], "logbook"),
            f("vehicle.make", "Make", "vehicle", v["make"], "logbook"),
            f("vehicle.model", "Model", "vehicle", v["model"], "logbook"),
            f("vehicle.chassisNo", "Chassis number", "vehicle", v["chassisNo"], "logbook"),
            f("vehicle.engineNo", "Engine number", "vehicle", v["engineNo"], "logbook"),
            f("vehicle.yearOfManufacture", "Year of manufacture", "vehicle", v["yearOfManufacture"], "logbook"),
            f("vehicle.bodyType", "Body type", "vehicle", v["bodyType"], "logbook"),
            f("cover.type", "Cover type", "cover", rc["type"], proposal),
            f("cover.sumInsured", "Sum insured", "cover", rc["sumInsured"], proposal),
            f("cover.periodFrom", "Period from", "cover", rc["periodFrom"], proposal),
            f("cover.periodTo", "Period to", "cover", rc["periodTo"], proposal),
            f("drivers.0.name", "Main driver", "drivers", case["drivers"][0]["name"], proposal),
            f("declaration.signaturePresent", "Declaration signed", "declaration", True, proposal),
        ]
        ex = {
            "id": self.uid("EXT"), "caseId": case["id"], "runAt": self.iso(at), "source": "seeded",
            "model": None, "durationMs": self.rng.randint(5200, 9800),
            "overallConfidence": round(sum(x["confidence"] for x in fields) / len(fields), 2),
            "fields": fields, "mismatches": [], "missingItems": [], "rawResponsePath": None,
            "seeded": True, "createdAt": self.iso(at), "updatedAt": self.iso(at),
        }
        self.c["extractions"].append(ex)
        return ex

    def rating_input(self, case: Rec, extras: list[str] | None = None) -> RatingInput:
        rc = case["requestedCover"]
        return RatingInput(
            cover_type=rc["type"], sum_insured=case["vehicle"]["estimatedValue"],
            extras=list(rc["extras"] if extras is None else extras),
            driver_ages=[d["age"] for d in case["drivers"]],
            any_convictions=any(d["convictionsLast5Years"] for d in case["drivers"]),
            year_of_manufacture=case["vehicle"]["yearOfManufacture"],
            inception_year=int(rc["periodFrom"][:4]),
            anti_theft_device=bool(case["vehicle"]["antiTheftDevice"]),
            business_type=case["businessType"],
            claim_free_years=self.rng.randint(1, 4) if case["businessType"] == "renewal" else 0,
            vehicle_type=case["vehicle"].get("vehicleType") or "four_wheeler",
            cubic_capacity=case["vehicle"].get("cubicCapacity"),
        )

    def make_quote(self, case: Rec, cust: Rec, at: datetime) -> Rec:
        qid = self.ref("quote", at)
        options = build_options(self.cfg, self.rating_input(case))
        q = {
            "id": qid, "caseId": case["id"], "generatedAt": self.iso(at),
            "validUntil": self.d(at + timedelta(days=self.cfg["payments"]["quoteValidDays"])),
            "options": options, "status": "sent_to_customer",
            "customerDecision": {"optionId": None, "at": None, "comment": None},
            "product": case.get("product", "MOTOR_PRIVATE"), "generatedBy": "USR-003", "amendments": {}, "amended": False,
            "makerChecker": {"required": False, "reasons": []}, "ruleBookVersion": "2026.11", "explanation": None, "rationale": {},
            "coveringNote": None, "sentAt": self.iso(at), "sentBy": "USR-001",
            "seeded": True, "createdAt": self.iso(at), "updatedAt": self.iso(at),
        }
        self.c["quotes"].append(q)
        case["quoteIds"].append(qid)
        return q

    # ---- policies & money -----------------------------------------------
    def policy_docs(self, pno: str, issued: datetime, lines: list[tuple[str, str]], *, life: bool = False) -> Rec:
        slug = pno.replace("/", "-")
        out: Rec = {}
        for kind, title in (("schedule", "Policy Schedule"), ("policy", "Policy Document"),
                            ("certificate", "Life Certificate" if life else "Motor Certificate"), ("debitNote", "Debit Note")):
            fname = {"debitNote": "debit-note"}.get(kind, kind)
            rel = f"generated/{slug}-{fname}.pdf"
            make_pdf(self.dir / rel, f"{title} — {pno}", lines, subtitle="ACMA Insurance · via Savanna Brokers Ltd")
            out[kind] = {"path": rel, "generatedAt": self.iso(issued)}
        if not life:
            out["certificate"]["dmvicRef"] = f"IIB/{issued:%Y}/{self.rng.randint(8000000, 8999999)}"
        return out

    def make_life_policy(self, *, cust_id: str, plan: str, sum_assured: int, term: int | None, freq: str,
                         period_from: date, issued: datetime, status: str, beneficiaries: list[tuple[str, str, int]]) -> Rec:
        """A Life policy in force (annual premium, renewable): the policies a broker can renew."""
        rates = {"term": 0.0014, "whole_life": 0.015, "endowment": 0.047, "education": 0.042, "funeral": 0.006}
        pno = self.ref("lifePolicy", issued)
        period_to = period_from + timedelta(days=364)
        base = int(round(sum_assured * rates[plan] / 10) * 10)
        gst_rate = 0.045 if plan in ("whole_life", "endowment", "education") else 0.18
        gst = int(round(base * gst_rate))
        gross = base + gst
        commission = int(round(base * 0.25))
        net = gross - commission
        plan_label = LIFE_PLAN_LABEL[plan]
        lines = [("Insured", _CUST_NAMES[cust_id]), ("Plan", plan_label), ("Period", f"{period_from:%d %b %Y} – {period_to:%d %b %Y}"),
                 ("Sum assured", rs(sum_assured)), ("Annual premium (with GST)", rs(gross))]
        pol = {
            "id": pno, "caseId": None, "customerId": cust_id, "organisationId": "ORG-SAVANNA", "product": "LIFE",
            "status": status, "coverType": plan, "periodFrom": self.d(period_from), "periodTo": self.d(period_to),
            "sumInsured": sum_assured, "grossPremium": gross, "commission": commission, "netToInsurer": net,
            "breakdown": {"basicPremium": base, "basicBasis": {"ratePerAnnum": rates[plan]}, "loadings": [], "ncd": None,
                          "extras": [], "subtotal": base,
                          "levies": [{"key": "gst", "label": f"GST ({gst_rate * 100:g}%)", "amount": gst, "ruleId": "IN-GST-02" if gst_rate < 0.18 else "IN-GST-01", "rate": gst_rate}],
                          "totalPayable": gross, "commission": commission, "commissionRate": 0.25, "netToInsurer": net, "currency": "INR"},
            "life": {"planType": plan, "sumAssured": sum_assured, "termYears": term, "premiumFrequency": freq,
                     "beneficiaries": [{"fullName": n, "relationship": r, "share": s} for n, r, s in beneficiaries]},
            "limits": {}, "excesses": {}, "clauses": [], "issuedAt": self.iso(issued), "issuedBy": "USR-003",
            "documents": self.policy_docs(pno, issued, lines, life=True), "debitNoteId": None, "renewalOf": None,
            "endorsements": [], "wordingSource": "seeded", "source": "core_migration",
            "seeded": True, "createdAt": self.iso(issued), "updatedAt": self.iso(issued),
        }
        self.c["policies"].append(pol)
        return pol

    def make_life_policies(self) -> None:
        # (customer, plan, sum assured, term, frequency, days until the period ends (negative = lapsed), beneficiaries)
        book = [
            ("CUS-1001", "education", 1_500_000, 12, "annual", 25, [("Aarav Chauhan", "Child", 100)]),
            ("CUS-1002", "whole_life", 3_000_000, None, "annual", 70, [("Peter Kamau", "Spouse", 100)]),
            ("CUS-1003", "endowment", 2_500_000, 15, "quarterly", 12, [("Grace Odhiambo", "Spouse", 100)]),
            ("CUS-1004", "term", 4_000_000, 15, "monthly", 200, [("Ali Hassan", "Spouse", 100)]),
            ("CUS-1005", "term", 8_000_000, 25, "monthly", -20, [("Ruth Langat", "Spouse", 60), ("Kevin Langat", "Child", 40)]),
            ("CUS-1006", "funeral", 500_000, None, "monthly", 120, [("Janet Ouma", "Parent", 100)]),
        ]
        for cust_id, plan, sa, term, freq, days_left, bens in book:
            period_to = self.ago(-days_left).date()
            period_from = period_to - timedelta(days=364)
            issued = datetime.combine(period_from - timedelta(days=1), datetime.min.time()).replace(tzinfo=self.now.tzinfo)
            self.make_life_policy(cust_id=cust_id, plan=plan, sum_assured=sa, term=term, freq=freq, period_from=period_from,
                                  issued=issued, status="active" if days_left >= 0 else "lapsed", beneficiaries=bens)

    def make_policy(self, *, case: Rec | None, cust_id: str, vehicle: Rec, cover: str, extras: list[str],
                    option: Rec, issued: datetime, period_from: date, status: str) -> Rec:
        pno = self.ref("policy", issued)
        b = option["breakdown"]
        period_to = period_from + timedelta(days=364)
        clauses = (["Agreed value clause"] if cover == "comprehensive" else []) + [_EXTRA_CLAUSES[e] for e in extras if e in _EXTRA_CLAUSES]
        lines = [("Insured", _CUST_NAMES[cust_id]), ("Vehicle", f"{vehicle['registrationNo']} {vehicle['make']} {vehicle['model']}"),
                 ("Cover", _COVER_LABEL[cover]), ("Period", f"{period_from:%d %b %Y} – {period_to:%d %b %Y}"),
                 ("IDV", rs(option['sumInsured']) if option['sumInsured'] else "Not applicable"), ("Total premium (with GST)", rs(b['totalPayable']))]
        pol = {
            "id": pno, "caseId": case["id"] if case else None, "customerId": cust_id, "organisationId": "ORG-SAVANNA",
            "status": status, "coverType": cover, "periodFrom": self.d(period_from), "periodTo": self.d(period_to),
            "sumInsured": option["sumInsured"], "grossPremium": b["totalPayable"], "commission": b["commission"],
            "netToInsurer": b["netToInsurer"], "breakdown": b, "vehicle": vehicle, "limits": option["limits"],
            "excesses": option["excesses"], "clauses": clauses, "issuedAt": self.iso(issued), "issuedBy": "USR-003",
            "product": "MOTOR_PRIVATE",
            "documents": self.policy_docs(pno, issued, lines), "debitNoteId": None, "renewalOf": None,
            "endorsements": [], "wordingSource": "seeded", "source": "portal" if case else "core_migration",
            "seeded": True, "createdAt": self.iso(issued), "updatedAt": self.iso(issued),
        }
        self.c["policies"].append(pol)
        return pol

    def make_payment(self, *, leg: str, dn: Rec, method: str, at: datetime, status: str = "confirmed",
                     recon: str = "matched", failure: str | None = None) -> Rec:
        pid = self.ref("payment")
        cust = self.customers[next(p for p in self.c["policies"] if p["id"] == dn["policyId"])["customerId"]]
        handle = cust["fullName"].split()[0].lower()[:2]
        detail = {"upi": {"vpa": f"{handle}•••@okhdfcbank"},
                  "net_banking": {"bank": "State Bank of India"},
                  "bank_transfer": {"bank": "HDFC Bank", "reference": f"NEFT-APA-{self.rng.randint(100000, 999999)}"},
                  "card": {"brand": "Visa", "last4": f"{self.rng.randint(1000, 9999)}"}}[method]
        if leg == "insurer_to_broker":
            payout = dn["brokerPayout"]["amount"] if dn["brokerPayout"].get("amount") is not None else dn["commission"]
            payer, payer_l, payee, payee_l, amount = "APAG", "ACMA Insurance", "ORG-SAVANNA", "Savanna Brokers Ltd", payout
            detail = {"bank": "HDFC Bank", "reference": f"NEFT-APA-PAYOUT-{self.rng.randint(1000, 9999)}"}
        else:
            payer, payer_l, payee, payee_l, amount = cust["id"], cust["fullName"], "APAG", "ACMA Insurance", dn["grossAmount"]
        confirmed = status == "confirmed"
        gw = "".join(self.rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(10))
        timeline = [{"at": self.iso(at), "event": "initiated"}, {"at": self.iso(at + timedelta(seconds=3)), "event": "gateway_accepted"}]
        if confirmed:
            timeline.append({"at": self.iso(at + timedelta(seconds=19)), "event": "confirmed"})
            if recon == "matched":
                timeline.append({"at": self.iso(at + timedelta(seconds=25)), "event": "reconciled"})
        else:
            timeline.append({"at": self.iso(at + timedelta(seconds=60)), "event": "failed"})
        p = {
            "id": pid, "leg": leg, "debitNoteId": dn["id"], "policyId": dn["policyId"], "claimId": None,
            "payerId": payer, "payerLabel": payer_l, "payeeId": payee, "payeeLabel": payee_l,
            "amount": amount, "currency": "INR", "method": method, "methodDetail": detail, "status": status,
            "gatewayRef": gw if confirmed else None, "receiptNo": self.ref("receipt") if confirmed else None,
            "initiatedAt": self.iso(at), "confirmedAt": self.iso(at + timedelta(seconds=19)) if confirmed else None,
            "reconciliation": {"status": recon if confirmed else "not_applicable",
                               "matchedAt": self.iso(at + timedelta(seconds=25)) if recon == "matched" and confirmed else None,
                               "exceptionReason": ("Bank credit received without debit-note reference; awaiting manual match"
                                                   if recon == "pending" else None)},
            "failureReason": failure, "timeline": timeline, "idempotencyKey": f"{dn['id']}:{leg}:1",
            "organisationId": "ORG-SAVANNA",
            "payouts": [{"debitNoteId": dn["id"], "policyId": dn["policyId"], "amount": amount}] if leg == "insurer_to_broker" else None,
            "seeded": True, "createdAt": self.iso(at), "updatedAt": self.iso(at),
        }
        self.c["payments"].append(p)
        return p

    def make_debit_note(self, pol: Rec, case: Rec, plan: tuple, issued: datetime) -> Rec:
        outcome, c_method, i_method = plan
        dn_id = self.ref("debitNote", issued)
        due = issued + timedelta(days=self.cfg["payments"]["debitNoteDueDays"])
        v = pol.get("vehicle") or {}
        b = pol["breakdown"]
        life = pol.get("product") == "LIFE"
        subject = (LIFE_PLAN_LABEL.get(str((pol.get("life") or {}).get("planType")), "Life cover") if life else v.get("registrationNo"))
        dn: Rec = {
            "id": dn_id, "policyId": pol["id"], "caseId": case["id"], "issuedAt": self.iso(issued),
            "dueDate": self.d(due), "payee": "ACMA Insurance",
            "grossAmount": pol["grossPremium"], "commission": pol["commission"], "netAmount": pol["netToInsurer"],
            "premiumExGst": b["subtotal"], "gst": sum(x["amount"] for x in b["levies"]),
            "narration": f"{'Life' if life else 'Motor'} — {subject} — {date.fromisoformat(pol['periodFrom']):%d %b %y} to {date.fromisoformat(pol['periodTo']):%d %b %y}",
            "customerLeg": {"status": "pending", "paymentId": None, "paidAt": None},
            "brokerPayout": {"status": "pending", "suggested": pol["commission"], "amount": None, "decidedBy": None, "decidedAt": None, "note": None,
                             "paymentId": None, "paidAt": None, "dueDate": None},
            "insurerLink": {"token": uuid.uuid4().hex[:12], "url": f"/customer/pay/{dn_id}", "payee": "ACMA Insurance", "gateway": "APA payment gateway",
                            "amount": pol["grossPremium"], "dueDate": self.d(due), "createdAt": self.iso(issued), "createdBy": "USR-003"},
            "status": "outstanding", "seeded": True, "createdAt": self.iso(issued), "updatedAt": self.iso(issued),
        }
        assert dn["commission"] + dn["netAmount"] == dn["grossAmount"]
        self.c["debit_notes"].append(dn)
        pol["debitNoteId"] = dn_id
        case["debitNoteId"] = dn_id
        if outcome == "outstanding_failed":
            self.make_payment(leg="customer_to_insurer", dn=dn, method=c_method, at=issued + timedelta(days=2, hours=3),
                              status="failed", failure="The UPI request expired before it was approved. No money left the customer's account.")
        if c_method and outcome != "outstanding_failed":
            paid_at = issued + timedelta(hours=self.rng.randint(2, 30))
            p = self.make_payment(leg="customer_to_insurer", dn=dn, method=c_method, at=paid_at,
                                  recon="pending" if outcome == "part_pending_match" else "matched")
            dn["customerLeg"] = {"status": "paid", "paymentId": p["id"], "paidAt": p["confirmedAt"], "payee": "ACMA Insurance"}
            payout_due = paid_at + timedelta(days=self.cfg["payments"].get("brokerPayoutDays", 30))
            dn["brokerPayout"]["dueDate"] = self.d(payout_due)
            if outcome in ("settled", "overdue"):
                # APA decided the payout (here: the suggested figure, rounded down to the rupee hundred on one note to show a decision).
                amount = dn["commission"] - (dn["commission"] % 100 if outcome == "overdue" else 0)
                dn["brokerPayout"].update(status="decided", amount=amount, decidedBy="USR-003", decidedAt=self.iso(paid_at + timedelta(days=1)))
                dn["commission"], dn["netAmount"] = amount, dn["grossAmount"] - amount
                if outcome == "overdue":
                    dn["brokerPayout"]["dueDate"] = self.d(self.now - timedelta(days=3))
        if i_method:
            paid_at = issued + timedelta(days=self.rng.randint(8, 20))
            p = self.make_payment(leg="insurer_to_broker", dn=dn, method=i_method, at=paid_at)
            dn["brokerPayout"].update(status="paid", paymentId=p["id"], paidAt=p["confirmedAt"], receiptNo=p["receiptNo"])
        dn["status"] = debit_note_status(dn, self.now)
        return dn

    # ---- the main build --------------------------------------------------
    def build(self) -> None:
        self.c["users"] = [dict(u) for u in USERS]
        self.c["organisations"] = [dict(ORGANISATION), dict(INSURER)]
        self.c["customers"] = list(self.customers.values())

        # Legacy core-migrated policies first (lowest policy numbers, issued last year).
        for cust_id, veh, cover, extras, days, status in _LEGACY:
            issued = self.ago(days)
            reg, make, model, body, yom, cc, value, anti = veh
            vehicle = {"registrationNo": reg, "make": make, "model": model, "bodyType": body, "yearOfManufacture": yom,
                       "cubicCapacity": cc, "estimatedValue": value, "antiTheftDevice": anti}
            inp = RatingInput(cover, value, extras, [40], False, yom, issued.year, bool(anti), cubic_capacity=cc)
            opt = build_options(self.cfg, inp)[0]
            pol = self.make_policy(case=None, cust_id=cust_id, vehicle=vehicle, cover=cover, extras=extras,
                                   option=opt, issued=issued, period_from=(issued + timedelta(days=1)).date(), status=status)
            if status == "cancelled":
                pol["cancellation"] = {"reason": "Vehicle sold", "effectiveDate": self.d(self.ago(90)), "by": "USR-001"}

        self.make_life_policies()

        # Issued cases → policy + debit note + payments
        issued_cases: list[tuple[Rec, Rec, Rec]] = []
        for (cust_id, veh, cover, extras, days, business), plan in zip(_ISSUED, _DN_PLAN, strict=True):
            issued = self.ago(days, hours=self.rng.randint(1, 6))
            created = issued - timedelta(days=self.rng.uniform(1.5, 3.5))
            case = self.make_case("policy_active", cust_id, veh, cover, extras, created, business,
                                  "customer_portal" if cust_id == "CUS-1001" else self.rng.choice(["broker_upload", "customer_portal", "email_to_portal"]),
                                  issued_at=issued)
            quote = next(q for q in self.c["quotes"] if q["id"] == case["quoteIds"][-1])
            opt = quote["options"][0]
            pol = self.make_policy(case=case, cust_id=cust_id, vehicle=case["vehicle"], cover=cover, extras=extras,
                                   option=opt, issued=issued, period_from=date.fromisoformat(case["requestedCover"]["periodFrom"]),
                                   status="active")
            case["policyId"] = pol["id"]
            dn = self.make_debit_note(pol, case, plan, issued)
            if dn["customerLeg"]["status"] == "paid":
                case["timeline"].append({"at": dn["customerLeg"]["paidAt"], "actor": None, "actorRole": "customer",
                                         "event": "payment_confirmed", "label": "Premium paid — policy active", "meta": {}})
            case["timeline"].append({"at": self.iso(issued), "actor": "USR-001", "actorRole": "broker",
                                     "event": "policy_issued", "label": f"Policy {pol['id']} issued", "meta": {"policyId": pol["id"]}})
            case["timeline"].sort(key=lambda e: e["at"])
            self.c["cases"].append(case)
            issued_cases.append((case, pol, dn))

        for status, cust_id, veh, cover, extras, days, business, channel in _OTHER:
            created = self.ago(days)
            self.c["cases"].append(self.make_case(status, cust_id, veh, cover, extras, created, business, channel))

        # SLA story for the underwriting pool: one breached, one at risk, others healthy.
        for case in self.c["cases"]:
            if case["status"] in ("underwriting_pool", "underwriting_review", "awaiting_checker"):
                reg = case["vehicle"]["registrationNo"]
                minutes_in = {"KDQ 600T": 262, "KCZ 731N": 205, "KDR 128U": 95, "KDS 909V": 150}.get(reg, 60)
                case["sla"] = {"startedAt": self.iso(self.ago(minutes=minutes_in)),
                               "targetMinutes": self.cfg["sla"]["underwritingMinutes"],
                               "breached": minutes_in > self.cfg["sla"]["underwritingMinutes"],
                               "pausedForBrokerInput": False}
            if case["status"] == "submitted_to_broker":
                case["sla"] = {"startedAt": case["createdAt"], "targetMinutes": self.cfg["sla"]["quoteMinutes"],
                               "breached": False, "pausedForBrokerInput": False}

        self.c["cases"].sort(key=lambda c: c["id"])
        self.make_claims(issued_cases)
        self.make_tickets(issued_cases)
        self.make_messages_and_notifications(issued_cases)
        self.make_workflow_runs()
        # Life cases last, so every Motor reference above stays as it was (tests and the demo script name them).
        from app.store.seed_life import add_life_cases
        add_life_cases(self)
        self.c["audit"].sort(key=lambda a: a["at"])
        self.c["notifications"].sort(key=lambda n: n["createdAt"])

    def make_claims(self, issued: list[tuple[Rec, Rec, Rec]]) -> None:
        by_reg = {p["vehicle"]["registrationNo"]: p for p in self.c["policies"] if p.get("vehicle")}
        specs = [
            # reg, status, incidentDaysAgo, type, location, description, estimate, assessed, salvage
            ("KDF 148A", "awaiting_documents", 5, "own_damage", "Waiyaki Way, Westlands",
             "Side-swiped by a matatu while changing lanes; nearside doors scratched and dented.", 95000, None, 0),
            ("KDB 642K", "under_assessment", 12, "own_damage", "Ngong Road, Nairobi",
             "Rear-ended at a junction; rear bumper and tailgate damaged.", 185000, None, 0),
            ("KDC 233Q", "approved", 25, "windscreen", "Nakuru–Eldoret highway",
             "Windscreen cracked by a stone thrown up by a lorry.", 48000, 46500, 0),
            ("KCX 412G", "settled", 60, "own_damage", "Links Road, Nyali",
             "Hit a kerb avoiding a cyclist; front suspension and wheel damaged.", 120000, 112000, 4000),
        ]
        for reg, status, days, ctype, loc, desc, est, assessed, salvage in specs:
            pol = by_reg[reg]
            cust = self.customers[pol["customerId"]]
            intimated = self.ago(days - 1, hours=4)
            cid = self.ref("claim", intimated)
            # The same settlement engine the portal uses (depreciation on parts, compulsory deductible), so seeded figures add up.
            from app.services.claim_service import compute_settlement
            book = json.loads((Path(__file__).parent / "seed_assets" / "rules.json").read_text(encoding="utf-8"))
            rules = {r["id"]: r for r in book["rules"]}
            engine = compute_settlement(pol, ctype, int(assessed or est), int(salvage), rules, self.cfg, incident_date=self.d(self.ago(days)))
            excess = int(engine["excess"])
            if assessed:
                assessed = int(engine["assessedAmount"])
            req = []
            doc_ids = []
            for item in self.cfg["checklists"]["CLAIM"]:
                present = not (status == "awaiting_documents" and item["key"] == "driving_licence")
                did = None
                if present:
                    kind = {"damage_photos": "damage_photo"}.get(item["key"], item["key"])
                    did = self.add_doc(intimated + timedelta(hours=1), kind, cust["fullName"], claim_id=cid,
                                       lines=[("Claim", cid), ("Vehicle", reg), ("Insured", cust["fullName"])],
                                       fname=f"{item['key']}.{'jpg' if kind == 'damage_photo' else 'pdf'}",
                                       uploaded_by="USR-001")
                    doc_ids.append(did)
                req.append({"key": item["key"], "label": item["label"], "status": "present" if present else "missing",
                            "documentId": did})
            net = int(engine["netPayable"]) if assessed else None
            tl = [{"at": self.iso(intimated), "actor": "USR-001", "actorRole": "broker", "event": "claim_intimated",
                   "label": "Claim intimated", "meta": {}},
                  {"at": self.iso(intimated + timedelta(minutes=12)), "actor": None, "actorRole": "system",
                   "event": "claim_registered", "label": "Registered with APAG core", "meta": {}}]
            if status == "awaiting_documents":
                tl.append({"at": self.iso(intimated + timedelta(hours=2)), "actor": "USR-001", "actorRole": "broker",
                           "event": "documents_requested", "label": "Driving licence requested from customer", "meta": {"items": ["driving_licence"]}})
            if status in ("under_assessment", "approved", "settled"):
                tl.append({"at": self.iso(intimated + timedelta(days=1)), "actor": "USR-001", "actorRole": "broker",
                           "event": "assessment_started", "label": "Assessment started", "meta": {}})
            if status in ("approved", "settled"):
                tl.append({"at": self.iso(intimated + timedelta(days=4)), "actor": "USR-001", "actorRole": "broker",
                           "event": "claim_approved", "label": f"Settlement approved — {inr(net)}", "meta": {"stage": 8}})
            if status == "settled":
                tl.append({"at": self.iso(intimated + timedelta(days=9)), "actor": None, "actorRole": "system",
                           "event": "claim_settled", "label": f"{inr(net)} paid to insured", "meta": {}})
            claim = {
                "id": cid, "policyId": pol["id"], "customerId": pol["customerId"], "organisationId": "ORG-SAVANNA",
                "intimatedBy": "USR-001", "intimatedAt": self.iso(intimated),
                "incidentDate": self.d(self.ago(days)), "incidentTime": f"{self.rng.randint(7, 20):02d}:{self.rng.choice(['05', '20', '40', '55'])}",
                "incidentLocation": loc, "description": desc, "estimatedLoss": est, "claimType": ctype, "status": status,
                "documentIds": doc_ids, "requiredDocuments": req,
                "policyValidation": {"policyActive": True, "incidentInPeriod": True, "coverIncludesClaimType": True,
                                     "excessApplicable": excess},
                "assessment": ({"assessorName": "Deshmukh Surveyors & Loss Assessors", "assessedAmount": assessed,
                                "notes": "Repair costs verified against two garage quotations."} if assessed else None),
                "settlement": ({**engine, "assessedAmount": assessed, "excess": excess, "salvage": salvage, "netPayable": net,
                                "approvedBy": "USR-003", "approvedAt": self.iso(intimated + timedelta(days=4)),
                                "paymentId": None,
                                "paidAt": self.iso(intimated + timedelta(days=9)) if status == "settled" else None,
                                "paymentRef": f"EFT-APA-{self.rng.randint(100000, 999999)}" if status == "settled" else None}
                               if assessed else None),
                "duplicateFlag": False, "fraudReferral": False,
                "sla": {"startedAt": self.iso(intimated), "targetHours": self.cfg["sla"]["claimAssessmentHours"],
                        "breached": False},
                "timeline": tl, "seeded": True, "createdAt": self.iso(intimated), "updatedAt": tl[-1]["at"],
            }
            self.c["claims"].append(claim)

    def make_tickets(self, issued: list[tuple[Rec, Rec, Rec]]) -> None:
        pols = [p for _, p, _ in issued]
        specs = [
            ("query", "Debit note shows wrong period", "The debit note for this policy shows the period starting a day early.",
             "policy", pols[1]["id"], "open", "underwriting", 30, True),   # breached
            ("correction", "Correct engine number on certificate", "Customer reports a transposed digit in the engine number.",
             "policy", pols[4]["id"], "in_progress", "underwriting", 6, False),
            ("document_request", "Duplicate motor certificate", "Customer lost the original certificate; please reissue.",
             "policy", pols[0]["id"], "awaiting_requester", "operations", 20, False),
            ("technical", "Bulk upload timed out", "A 9-file upload from the mailbox timed out at 80%.",
             None, None, "resolved", "it_support", 50, False),
            ("complaint", "Delay on claim assessment", "Customer unhappy with the time taken to appoint an assessor.",
             "claim", None, "closed", "claims", 160, False),
            ("query", "Commission statement for October", "Please share the October commission statement.",
             None, None, "open", "finance", 3, False),
        ]
        for cat, subject, desc, rtype, rid, status, team, hours_ago, breached in specs:
            created = self.ago(hours=hours_ago)
            if rtype == "claim":
                rid = self.c["claims"][1]["id"]
            tid = self.ref("ticket")
            replies = []
            if status != "open":
                replies.append({"at": self.iso(created + timedelta(hours=2)), "byUserId": None, "body":
                                "Thanks — we're looking into this and will update you shortly.", "internal": False})
            self.c["tickets"].append({
                "id": tid, "raisedBy": "USR-001", "organisationId": "ORG-SAVANNA", "category": cat,
                "subject": subject, "description": desc, "relatedType": rtype, "relatedId": rid,
                "attachmentDocumentIds": [], "status": status, "assignedTeam": team,
                "slaHours": self.cfg["sla"]["serviceRequestHours"], "slaBreached": breached, "replies": replies,
                "resolutionNote": "Resolved." if status in ("resolved", "closed") else None,
                "satisfaction": 4 if status == "closed" else None,
                "createdAt": self.iso(created), "updatedAt": self.iso(created + timedelta(hours=2)),
                "closedAt": self.iso(created + timedelta(hours=40)) if status == "closed" else None, "seeded": True,
            })

    def make_messages_and_notifications(self, issued: list[tuple[Rec, Rec, Rec]]) -> None:
        cases = {c["id"]: c for c in self.c["cases"]}
        # Ameya's issued case: a short, friendly thread.
        ameya_case, ameya_pol, ameya_dn = next(t for t in issued if t[0]["customerId"] == "CUS-1001")
        created = datetime.fromisoformat(ameya_case["createdAt"].replace("Z", "+00:00"))
        thread = [
            (created + timedelta(hours=1), "USR-001", "broker", "USR-002",
             "Hi Ameya, thanks for your application for KDA 771P. I'm reviewing your documents now."),
            (created + timedelta(hours=3), "USR-002", "customer", "USR-001",
             "Great, thank you. Is the tracker certificate needed as well?"),
            (created + timedelta(hours=3, minutes=20), "USR-001", "broker", "USR-002",
             "Not required, but it gets you the lower theft excess. I've noted the Cartrack device from your proposal."),
        ]
        for at, frm, role, to, body in thread:
            self.c["messages"].append({"id": self.uid("MSG"), "threadType": "case", "threadId": ameya_case["id"],
                                       "fromUserId": frm, "fromRole": role, "toUserId": to, "body": body,
                                       "attachmentDocumentIds": [], "requestType": None, "requestedItems": [],
                                       "resolved": True, "sentAt": self.iso(at), "readAt": self.iso(at + timedelta(minutes=5)),
                                       "seeded": True})
        # Ameya's notifications
        issued_at = datetime.fromisoformat(ameya_pol["issuedAt"].replace("Z", "+00:00"))
        paid_at = datetime.fromisoformat(ameya_dn["customerLeg"]["paidAt"].replace("Z", "+00:00"))
        self.notify(created, "USR-002", "case", "info", "Application received",
                    f"Savanna Brokers has your application {ameya_case['id']} for KDA 771P.",
                    f"/customer/applications/{ameya_case['id']}", "View application", "case", ameya_case["id"], True,
                    ("in_app", "email"))
        self.notify(issued_at, "USR-002", "policy", "success", "Your policy documents are ready",
                    f"Policy {ameya_pol['id']} for KDA 771P has been issued.",
                    "/customer/policies", "View policy", "policy", ameya_pol["id"], True, ("in_app", "email", "sms"))
        self.notify(paid_at, "USR-002", "payment", "success", "Payment received",
                    f"ACMA Insurance received {inr(ameya_dn['grossAmount'])}. Your cover for KDA 771P is active.",
                    "/customer/payments", "View receipt", "payment", ameya_dn["customerLeg"]["paymentId"], True, ("in_app", "sms"))
        renew = next(p for p in self.c["policies"] if (p.get("vehicle") or {}).get("registrationNo") == "KCU 305T")
        self.notify(self.ago(hours=20), "USR-002", "policy", "warning", "Renewal coming up",
                    f"Your cover for KCU 305T ends on {date.fromisoformat(renew['periodTo']):%d %b %Y}. Renew in a couple of taps.",
                    "/customer/policies", "Renew now", "policy", renew["id"], False, ("in_app", "email"))

        # Broker notifications
        for c in cases.values():
            if c["status"] == "submitted_to_broker":
                at = datetime.fromisoformat(c["createdAt"].replace("Z", "+00:00"))
                self.notify(at, "USR-001", "case", "info", "New submission",
                            f"{c['id']} · {_CUST_NAMES[c['customerId']]} · {c['vehicle']['registrationNo']}",
                            f"/broker/submissions/{c['id']}", "Open case", "case", c["id"], False)
            if c["status"] == "proposal_review":
                at = datetime.fromisoformat(c["updatedAt"].replace("Z", "+00:00"))
                self.notify(at, "USR-001", "case", "info", "Proposal ready to submit",
                            f"{c['id']} · {_CUST_NAMES[c['customerId']]} · {c['vehicle']['registrationNo']}",
                            f"/broker/submissions/{c['id']}", "Review proposal", "case", c["id"], False)
            if c["status"] == "underwriting_pool":
                self.notify(self.ago(hours=1), "USR-003", "case", "info", "New submission from Savanna Brokers",
                            f"{c['id']} · {c['vehicle']['registrationNo']} is ready for underwriting.",
                            f"/underwriter/cases/{c['id']}", "Open case", "case", c["id"], False)
            if c.get("sla") and c["sla"].get("breached"):
                self.notify(self.ago(minutes=20), "USR-003", "system", "danger", "Underwriting SLA breached",
                            f"{c['id']} has been in the pool for over 4 hours.",
                            f"/underwriter/cases/{c['id']}", "Open workbench", "case", c["id"], False)
        for dn in self.c["debit_notes"]:
            if dn["customerLeg"]["status"] == "paid":
                at = datetime.fromisoformat(dn["customerLeg"]["paidAt"].replace("Z", "+00:00"))
                self.notify(at, "USR-001", "payment", "success", "Premium received",
                            f"{inr(dn['grossAmount'])} received by APA against {dn['id']}.",
                            "/broker/payments?tab=settle", "Settle with APA", "debit_note", dn["id"], True)
        for cl in self.c["claims"]:
            if cl["status"] == "awaiting_documents":
                cust_name = _CUST_NAMES[cl["customerId"]]
                self.notify(datetime.fromisoformat(cl["intimatedAt"].replace("Z", "+00:00")), "USR-001", "claim", "info",
                            "New claim", f"{cl['id']} · {cust_name} · {cl['claimType'].replace('_', ' ')}",
                            f"/broker/claims/{cl['id']}", "Open claim", "claim", cl["id"], False)
                self.c["messages"].append({
                    "id": self.uid("MSG"), "threadType": "claim", "threadId": cl["id"], "fromUserId": "USR-001",
                    "fromRole": "broker", "toUserId": None,
                    "body": "Please upload a clear copy of the driver's licence so we can proceed with the assessment.",
                    "attachmentDocumentIds": [], "requestType": "document_request", "requestedItems": ["driving_licence"],
                    "resolved": False, "sentAt": cl["timeline"][-1]["at"], "readAt": None, "seeded": True})
        breached = next(t for t in self.c["tickets"] if t["slaBreached"])
        self.notify(self.ago(hours=6), "USR-001", "system", "danger", "Service request SLA breached",
                    f"{breached['id']} · {breached['subject']}", f"/broker/service-requests/{breached['id']}",
                    "Open request", "ticket", breached["id"], False)

        # A document request on one of the awaiting-quote cases, to show the thread pattern.
        aq = next(c for c in cases.values() if c["status"] == "awaiting_customer_quote")
        self.c["messages"].append({
            "id": self.uid("MSG"), "threadType": "case", "threadId": aq["id"], "fromUserId": "USR-001",
            "fromRole": "broker", "toUserId": None,
            "body": "APA has accepted your risk and issued the final quote: two options. Standard is what you asked for; Plus adds excess protector and PVT.",
            "attachmentDocumentIds": [], "requestType": None, "requestedItems": [], "resolved": True,
            "sentAt": aq["timeline"][-1]["at"], "readAt": None, "seeded": True})

    def make_workflow_runs(self) -> None:
        recent = sorted(self.c["cases"], key=lambda c: c["updatedAt"], reverse=True)[:8]
        names = [("WF-02", "Document intelligence", ["VERTEX_AI", "DMS"]),
                 ("WF-03", "Completeness & validation", ["APAG_CORE"]),
                 ("WF-05", "Policy issuance", ["VERTEX_AI", "DMS", "DMVIC"]),
                 ("WF-08", "Payment & reconciliation", ["PAYMENT_GATEWAY", "APAG_CORE"])]
        for i, c in enumerate(recent):
            wf, name, systems = names[i % len(names)]
            at = datetime.fromisoformat(c["updatedAt"].replace("Z", "+00:00")) - timedelta(minutes=5)
            dur = self.rng.randint(3800, 14000)
            self.c["workflow_runs"].append({
                "id": self.ref("workflowRun"), "workflowId": wf, "workflowName": name,
                "correlationId": self.uid("c")[2:6] + "-" + self.uid("c")[2:6] + "-" + self.uid("c")[2:6],
                "idempotencyKey": f"{c['id']}:{wf}:1", "entityType": "case", "entityId": c["id"],
                "triggeredBy": "USR-001", "status": "completed", "startedAt": self.iso(at),
                "finishedAt": self.iso(at + timedelta(milliseconds=dur)), "durationMs": dur,
                "steps": [], "systemsTouched": systems,
                "logs": [{"at": self.iso(at), "level": "info", "message": "Seeded historical run (no step detail)"}],
                "result": {}, "error": None, "retryCount": 0, "seeded": True,
            })

    # ---- write -----------------------------------------------------------
    def write(self) -> dict[str, int]:
        counters = dict(INITIAL_COUNTERS)
        # Never let a live reference collide with a seeded one.
        for k, v in self.seq.items():
            counters[k] = max(counters[k], v)
        for name, rows in self.c.items():
            _write_json(self.dir / f"{name}.json", rows)
        _write_json(self.dir / "counters.json", counters)
        _write_json(self.dir / "config.json", self.cfg)
        return {k: len(v) for k, v in self.c.items()}


def debit_note_status(dn: Rec, now: datetime) -> str:
    c_paid = dn["customerLeg"]["status"] == "paid"
    b_paid = (dn.get("brokerPayout") or {}).get("status") == "paid"
    today = now.date().isoformat()
    if c_paid and b_paid:
        return "settled"
    if not c_paid and today > dn["dueDate"]:
        return "overdue"
    return "part_settled" if c_paid else "outstanding"


def _write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def build_seed(data_dir: Path) -> dict[str, int]:
    """Wipe and rebuild every seeded collection and file under `data_dir`.

    `rules.json` is restored byte-for-byte from the pristine copy shipped in
    `app/store/seed_assets/` — it is never regenerated. `_vertex_models.json` (a
    diagnostic) is left alone.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("uploads", "generated", "_raw"):
        shutil.rmtree(data_dir / sub, ignore_errors=True)
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    for stray in data_dir.glob("*.json.tmp"):
        stray.unlink(missing_ok=True)
    shutil.copyfile(SEED_ASSETS / "rules.json", data_dir / "rules.json")
    s = _Seeder(data_dir)
    s.build()
    return s.write()


def needs_seed(data_dir: Path) -> bool:
    return not (data_dir / "users.json").exists()

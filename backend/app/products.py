"""The insurance products the portal sells (Motor, Life) and what each one needs.

One registry, so that the screens, the checklist, the classifier and the extractor all agree on
what a product is. Adding a product means adding an entry here, its checklist in
`store/default_config.py`, its document categories and field map in `ai/field_sets.py`, and its
prompts in `ai/prompts/`.

`subject` is the thing being insured: a vehicle for Motor, a life (the proposer) for Life.
"""

from __future__ import annotations
from app.money import inr

from typing import Any

Rec = dict[str, Any]

MOTOR = "MOTOR_PRIVATE"
LIFE = "LIFE"
DEFAULT_PRODUCT = MOTOR

PRODUCTS: dict[str, Rec] = {
    MOTOR: {
        "id": MOTOR, "label": "Motor", "icon": "car", "subject": "vehicle", "code": "MP",
        "tagline": "Two wheelers, cars and commercial vehicles: comprehensive, third party fire & theft, or third party only",
        "subjectNoun": "vehicle",
    },
    LIFE: {
        "id": LIFE, "label": "Life", "icon": "heart", "subject": "life", "code": "LF",
        "tagline": "Term, whole life, endowment and education plans",
        "subjectNoun": "life assured",
    },
}

# The classes of vehicle the Motor product insures. `permit` is the extra document that class must produce; `factor` is the
# rating factor the rule book gives it (MP-CLASS-01, copied here only as the fallback for a rule book that lacks it).
VEHICLE_TYPES: list[Rec] = [
    {"id": "two_wheeler", "label": "Two wheeler", "blurb": "Motorcycle, scooter or boda boda", "icon": "bike", "factor": 0.55, "permit": False},
    {"id": "three_wheeler", "label": "Three wheeler", "blurb": "Tuk-tuk and similar", "icon": "bike", "factor": 0.8, "permit": False},
    {"id": "four_wheeler", "label": "Four wheeler (private)", "blurb": "Private car, SUV or pick-up for own use", "icon": "car", "factor": 1.0, "permit": False},
    {"id": "commercial", "label": "Commercial vehicle", "blurb": "Goods vehicle, lorry or truck used for business", "icon": "truck", "factor": 1.35, "permit": True},
    {"id": "psv", "label": "Passenger vehicle (PSV)", "blurb": "Matatu, bus or taxi carrying fare-paying passengers", "icon": "bus", "factor": 1.6, "permit": True},
]
VEHICLE_TYPE_IDS = [v["id"] for v in VEHICLE_TYPES]
DEFAULT_VEHICLE_TYPE = "four_wheeler"


def vehicle_type_label(vt: str | None) -> str | None:
    return next((v["label"] for v in VEHICLE_TYPES if v["id"] == vt), None)


LIFE_PLAN_LABEL = {
    "term": "Term life", "whole_life": "Whole life", "endowment": "Endowment", "education": "Education plan",
    "funeral": "Funeral cover",
}


def product_of(rec: Rec | None) -> str:
    """The product of a case or policy. Records written before products existed are Motor."""
    p = (rec or {}).get("product")
    return p if p in PRODUCTS else DEFAULT_PRODUCT


def product_label(rec: Rec | None) -> str:
    return PRODUCTS[product_of(rec)]["label"]


def subject_label(rec: Rec) -> str | None:
    """Short text for the insured subject of a case or policy: a registration number or a plan."""
    if product_of(rec) == LIFE:
        life = rec.get("life") or {}
        plan = LIFE_PLAN_LABEL.get(str(life.get("planType") or rec.get("coverType") or ""), None)
        amount = life.get("sumAssured") or rec.get("sumInsured")
        if plan and amount:
            return f"{plan} · {inr(int(amount))}"
        return plan or (f"Life cover · {inr(int(amount))}" if amount else "Life cover")
    v = rec.get("vehicle") or {}
    return v.get("registrationNo") or vehicle_type_label(v.get("vehicleType"))

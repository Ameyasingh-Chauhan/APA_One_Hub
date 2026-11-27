"""The product catalogue and the list of policies that can be renewed.

Both feed the "new submission" wizard, which asks for the type of business (Motor or Life), then
new business or renewal, then (for a renewal) which policy.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends

from app.core import ApiError, Forbidden, ok
from app.products import LIFE_PLAN_LABEL, MOTOR, PRODUCTS, VEHICLE_TYPES, product_of, subject_label
from app.services.auth_service import current_user
from app.services.scope import is_broker, is_customer
from app.store.json_store import get_store
from app.money import inr

router = APIRouter(prefix="/api", tags=["products"])
Rec = dict[str, Any]

# A policy can be renewed when it is in force or has only just lapsed; a cancelled one cannot.
RENEWABLE = {"active", "lapsed"}
RENEWAL_WINDOW_DAYS = 90


@router.get("/products")
async def products(user: Rec = Depends(current_user)) -> Rec:
    """Each product with the documents it needs, for new business and for renewal."""
    cfg = await get_store().read("config")
    out = []
    for pid, p in PRODUCTS.items():
        book = cfg["checklists"].get(pid, {})
        extra: Rec = {}
        if pid == MOTOR:
            # What each class of vehicle has to bring: the conditional "operating permit" is required for a commercial or
            # passenger vehicle and only listed as optional-by-condition for the others.
            extra["vehicleTypes"] = [{k: v for k, v in vt.items() if k != "factor"} | {
                "documents": [{"key": d["key"], "label": d["label"], "required": _needed(d, vt["id"])}
                              for d in book.get("new_business", []) if _shown(d, vt["id"])]} for vt in VEHICLE_TYPES]
        else:
            extra["plans"] = [{"id": k, "label": v} for k, v in LIFE_PLAN_LABEL.items()]
        out.append({**p, **extra, "documents": {
            biz: [{"key": d["key"], "label": d["label"], "required": bool(d["required"]), "when": _when(d)}
                  for d in book.get(biz, [])]
            for biz in ("new_business", "renewal")}})
    return ok(out)


def _needed(d: Rec, vehicle_type: str) -> bool:
    cond = d.get("requiredWhen")
    if cond and cond.get("op") == "in":
        return vehicle_type in cond["value"]
    return bool(d["required"])


def _shown(d: Rec, vehicle_type: str) -> bool:
    cond = d.get("requiredWhen")
    return not (cond and cond.get("op") == "in") or vehicle_type in cond["value"]


def _when(d: Rec) -> str | None:
    cond = d.get("requiredWhen")
    if not cond:
        return None
    if cond.get("op") == "in":
        return f"if the {cond.get('what', 'vehicle type')}"
    return f"if the {cond.get('what', 'sum insured')} is over {inr(int(cond['value']))}"


def _renewal_row(pol: Rec, cust: Rec, today: date) -> Rec:
    ends = date.fromisoformat(pol["periodTo"])
    days = (ends - today).days
    return {
        "policyId": pol["id"], "product": product_of(pol), "customerId": pol["customerId"],
        "customerName": cust.get("fullName"), "kraPin": cust.get("kraPin"), "phone": cust.get("phone"),
        "subject": subject_label(pol), "coverType": pol.get("coverType"),
        "planLabel": LIFE_PLAN_LABEL.get(str(pol.get("coverType"))) if product_of(pol) == "LIFE" else None,
        "vehicle": (" ".join(filter(None, [(pol.get("vehicle") or {}).get("make"), (pol.get("vehicle") or {}).get("model")])) or None),
        "sumInsured": pol.get("sumInsured"), "grossPremium": pol.get("grossPremium"), "periodTo": pol["periodTo"],
        "daysToExpiry": days, "status": pol["status"],
        "dueSoon": 0 <= days <= RENEWAL_WINDOW_DAYS, "expired": days < 0,
    }


@router.get("/renewals")
async def renewals(product: str, q: str = "", user: Rec = Depends(current_user)) -> Rec:
    """Policies of `product` that can be renewed, with the customer who holds each. A broker sees their own
    book; a customer sees only their own policies."""
    if product not in PRODUCTS:
        raise ApiError("BAD_PRODUCT", "Choose Motor or Life insurance.", 422)
    if not (is_customer(user) or is_broker(user)):
        raise Forbidden("Only a broker or a customer can start a renewal.")
    store = get_store()
    customers = {c["id"]: c for c in await store.read("customers")}
    nq = re.sub(r"[\s\-/]", "", q).casefold()
    today = date.today()
    # Policies already being renewed (an open case points at them) are flagged, not hidden.
    open_renewals = {c.get("renewalOfPolicyId"): c["id"] for c in await store.read("cases")
                     if c.get("renewalOfPolicyId") and c["status"] not in ("withdrawn", "uw_rejected", "expired", "policy_active")}
    rows = []
    for pol in await store.read("policies"):
        if product_of(pol) != product or pol["status"] not in RENEWABLE:
            continue
        if is_customer(user) and pol["customerId"] != user.get("customerId"):
            continue
        if is_broker(user) and pol.get("organisationId") != user.get("organisationId"):
            continue
        cust = customers.get(pol["customerId"], {})
        row = _renewal_row(pol, cust, today)
        hay = re.sub(r"[\s\-/]", "", f"{pol['id']} {row['customerName']} {row['subject']} {row['kraPin']}").casefold()
        if nq and nq not in hay:
            continue
        row["openCaseId"] = open_renewals.get(pol["id"])
        rows.append(row)
    rows.sort(key=lambda r: (r["daysToExpiry"], r["customerName"] or ""))
    return ok(rows)

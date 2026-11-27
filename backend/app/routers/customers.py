from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import ApiError, Forbidden, ok
from app.services.auth_service import current_user, require_role
from app.services.case_service import KRA_PIN_RE
from app.services.scope import is_customer
from app.store.json_store import get_store

router = APIRouter(prefix="/api", tags=["customers"])
broker_only = require_role("broker_admin")
Rec = dict[str, Any]


class CustomerCreate(BaseModel):
    fullName: str
    type: str = "individual"
    kraPin: str | None = None
    nationalId: str | None = None
    phone: str | None = None
    email: str | None = None
    town: str | None = None
    physicalAddress: str | None = None
    postalAddress: str | None = None


def _summary(c: Rec) -> Rec:
    return {k: c.get(k) for k in ("id", "fullName", "type", "kraPin", "nationalId", "phone", "email", "town")}


@router.get("/customers")
async def search(q: str = "", limit: int = 20, user: Rec = Depends(broker_only)) -> Rec:
    nq = re.sub(r"[\s\-]", "", q).casefold()
    def haystack(c: Rec) -> str:
        text = " ".join(str(c.get(k) or "") for k in ("fullName", "kraPin", "nationalId", "phone", "email"))
        return re.sub(r"[\s\-]", "", text).casefold()

    rows = [c for c in await get_store().read("customers")
            if c["brokerOrganisationId"] == user["organisationId"] and (not nq or nq in haystack(c))]
    rows.sort(key=lambda c: c["fullName"])
    return ok([_summary(c) for c in rows[: max(1, min(50, limit))]])


@router.get("/customers/{customer_id}")
async def get_customer(customer_id: str, user: Rec = Depends(current_user)) -> Rec:
    c = await get_store().get("customers", customer_id)
    if is_customer(user):
        if c["id"] != user.get("customerId"):
            raise Forbidden()
    elif c["brokerOrganisationId"] != user.get("organisationId"):
        raise Forbidden("That customer belongs to another broker.")
    return ok(c)


@router.post("/customers")
async def create(body: CustomerCreate, user: Rec = Depends(broker_only)) -> Rec:
    name = body.fullName.strip()
    if len(name) < 3:
        raise ApiError("NAME_REQUIRED", "Enter the customer's full name.", 422)
    if body.type not in ("individual", "company"):
        raise ApiError("BAD_TYPE", "Customer type must be individual or company.", 422)
    pin = (body.kraPin or "").strip().upper() or None
    if pin and not KRA_PIN_RE.match(pin):
        raise ApiError("BAD_KRA_PIN", "A KRA PIN is one letter, nine digits and one letter, like A003491291Z.", 422)
    nid = re.sub(r"\D", "", body.nationalId or "") or None
    if nid and not 7 <= len(nid) <= 8:
        raise ApiError("BAD_NATIONAL_ID", "A national ID has seven or eight digits.", 422)
    store = get_store()
    async with store.transaction(["customers"]) as tx:
        existing = next((c for c in tx.read("customers") if pin and c.get("kraPin") == pin), None)
        if existing:
            raise ApiError("CUSTOMER_EXISTS", f"{existing['fullName']} is already on file with that KRA PIN.", 409)
        n = max((int(c["id"].split("-")[1]) for c in tx.read("customers")), default=1000) + 1
        rec = {"id": f"CUS-{n}", "userId": None, "type": body.type, "fullName": name, "kraPin": pin, "nationalId": nid,
               "companyRegNo": None, "dateOfBirth": None, "email": (body.email or "").strip() or None,
               "phone": (body.phone or "").strip() or None, "postalAddress": body.postalAddress, "postalCode": None,
               "town": body.town, "physicalAddress": body.physicalAddress, "occupation": None,
               "brokerOrganisationId": user["organisationId"]}
        tx.insert("customers", rec, action="customer.create", summary=f"Customer {name} created")
    return ok(_summary(await store.get("customers", rec["id"])))

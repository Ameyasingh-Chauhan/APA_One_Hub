"""Quotes under flow B (docs/07): the underwriter prices the risk, the broker sends the insurer's quote, the customer
accepts it.

Nothing here talks to a model. The premium is computed by the deterministic engines (`rating_service` for Motor,
`rating_rules.rate_life` for Life) from the rates in the rule book; the AI only explains and double-checks (`ai/pricing_ai`).
"""

from __future__ import annotations

import copy
import re
from datetime import date, datetime, timedelta
from typing import Any

from app.core import ApiError, iso_now
from app.money import inr
from app.products import LIFE, product_of
from app.services import rating_rules as rr
from app.services import rating_service as rs
from app.store.counters import next_ref
from app.store.json_store import Tx, get_store

Rec = dict[str, Any]

ACTIVE_QUOTE = {"pending_checker", "issued", "sent_to_customer"}
NONE_LIKE = {"", "none", "nil", "no", "n/a", "na", "not applicable", "null"}
DEFAULT_SUM_ASSURED_CHECKER = 10_000_000


def none_like(v: Any) -> bool:
    return v is None or (isinstance(v, bool) and not v) or str(v).strip().lower() in NONE_LIKE


def vals_of(extraction: Rec | None) -> dict[str, Any]:
    return {f["path"]: f["value"] for f in (extraction or {}).get("fields", []) if f.get("value") is not None}


async def rated_config() -> Rec:
    store = get_store()
    return rr.rating_config(await store.read("rules"), await store.read("config"))


def _cover_key(raw: Any) -> str | None:
    t = re.sub(r"[^a-z]", "", str(raw or "").lower())
    if not t:
        return None
    if "owndamage" in t or t in ("od", "saod", "standaloneod"):
        return "own_damage"
    if "thirdparty" in t or t in ("tpo", "tp", "liabilityonly", "actonly"):
        return "third_party"
    if "comprehensive" in t or "package" in t or t == "comp":
        return "comprehensive"
    return None


def _int(v: Any) -> int | None:
    try:
        return int(float(str(v).replace(",", "")))
    except (TypeError, ValueError):
        return None


def _date(v: Any) -> date | None:
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


async def claim_free_years(case: Rec) -> int:
    """Renewals: years without a claim on the policy being renewed (capped at the highest NCD band). Unknown is 0."""
    pid = case.get("renewalOfPolicyId")
    if case.get("businessType") != "renewal" or not pid:
        return 0
    store = get_store()
    if any(c.get("policyId") == pid for c in await store.read("claims")):
        return 0
    try:
        pol = await store.get("policies", pid)
        years = max(0, date.today().year - int(str(pol["periodFrom"])[:4]))
    except Exception:  # noqa: BLE001 — an unreadable history is "unknown", never a guess in the customer's favour
        return 0
    return min(4, years)


def amendments_of(case: Rec) -> Rec:
    """The underwriter's amendments so far, always in full shape (a case never amended has empty lists, not missing keys)."""
    return {"loadingPct": None, "loadingReason": None, "excess": [], "limits": [], "clauses": [], **copy.deepcopy(case.get("uwAmendments") or {})}


def amendments_from_mods(mods: list[Rec]) -> Rec:
    """The underwriter's cumulative amendments from the gate's recorded changes (the latest change per item wins).

    Paths: `loading` (a percentage of the basic premium), `excess:<key>`, `limit:<key>`, `clause:<n>` (free text).
    Every change carries a reason; an empty `after` removes the amendment."""
    latest: dict[str, Rec] = {}
    for m in mods:
        p = m.get("path") or ""
        if p == "loading" or p.startswith(("excess:", "limit:", "clause:")):
            latest[p] = m
    out: Rec = {"loadingPct": None, "loadingReason": None, "excess": [], "limits": [], "clauses": []}
    for p, m in latest.items():
        after = m.get("after")
        if after in (None, ""):
            continue
        if p == "loading":
            pct = float(after)
            if not 0 < pct <= 100:
                raise ApiError("BAD_LOADING", "An underwriter loading is between 0 and 100% of the basic premium.", 422)
            out["loadingPct"], out["loadingReason"] = pct, m.get("reason")
        elif p.startswith("excess:"):
            out["excess"].append({"key": p.split(":", 1)[1], "value": after, "reason": m.get("reason")})
        elif p.startswith("limit:"):
            out["limits"].append({"key": p.split(":", 1)[1], "value": after, "reason": m.get("reason")})
        else:
            out["clauses"].append({"text": str(after), "reason": m.get("reason")})
    return out


def is_amended(a: Rec) -> bool:
    return bool(a.get("loadingPct") or a.get("excess") or a.get("limits") or a.get("clauses"))


def _requested(case: Rec, *paths: str) -> Any:
    """The broker's latest requested change (a re-quote request) to one of `paths`; it outranks the extracted figure."""
    hit = None
    for c in (case.get("requoteRequest") or {}).get("changes", []):
        if c.get("path") in paths and c.get("after") not in (None, ""):
            hit = c["after"]
    return hit


def pricing_input(case: Rec, vals: dict[str, Any], amendments: Rec | None = None) -> Any:
    """The rating input for this case, from the verified extracted data (falling back to the case record). A change the broker
    asked for at the quote gate (a re-quote) overrides the extracted figure it replaces."""
    a = amendments or {}
    uw_rate = float(a.get("loadingPct") or 0) / 100.0
    uw_reason = a.get("loadingReason")
    cover = case.get("requestedCover") or {}
    if product_of(case) == LIFE:
        life = case.get("life") or {}
        plan = str(vals.get("life.planType") or life.get("planType") or "").lower().replace(" ", "_")
        sa = _int(_requested(case, "life.sumAssured", "cover.sumInsured") or vals.get("life.sumAssured") or life.get("sumAssured") or cover.get("sumInsured"))
        dob = _date(vals.get("insured.dateOfBirth"))
        start = _date(vals.get("life.commencementDate") or life.get("commencementDate") or cover.get("periodFrom")) or date.today()
        if not plan:
            raise rr.RatingError("The plan type has not been confirmed yet.")
        if not sa:
            raise rr.RatingError("The sum assured has not been confirmed yet.")
        if dob is None:
            raise rr.RatingError("The date of birth has not been confirmed yet.", "LF-UW-02")
        measured = rr.bmi_of(_int(vals.get("medical.heightCm")), _int(vals.get("medical.weightKg")))
        declared = rr.bmi_of(_int(vals.get("life.heightCm") or life.get("heightCm")), _int(vals.get("life.weightKg") or life.get("weightKg")))
        smoker = vals.get("life.smoker", life.get("smoker"))
        return rr.LifeRatingInput(
            plan=plan, sum_assured=sa, age=rr.age_on(dob, start), term_years=_int(vals.get("life.termYears") or life.get("termYears")),
            frequency=str(vals.get("life.premiumFrequency") or life.get("premiumFrequency") or "annual").lower().replace("-", "_"),
            smoker=smoker is True or str(smoker).lower() == "true", bmi=measured if measured is not None else declared,
            conditions=not none_like(vals.get("life.existingConditions")) or not none_like(vals.get("life.currentMedication")),
            hazardous=not none_like(vals.get("life.hazardousPursuits")), riders=list(cover.get("extras") or life.get("riders") or []),
            uw_loading_rate=uw_rate, uw_loading_reason=uw_reason, business_type=case.get("businessType", "new_business"))
    cover_type = _cover_key(vals.get("cover.type") or cover.get("type"))
    sum_insured = _int(_requested(case, "cover.sumInsured") or vals.get("cover.sumInsured") or cover.get("sumInsured")
                       or (case.get("vehicle") or {}).get("estimatedValue"))
    if not cover_type:
        raise rr.RatingError("The cover type has not been confirmed yet.")
    if not sum_insured and cover_type != "third_party":
        raise rr.RatingError("The ex-showroom value (for the IDV) has not been confirmed yet.")
    drivers = case.get("drivers") or []
    ages = [a_ for a_ in (_int(d.get("age")) for d in drivers) if a_]
    if not ages and _int(vals.get("insured.age")):
        ages = [int(vals["insured.age"])]
    start = _date(vals.get("cover.periodFrom") or cover.get("periodFrom"))
    anti = vals.get("vehicle.antiTheftDevice", (case.get("vehicle") or {}).get("antiTheftDevice"))
    veh = case.get("vehicle") or {}
    owner_type = str(vals.get("insured.type") or "").lower()
    return rs.RatingInput(
        cover_type=cover_type, sum_insured=sum_insured or 0, extras=list(cover.get("extras") or []), driver_ages=ages,
        any_convictions=any(bool(d.get("convictionsLast5Years")) for d in drivers),
        year_of_manufacture=_int(vals.get("vehicle.yearOfManufacture") or (case.get("vehicle") or {}).get("yearOfManufacture")),
        inception_year=(start or date.today()).year, anti_theft_device=not none_like(anti), business_type=case.get("businessType", "new_business"),
        claim_free_years=0, uw_loading_rate=uw_rate, uw_loading_reason=uw_reason,
        vehicle_type=str(vals.get("vehicle.vehicleType") or veh.get("vehicleType") or "four_wheeler"),
        cubic_capacity=_int(vals.get("vehicle.cubicCapacity") or veh.get("cubicCapacity")),
        gross_weight=_int(vals.get("vehicle.grossWeight") or veh.get("grossWeight")),
        individual_owner=not any(w in owner_type for w in ("company", "corporate", "organisation", "business")))


def options_for(case: Rec, rcfg: Rec, inp: Any) -> list[Rec]:
    return rr.build_life_options(rcfg, inp) if product_of(case) == LIFE else rs.build_options(rcfg, inp)


def apply_amendments(options: list[Rec], a: Rec) -> list[Rec]:
    """Excess and limit overrides and added clauses go onto every option, each recorded with its reason."""
    if not (a.get("excess") or a.get("limits") or a.get("clauses")):
        return options
    for o in options:
        notes = []
        for kind, items, target in (("excess", a.get("excess", []), "excesses"), ("limit", a.get("limits", []), "limits")):
            for it in items:
                before = o[target].get(it["key"])
                o[target][it["key"]] = it["value"]
                notes.append({"kind": kind, "key": it["key"], "before": before, "after": it["value"], "reason": it.get("reason")})
        if a.get("clauses"):
            o["clauses"] = [c["text"] for c in a["clauses"]]
            notes += [{"kind": "clause", "key": None, "before": None, "after": c["text"], "reason": c.get("reason")} for c in a["clauses"]]
        o["amendedTerms"] = notes
    return options


def maker_checker(case: Rec, options: list[Rec], validation: Rec | None, extraction: Rec | None, cfg: Rec, amended: bool) -> Rec:
    """Is the second pair of eyes required? (MP-UW-02 for Motor, LF-UW-05 for Life.) Returns the reasons that fire."""
    th = cfg["thresholds"]
    life = product_of(case) == LIFE
    rec = next((o for o in options if o.get("recommended")), options[0] if options else None)
    reasons: list[str] = []
    si = rec["sumInsured"] if rec else 0
    limit = th.get("makerCheckerSumAssuredAbove", DEFAULT_SUM_ASSURED_CHECKER) if life else th["makerCheckerSumInsuredAbove"]
    if si > limit:
        reasons.append(f"{'Sum assured' if life else 'IDV'} above {inr(limit)} ({'LF-UW-05' if life else 'MP-UW-02'})")
    if not life and rec and rec["breakdown"]["totalPayable"] > th["makerCheckerPremiumAbove"]:
        reasons.append(f"Premium above {inr(th['makerCheckerPremiumAbove'])} (MP-UW-02)")
    if amended:
        reasons.append(f"Terms amended by the underwriter ({'LF-UW-05' if life else 'MP-UW-02'})")
    if ((validation or {}).get("duplicateCheck") or {}).get("duplicateFound"):
        reasons.append("A duplicate policy was found (MP-UW-02)")
    conf = (extraction or {}).get("overallConfidence")
    if isinstance(conf, (int, float)) and conf < th["makerCheckerConfidenceBelow"] and (extraction or {}).get("source") != "seeded":
        reasons.append(f"Extraction confidence {conf:.0%} is below {th['makerCheckerConfidenceBelow']:.0%} (MP-UW-02)")
    return {"required": bool(reasons), "reasons": reasons}


def latest_quote(quotes: list[Rec], case: Rec, *, active_only: bool = False) -> Rec | None:
    mine = [q for q in quotes if q["caseId"] == case["id"] and (not active_only or q["status"] in ACTIVE_QUOTE | {"customer_approved"})]
    mine.sort(key=lambda q: q.get("generatedAt", ""))
    return mine[-1] if mine else None


async def preview(case: Rec) -> Rec:
    """The price of the risk as it stands, with whatever the underwriter has amended so far: the 'premium' on the underwriter's
    screen (it re-rates as terms are amended) and the basis for the risk briefing. A risk that cannot be rated says why."""
    store = get_store()
    rcfg = await rated_config()
    ext = next((e for e in await store.read("extractions") if e["id"] == case.get("extractionId")), None)
    amendments = amendments_of(case)
    try:
        inp = pricing_input(case, vals_of(ext), amendments)
        options = apply_amendments(options_for(case, rcfg, inp), amendments)
    except (rr.RatingError, ValueError) as e:
        return {"ok": False, "message": getattr(e, "message", str(e)), "ruleId": getattr(e, "rule_id", None), "options": []}
    return {"ok": True, "options": options, "ruleBookVersion": rcfg.get("ruleBookVersion"), "amended": is_amended(amendments),
            "makerChecker": maker_checker(case, options, case.get("validation"), ext, await store.read("config"), is_amended(amendments))}


def supersede_active(tx: Tx, case: Rec, exclude: str | None = None) -> None:
    for q in tx.read("quotes"):
        if q["caseId"] == case["id"] and q["id"] != exclude and q["status"] in ACTIVE_QUOTE:
            tx.update("quotes", q["id"], {"status": "superseded", "updatedAt": iso_now()}, action="quote.superseded",
                      summary=f"{q['id']} superseded")


def new_quote(tx: Tx, case: Rec, user: Rec, options: list[Rec], amendments: Rec, rcfg: Rec, cfg: Rec, status: str,
              mc: Rec) -> Rec:
    now = iso_now()
    supersede_active(tx, case)
    qid = next_ref(tx, "quote")
    valid_days = int(cfg["payments"]["quoteValidDays"])
    rec = {
        "id": qid, "caseId": case["id"], "product": product_of(case), "generatedAt": now, "generatedBy": user["id"],
        "validUntil": (date.today() + timedelta(days=valid_days)).isoformat(),
        "options": options, "status": status, "amendments": amendments, "amended": is_amended(amendments),
        "makerChecker": mc, "ruleBookVersion": rcfg.get("ruleBookVersion"),
        "customerDecision": {"optionId": None, "at": None, "comment": None}, "explanation": None, "rationale": {},
        "coveringNote": None, "sentAt": None, "createdAt": now, "updatedAt": now,
    }
    tx.insert("quotes", rec, action="quote.create", summary=f"Quote {qid} issued ({len(options)} options)")
    tx.update("cases", case["id"], {"quoteIds": [*case.get("quoteIds", []), qid]}, action="case.quote", summary=f"Quote {qid} attached")
    return rec


# ---------------------------------------------------------------------------
# The underwriter's "Generate quotes" (gate 4): the options are produced on request, looked at, then issued
# ---------------------------------------------------------------------------

def draft_fingerprint(case: Rec, extraction: Rec | None) -> str | None:
    """What the quotes were generated from: the rating input and the underwriter's amendments. None when it cannot be rated."""
    import dataclasses
    import hashlib
    import json

    amendments = amendments_of(case)
    try:
        inp = pricing_input(case, vals_of(extraction), amendments)
    except (rr.RatingError, ValueError):
        return None
    raw = json.dumps({"inp": dataclasses.asdict(inp), "a": amendments}, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def draft_state(case: Rec, extraction: Rec | None) -> Rec:
    """Have the quotes been generated, and are they still the quotes for the case as it stands?"""
    d = case.get("quoteDraft")
    if not d:
        return {"generated": False, "stale": False}
    return {"generated": True, "stale": d.get("fingerprint") != draft_fingerprint(case, extraction)}


async def generate_draft(case: Rec, extraction: Rec | None) -> Rec:
    """Rate the risk at the current terms: the same options the engine has always produced, held on the case until issued."""
    rcfg = await rated_config()
    amendments = amendments_of(case)
    try:
        inp = pricing_input(case, vals_of(extraction), amendments)
        options = apply_amendments(options_for(case, rcfg, inp), amendments)
    except (rr.RatingError, ValueError) as e:
        raise ApiError("CANNOT_PRICE", f"It cannot be priced: {getattr(e, 'message', str(e))}", 409) from e
    cfg = await get_store().read("config")
    return {"options": options, "ruleBookVersion": rcfg.get("ruleBookVersion"), "amended": is_amended(amendments),
            "amendments": amendments, "fingerprint": draft_fingerprint(case, extraction),
            "makerChecker": maker_checker(case, options, case.get("validation"), extraction, cfg, is_amended(amendments))}

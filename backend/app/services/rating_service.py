"""Deterministic motor rating on the India Motor Tariff structure (IRDAI). No AI anywhere near it.

    IDV          = ex-showroom value x (1 - depreciation by age)                  MP-IDV-01
    OD premium   = IDV x OD rate (class, engine cc, age band; Zone A)              MP-RATE-01, MP-CLASS-01
                   + loadings (old vehicle; an underwriter's loading), - anti-theft discount   MP-LOAD-02, ALL-UW-LOAD-01, MP-LOAD-01
                   - NCB on renewal (OD only)                                     MP-NCD-01
    add-ons      = rate x IDV, or flat                                            MP-EXT-01..05
    TP premium   = IRDAI tariff by class and cc / gross weight                    MP-RATE-03
    CPA          = compulsory PA for an individual owner-driver                   MP-CPA-01
    net premium  = OD + add-ons + TP + CPA;  GST 18% on top                        IN-GST-01
    payout       = suggested broker payout: od rate x (OD + add-ons) + tp rate x (TP + CPA); APA decides the final figure   MP-COMM-01

Every line item is rounded to the whole rupee as it is computed, and every total is the sum of the rounded lines shown above
it, so the itemised breakdown on screen always adds up exactly. The breakdown keeps its historical shape (basicPremium,
loadings, ncd, extras, subtotal, levies, totalPayable, commission, netToInsurer): the OD premium is the basic premium, the
add-ons and the liability premiums (TP, CPA) are lines in `extras` (each with a `kind`), and GST is the line in `levies`.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from app.money import inr, rupees

Rec = dict[str, Any]

# Historical name kept so existing imports keep working: rounds to the whole rupee.
kes = rupees

COVER_TYPES = ("comprehensive", "own_damage", "third_party")
_COVER_NAMES = {"comprehensive": "Comprehensive (package)", "own_damage": "Standalone own damage", "third_party": "Third-party only"}
_CODE = {"comprehensive": "COMP", "own_damage": "SAOD", "third_party": "TPO"}
_STEP_UP_EXTRAS = ["zero_dep", "engine_protect", "rsa", "consumables"]
CLASS_LABEL = {"two_wheeler": "Two wheeler", "three_wheeler": "Three wheeler", "four_wheeler": "Private car", "commercial": "Goods vehicle",
               "psv": "Taxi / passenger vehicle"}


@dataclass
class RatingInput:
    cover_type: str                      # comprehensive | own_damage | third_party
    sum_insured: int                     # the declared (ex-showroom) value; the IDV is worked out from it
    extras: list[str] = field(default_factory=list)
    driver_ages: list[int] = field(default_factory=list)
    any_convictions: bool = False
    year_of_manufacture: int | None = None
    inception_year: int | None = None
    anti_theft_device: bool = False
    business_type: str = "new_business"
    claim_free_years: int = 0
    uw_loading_rate: float = 0.0          # an underwriter's added loading (ALL-UW-LOAD-01)
    uw_loading_reason: str | None = None
    vehicle_type: str = "four_wheeler"    # the class of vehicle (MP-CLASS-01)
    cubic_capacity: int | None = None     # engine cc: selects the OD and TP band
    gross_weight: int | None = None       # kg, goods vehicles: selects the TP band
    individual_owner: bool = True         # compulsory PA is for an individual owner-driver only


def vehicle_age_years(inp: RatingInput) -> int:
    if inp.year_of_manufacture and inp.inception_year:
        return max(0, inp.inception_year - inp.year_of_manufacture)
    return 0


def idv_of(r: Rec, declared: int, age_years: int) -> tuple[int, Rec]:
    """IDV and how it was reached (MP-IDV-01). Age is counted in whole years from the year of manufacture."""
    dep = r["idvDepreciation"]
    months = age_years * 12
    rate = None
    for band in dep["bands"]:
        if months <= band["maxAgeMonths"]:
            rate = float(band["rate"])
            break
    agreed = rate is None
    if agreed:
        a = dep["agreed"]
        rate = min(float(a["maxRate"]), float(a["rate"]) + float(a["perYear"]) * max(0, age_years - 5))
    idv = rupees(declared * (1 - rate))
    return idv, {"declaredValue": declared, "ageYears": age_years, "depreciationRate": rate, "agreedValue": agreed, "ruleId": "MP-IDV-01"}


def _band(table: Rec, cc: int | None, weight: int | None) -> tuple[Rec, str, bool]:
    """The band of a class table for this vehicle, its label, and whether the lowest band was assumed (capacity unknown)."""
    by = table.get("by", "none")
    bands = table["bands"]
    value = cc if by == "cc" else weight if by == "grossWeight" else None
    unit = "cc" if by == "cc" else "kg" if by == "grossWeight" else ""
    if by == "none":
        return bands[0], "", False
    assumed = value is None
    value = value if value is not None else 0
    lower = 0
    for b in bands:
        if b["upTo"] is None or value <= b["upTo"]:
            label = f"above {lower:,} {unit}" if b["upTo"] is None else f"up to {b['upTo']:,} {unit}" if lower == 0 else f"{lower:,} to {b['upTo']:,} {unit}"
            return b, label, assumed
        lower = b["upTo"]
    return bands[-1], "", assumed


def tp_premium(r: Rec, inp: RatingInput) -> tuple[int, str, bool]:
    table = r["tpTariff"].get(inp.vehicle_type) or r["tpTariff"]["four_wheeler"]
    band, label, assumed = _band(table, inp.cubic_capacity, inp.gross_weight)
    return int(band["premium"]), label, assumed


def od_rate(r: Rec, inp: RatingInput, age_years: int) -> tuple[float, str, bool]:
    table = r["odRates"].get(inp.vehicle_type) or r["odRates"]["four_wheeler"]
    band, label, assumed = _band(table, inp.cubic_capacity, inp.gross_weight)
    cuts = r.get("ageBandsYears", [5, 10])
    idx = 0 if age_years <= cuts[0] else 1 if age_years <= cuts[1] else 2
    return float(band["rates"][idx]), label, assumed


def gst_line(cfg: Rec, subtotal: int, rate: float | None = None, label: str | None = None, rule_id: str = "IN-GST-01") -> Rec:
    g = cfg["levies"]["gst"]
    rate = float(g["rate"] if rate is None else rate)
    return {"key": "gst", "label": label or f"{g.get('label', 'GST')} ({rate * 100:g}%)", "amount": rupees(subtotal * rate), "ruleId": rule_id, "rate": rate}


def rate(cfg: Rec, inp: RatingInput) -> Rec:
    r = cfg["rating"]
    if inp.cover_type not in COVER_TYPES:
        raise ValueError(f"Unknown cover type {inp.cover_type}.")
    age = vehicle_age_years(inp)
    has_od = inp.cover_type in ("comprehensive", "own_damage")
    has_tp = inp.cover_type in ("comprehensive", "third_party")
    notes: list[str] = []

    # IDV and own damage
    idv, idv_basis = idv_of(r, int(inp.sum_insured or 0), age) if has_od else (0, None)
    od = 0
    basis: Rec = {"vehicleType": inp.vehicle_type, "classLabel": CLASS_LABEL.get(inp.vehicle_type, inp.vehicle_type), "classRuleId": "MP-CLASS-01",
                  "idv": idv, "idvBasis": idv_basis, "ageYears": age}
    if has_od:
        rate_, band_label, assumed = od_rate(r, inp, age)
        od = rupees(idv * rate_)
        basis.update(rate=rate_, odBand=band_label, ruleId="MP-RATE-01",
                     working=f"{inr(idv)} IDV × {rate_ * 100:.3f}% ({CLASS_LABEL.get(inp.vehicle_type, inp.vehicle_type)}{', ' + band_label if band_label else ''}, "
                             f"{'up to 5' if age <= 5 else '5 to 10' if age <= 10 else 'over 10'} years old)")
        if assumed:
            notes.append("Engine capacity not read yet: the lowest OD band was used.")

    # Loadings and discounts on the OD premium
    loadings: list[Rec] = []
    if has_od:
        ld = r.get("loadings", {})
        if age > 15 and ld.get("vehicleOver15Years"):
            loadings.append({"key": "vehicleOver15Years", "label": "Vehicle over 15 years old", "rate": ld["vehicleOver15Years"], "ruleId": "MP-LOAD-02"})
        if inp.uw_loading_rate > 0:
            if inp.uw_loading_rate > 1.0 + 1e-9:
                raise ValueError("An underwriter loading cannot exceed 100% of the OD premium.")
            loadings.append({"key": "uwLoading", "label": f"Underwriter loading ({inp.uw_loading_rate * 100:g}%)", "rate": inp.uw_loading_rate,
                             "reason": inp.uw_loading_reason, "ruleId": "ALL-UW-LOAD-01"})
        for item in loadings:
            item["amount"] = rupees(od * item["rate"])
        at = r.get("antiTheftDiscount") or {}
        if inp.anti_theft_device and at:
            amount = min(rupees(od * float(at["rate"])), int(at.get("max", 500)))
            loadings.append({"key": "antiTheftDiscount", "label": f"Anti-theft device discount ({float(at['rate']) * 100:g}%, at most {inr(at.get('max', 500))})",
                             "rate": -float(at["rate"]), "amount": -amount, "ruleId": "MP-LOAD-01"})
    loadings_total = sum(i["amount"] for i in loadings)

    # NCB: renewals only, on the OD premium only
    ncd_rate = 0.0
    if has_od and inp.business_type == "renewal" and inp.claim_free_years > 0:
        for band in sorted(r["ncdBands"], key=lambda b: b["claimFreeYears"]):
            if inp.claim_free_years >= band["claimFreeYears"]:
                ncd_rate = band["discount"]
    ncd = rupees((od + loadings_total) * ncd_rate)
    od_net = od + loadings_total - ncd

    # Add-ons (on the IDV) and the liability premiums
    extras: list[Rec] = []
    if has_od:
        for key in inp.extras:
            spec = r["extras"].get(key)
            if not spec:
                continue
            amount = rupees(idv * spec["rate"]) if "rate" in spec else rupees(spec.get("flat", 0))
            extras.append({"key": key, "label": spec["label"], "amount": amount, "kind": "addon",
                           "ruleId": {"zero_dep": "MP-EXT-01", "engine_protect": "MP-EXT-02", "rsa": "MP-EXT-03", "consumables": "MP-EXT-04",
                                      "return_to_invoice": "MP-EXT-05"}.get(key)})
    addons_total = sum(e["amount"] for e in extras)
    tp = 0
    cpa = 0
    if has_tp:
        tp, tp_label, assumed = tp_premium(r, inp)
        extras.append({"key": "third_party", "label": f"Third-party liability (IRDAI tariff{', ' + tp_label if tp_label else ''})", "amount": tp,
                       "kind": "liability", "ruleId": "MP-RATE-03"})
        if assumed and not notes:
            notes.append("Engine capacity not read yet: the lowest third-party band was used.")
        c = r.get("cpa") or {}
        if inp.individual_owner and c:
            cpa = int(c["premium"])
            extras.append({"key": "cpa", "label": f"{c.get('label', 'Compulsory personal accident')} ({inr(c['sumInsured'])})", "amount": cpa,
                           "kind": "liability", "ruleId": "MP-CPA-01"})

    subtotal = od_net + addons_total + tp + cpa
    levies = [gst_line(cfg, subtotal)]
    total = subtotal + sum(x["amount"] for x in levies)
    od_rate_p, tp_rate_p = float(r.get("commissionRate", 0.15)), float(r.get("tpCommissionRate", 0.025))
    commission = rupees((od_net + addons_total) * od_rate_p) + rupees((tp + cpa) * tp_rate_p)
    return {
        "basicPremium": od,
        "basicBasis": basis,
        "idv": idv,
        "odPremium": od_net,
        "tpPremium": tp,
        "cpaPremium": cpa,
        "loadings": loadings,
        "ncd": {"claimFreeYears": inp.claim_free_years, "rate": ncd_rate, "amount": ncd, "ruleId": "MP-NCD-01", "label": "No Claim Bonus"},
        "extras": extras,
        "subtotal": subtotal,
        "levies": levies,
        "totalPayable": total,
        "commission": commission,
        "commissionRate": round(commission / subtotal, 4) if subtotal else 0.0,
        "commissionBasis": {"odRate": od_rate_p, "tpRate": tp_rate_p, "ruleId": "MP-COMM-01",
                            "text": f"Suggested payout: {od_rate_p * 100:g}% of OD and add-ons, {tp_rate_p * 100:g}% of third-party and PA. APA decides the final payout."},
        "netToInsurer": total - commission,
        "notes": notes,
        "currency": "INR",
    }


def option_terms(cfg: Rec, cover_type: str, extras: list[str], sum_insured: int, anti_theft: bool,
                 vehicle_type: str = "four_wheeler", cubic_capacity: int | None = None) -> tuple[Rec, Rec]:
    """What the option pays (limits) and what is taken off a claim (deductible, depreciation)."""
    lim_cfg = cfg["limits"]
    limits: Rec = {}
    if cover_type in ("comprehensive", "own_damage"):
        limits["idv"] = sum_insured
    if cover_type in ("comprehensive", "third_party"):
        small = vehicle_type in ("two_wheeler", "three_wheeler")
        limits["thirdPartyProperty"] = lim_cfg.get("thirdPartyPropertyTwoWheeler", 100000) if small else lim_cfg.get("thirdPartyProperty", 750000)
        limits["thirdPartyInjury"] = "Unlimited"
        limits["ownerDriverPA"] = lim_cfg.get("ownerDriverPA", 1500000)
    excesses: Rec = {}
    if cover_type in ("comprehensive", "own_damage"):
        excesses["compulsoryDeductible"] = f"{inr(compulsory_deductible(cfg, vehicle_type, cubic_capacity))} per claim"
        excesses["partsDepreciation"] = "Waived (zero depreciation)" if "zero_dep" in extras else "On parts, by the IRDAI schedule (labour is not depreciated)"
    return limits, excesses


def compulsory_deductible(cfg: Rec, vehicle_type: str, cubic_capacity: int | None) -> int:
    amounts = (cfg.get("excesses") or {}).get("compulsory") or {}
    if vehicle_type == "four_wheeler" and (cubic_capacity or 0) > 1500:
        return int(amounts.get("four_wheeler_above_1500cc", 2000))
    return int(amounts.get(vehicle_type, 1000))


def build_options(cfg: Rec, inp: RatingInput) -> list[Rec]:
    """Two or three options: the cover asked for, one step up (the popular add-ons), and an alternative:
    comprehensive -> third-party only (the legal minimum); third-party only -> comprehensive. The requested option is recommended."""
    cover = inp.cover_type
    variants: list[tuple[str, str, RatingInput, bool]] = [(f"OPT-{_CODE[cover]}-A", f"{_COVER_NAMES[cover]}: Standard", inp, True)]
    if cover != "third_party":
        more = list(dict.fromkeys([*inp.extras, *_STEP_UP_EXTRAS]))
        if more != inp.extras:
            variants.append((f"OPT-{_CODE[cover]}-B", f"{_COVER_NAMES[cover]}: Plus", replace(inp, extras=more), False))
    if cover == "comprehensive":
        variants.append(("OPT-TPO", f"{_COVER_NAMES['third_party']}: Legal minimum", replace(inp, cover_type="third_party", extras=[]), False))
    elif cover == "third_party" and inp.sum_insured:
        variants.append(("OPT-COMP", f"{_COVER_NAMES['comprehensive']}: Protect your vehicle", replace(inp, cover_type="comprehensive"), False))
    out = []
    for oid, name, v, rec in variants:
        b = rate(cfg, v)
        si = b["idv"] if v.cover_type != "third_party" else 0
        limits, excesses = option_terms(cfg, v.cover_type, v.extras, si, v.anti_theft_device, v.vehicle_type, v.cubic_capacity)
        out.append({
            "id": oid, "name": name, "coverType": v.cover_type, "sumInsured": si,
            "recommended": rec, "extrasKeys": v.extras if v.cover_type != "third_party" else [], "breakdown": b,
            "limits": limits, "excesses": excesses,
        })
    return out

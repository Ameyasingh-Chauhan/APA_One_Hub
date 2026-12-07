"""Rates from the rule book, and the Life rating engine (docs/04 section 5, docs/10 section 4).

`rules.json` is the single reference for the rating engine and for every AI prompt, so a rate is edited in one place
and both move. `rating_config(book, cfg)` lays the rates found in the rule book over the defaults in `config.json`;
a rate the rule book does not state keeps its configured value.

The Life engine is as deterministic as the Motor one: every line is rounded to the rupee as it is computed and each
total is the sum of the lines above it, so the breakdown on screen adds up exactly. No AI anywhere near it.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from app.money import rupees

Rec = dict[str, Any]

LIFE_PLANS = ("term", "whole_life", "endowment", "education", "funeral")
PLAN_NAME = {"term": "Term life", "whole_life": "Whole life", "endowment": "Endowment", "education": "Education plan",
             "funeral": "Funeral cover"}
SAVINGS_PLANS = ("endowment", "whole_life", "education")
RIDER_LABEL = {"accidental_death": "Accidental death rider", "critical_illness": "Critical illness rider",
               "waiver_of_premium": "Waiver of premium rider"}


class RatingError(Exception):
    """The risk cannot be rated (and why). The message is for the underwriter."""

    def __init__(self, message: str, rule_id: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.rule_id = rule_id


def _rule(book: Rec, rule_id: str) -> Rec | None:
    return next((r for r in book.get("rules", []) if r["id"] == rule_id), None)


def rating_config(book: Rec, cfg: Rec) -> Rec:
    """`cfg` with the rates the rule book states laid over it (a deep copy: neither input is changed)."""
    out = copy.deepcopy(cfg)
    r, lv = out["rating"], out["levies"]
    if (rule := _rule(book, "MP-IDV-01")):
        r["idvDepreciation"] = {"bands": rule["basis"]["bands"], "agreed": rule["basis"]["agreed"]}
    if (rule := _rule(book, "MP-RATE-01")):
        r["odRates"] = rule["basis"]["odRates"]
        r["ageBandsYears"] = rule["basis"].get("ageBandsYears", [5, 10])
    if (rule := _rule(book, "MP-RATE-03")):
        r["tpTariff"] = rule["basis"]["tpTariff"]
    if (rule := _rule(book, "MP-CPA-01")):
        r["cpa"] = {**r.get("cpa", {}), "sumInsured": rule["basis"]["sumInsured"], "premium": rule["basis"]["premium"]}
    if (rule := _rule(book, "MP-LOAD-01")):
        r["antiTheftDiscount"] = {"rate": rule["basis"]["rate"], "max": rule["basis"]["max"]}
    if (rule := _rule(book, "MP-LOAD-02")):
        r.setdefault("loadings", {})["vehicleOver15Years"] = rule["basis"]["rate"]
    if (rule := _rule(book, "MP-NCD-01")):
        r["ncdBands"] = rule["basis"]["bands"]
    for rid in ("MP-EXT-01", "MP-EXT-02", "MP-EXT-03", "MP-EXT-04", "MP-EXT-05"):
        if (rule := _rule(book, rid)):
            b = rule["basis"]
            spec = r["extras"].get(b["key"], {"label": b["key"]})
            for k in ("rate", "flat", "limit"):
                if k in b:
                    spec[k] = b[k]
            r["extras"][b["key"]] = spec
    if (rule := _rule(book, "IN-GST-01")):
        lv["gst"] = {**lv.get("gst", {"label": "GST"}), "rate": rule["basis"]["rate"]}
    if (rule := _rule(book, "IN-GST-02")):
        lv["lifeSavingsFirstYear"] = rule["basis"]["firstYear"]
        lv["lifeSavingsRenewal"] = rule["basis"]["renewal"]
    if (rule := _rule(book, "MP-EXC-01")):
        out.setdefault("excesses", {})["compulsory"] = dict(rule["basis"]["amounts"])
    if (rule := _rule(book, "MP-COMM-01")):
        r["commissionRate"] = rule["basis"]["odRate"]
        r["tpCommissionRate"] = rule["basis"]["tpRate"]

    life: Rec = {"plans": {}, "loadings": {}, "riders": {}, "levies": lv, "ruleBookVersion": book.get("version")}
    for i, plan in enumerate(LIFE_PLANS, start=1):
        if (rule := _rule(book, f"LF-RATE-0{i}")):
            life["plans"][plan] = {**rule["basis"], "ruleId": rule["id"]}
    for rid, key in (("LF-LOAD-01", "smoker"), ("LF-LOAD-02", "bmi"), ("LF-LOAD-03", "conditions"), ("LF-LOAD-04", "hazardous"),
                     ("LF-MODE-01", "mode")):
        if (rule := _rule(book, rid)):
            life["loadings"][key] = {**rule["basis"], "ruleId": rule["id"]}
    for rid in ("LF-EXT-01", "LF-EXT-02", "LF-EXT-03"):
        if (rule := _rule(book, rid)):
            life["riders"][rule["basis"]["key"]] = {**rule["basis"], "ruleId": rule["id"]}
    life["commissionRate"] = (_rule(book, "LF-COMM-01") or {"basis": {"rate": 0.25}})["basis"]["rate"]
    life["commissionRuleId"] = "LF-COMM-01"
    life["essentialFactor"] = (_rule(book, "LF-OPT-01") or {"basis": {"essentialFactor": 0.6}})["basis"]["essentialFactor"]
    life["plusRiders"] = (_rule(book, "LF-OPT-01") or {"basis": {"plusRiders": ["accidental_death", "critical_illness"]}})["basis"]["plusRiders"]
    life["maxUwLoading"] = (_rule(book, "ALL-UW-LOAD-01") or {"basis": {"maxRate": 1.0}})["basis"]["maxRate"]
    out["lifeRating"] = life
    out["ruleBookVersion"] = book.get("version")
    return out


# ---------------------------------------------------------------------------
# Life
# ---------------------------------------------------------------------------

@dataclass
class LifeRatingInput:
    plan: str
    sum_assured: int
    age: int
    frequency: str = "annual"                 # annual | half_yearly | quarterly | monthly
    term_years: int | None = None
    smoker: bool = False
    bmi: float | None = None
    conditions: bool = False
    hazardous: bool = False
    riders: list[str] = field(default_factory=list)
    uw_loading_rate: float = 0.0              # an underwriter's added loading (ALL-UW-LOAD-01)
    uw_loading_reason: str | None = None
    business_type: str = "new_business"


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def bmi_of(height_cm: float | None, weight_kg: float | None) -> float | None:
    if not height_cm or not weight_kg or height_cm <= 0:
        return None
    return round(float(weight_kg) / ((float(height_cm) / 100) ** 2), 1)


def rate_life(cfg: Rec, inp: LifeRatingInput) -> Rec:
    life = cfg["lifeRating"]
    plan = life["plans"].get(inp.plan)
    if plan is None:
        raise RatingError(f"No rate is set for the {PLAN_NAME.get(inp.plan, inp.plan)} plan.")
    if not 18 <= inp.age <= 65:
        raise RatingError(f"Age {inp.age} at commencement is outside the 18 to 65 entry range.", "LF-UW-02")
    if inp.term_years and inp.age + inp.term_years > 75:
        raise RatingError(f"Age {inp.age} plus a {inp.term_years}-year term ends past age 75.", "LF-UW-02")
    band = next(b for b in plan["bands"] if b["ageFrom"] <= inp.age <= b["ageTo"])
    raw = inp.sum_assured * band["rate"]
    basic = rupees(max(raw, plan["minPremium"]))
    basis = {"rate": band["rate"], "ageBand": f"{band['ageFrom']} to {band['ageTo']}", "age": inp.age, "minPremium": plan["minPremium"],
             "ruleId": plan["ruleId"], "minimumApplied": raw < plan["minPremium"]}

    ld = life["loadings"]
    loadings: list[Rec] = []
    if inp.smoker and "smoker" in ld:
        loadings.append({"key": "smoker", "label": "Smoker", "rate": ld["smoker"]["rate"], "ruleId": ld["smoker"]["ruleId"]})
    if inp.bmi is not None and "bmi" in ld:
        b = ld["bmi"]
        if inp.bmi >= b["bmiHigh"]:
            loadings.append({"key": "bmiHigh", "label": f"Body mass index {inp.bmi:g} (30 or more)", "rate": b["rateHigh"], "ruleId": ld["bmi"]["ruleId"]})
        elif inp.bmi < b["bmiLow"]:
            loadings.append({"key": "bmiLow", "label": f"Body mass index {inp.bmi:g} (below 18.5)", "rate": b["rateLow"], "ruleId": ld["bmi"]["ruleId"]})
    if inp.conditions and "conditions" in ld:
        loadings.append({"key": "conditions", "label": "Declared condition or medication", "rate": ld["conditions"]["rate"], "ruleId": ld["conditions"]["ruleId"]})
    if inp.hazardous and "hazardous" in ld:
        loadings.append({"key": "hazardous", "label": "Hazardous pursuit", "rate": ld["hazardous"]["rate"], "ruleId": ld["hazardous"]["ruleId"]})
    mode = ld.get("mode", {})
    mode_rate = float(mode.get(inp.frequency, 0.0))
    if mode_rate > 0:
        loadings.append({"key": "mode", "label": f"Paid {inp.frequency.replace('_', '-')} ({mode_rate * 100:g}% loading)", "rate": mode_rate,
                         "ruleId": mode["ruleId"]})
    if inp.uw_loading_rate > 0:
        if inp.uw_loading_rate > life["maxUwLoading"] + 1e-9:
            raise RatingError(f"An underwriter loading cannot exceed {life['maxUwLoading'] * 100:g}% of the basic premium.", "ALL-UW-LOAD-01")
        loadings.append({"key": "uwLoading", "label": f"Underwriter loading ({inp.uw_loading_rate * 100:g}%)", "rate": inp.uw_loading_rate,
                         "ruleId": "ALL-UW-LOAD-01", "reason": inp.uw_loading_reason})
    for item in loadings:
        item["amount"] = rupees(basic * item["rate"])
    loadings_total = sum(i["amount"] for i in loadings)

    extras: list[Rec] = []
    for key in inp.riders:
        spec = life["riders"].get(key)
        if not spec:
            continue
        amount = rupees(basic * spec["rate"]) if spec["appliesTo"] == "basicPremium" else rupees(inp.sum_assured * spec["rate"])
        extras.append({"key": key, "label": RIDER_LABEL.get(key, key), "amount": amount, "ruleId": spec["ruleId"]})
    extras_total = sum(e["amount"] for e in extras)

    subtotal = basic + loadings_total + extras_total
    # GST (IN-GST-01, IN-GST-02): 18% on pure protection (term, funeral) and riders; 4.5% first year / 2.25% renewal on savings plans.
    lv = life["levies"]
    if inp.plan in SAVINGS_PLANS:
        rider_total = extras_total
        base_part = subtotal - rider_total
        sav_rate = float(lv.get("lifeSavingsRenewal", 0.0225) if inp.business_type == "renewal" else lv.get("lifeSavingsFirstYear", 0.045))
        levies = [{"key": "gst", "label": f"GST on the plan premium ({sav_rate * 100:g}%, {'renewal' if inp.business_type == 'renewal' else 'first year'})",
                   "amount": rupees(base_part * sav_rate), "ruleId": "IN-GST-02", "rate": sav_rate}]
        if rider_total:
            g = float(lv["gst"]["rate"])
            levies.append({"key": "gst_riders", "label": f"GST on riders ({g * 100:g}%)", "amount": rupees(rider_total * g), "ruleId": "IN-GST-01", "rate": g})
    else:
        g = float(lv["gst"]["rate"])
        levies = [{"key": "gst", "label": f"GST ({g * 100:g}%)", "amount": rupees(subtotal * g), "ruleId": "IN-GST-01", "rate": g}]
    total = subtotal + sum(x["amount"] for x in levies)
    commission = rupees(subtotal * life["commissionRate"])
    periods = int(mode.get("periods", {}).get(inp.frequency, 1))
    return {
        "basicPremium": basic, "basicBasis": basis, "loadings": loadings,
        "ncd": {"claimFreeYears": 0, "rate": 0.0, "amount": 0},
        "extras": extras, "subtotal": subtotal, "levies": levies, "totalPayable": total,
        "commission": commission, "commissionRate": life["commissionRate"], "netToInsurer": total - commission,
        "commissionBasis": {"rate": life["commissionRate"], "ruleId": "LF-COMM-01",
                            "text": f"Suggested payout: {life['commissionRate'] * 100:g}% of the premium excluding GST. APA decides the final payout."},
        "currency": "INR",
        "instalment": {"frequency": inp.frequency, "periodsPerYear": periods, "amount": rupees(total / periods)},
    }


def life_terms(cfg: Rec, inp: LifeRatingInput) -> tuple[Rec, Rec]:
    """Benefits (what is paid) and the exclusions and waiting periods that go with them."""
    life = cfg["lifeRating"]
    benefits: Rec = {"deathBenefit": inp.sum_assured}
    waits: Rec = {"suicideExclusion": "First 12 months (80% of premiums paid refunded)", "naturalDeathWaiting": "None (fully underwritten)"}
    if "accidental_death" in inp.riders:
        benefits["accidentalDeath"] = inp.sum_assured * 2
    if "critical_illness" in inp.riders:
        ci = life["riders"].get("critical_illness", {})
        benefits["criticalIllness"] = rupees(inp.sum_assured * ci.get("benefitRate", 0.5))
        waits["criticalIllnessWaiting"] = f"{ci.get('waitingDays', 90)} days"
    if "waiver_of_premium" in inp.riders:
        benefits["premiumWaiver"] = "Future premiums waived on total disability"
    return benefits, waits


def build_life_options(cfg: Rec, inp: LifeRatingInput) -> list[Rec]:
    """Standard (as requested), Plus (adds the riders) and Essential (a reduced sum assured), per LF-OPT-01."""
    life = cfg["lifeRating"]
    name = PLAN_NAME.get(inp.plan, inp.plan)
    plus_riders = list(dict.fromkeys([*inp.riders, *life["plusRiders"]]))
    variants: list[tuple[str, str, LifeRatingInput, bool]] = [
        ("OPT-LF-A", f"{name}: Standard", inp, True),
        ("OPT-LF-B", f"{name}: Plus", replace(inp, riders=plus_riders), False),
    ]
    essential_sa = int(round(inp.sum_assured * life["essentialFactor"] / 1000.0) * 1000)
    if essential_sa >= 100_000:
        variants.append(("OPT-LF-C", f"{name}: Essential", replace(inp, sum_assured=essential_sa, riders=[]), False))
    out = []
    for oid, nm, v, rec in variants:
        b = rate_life(cfg, v)
        benefits, waits = life_terms(cfg, v)
        out.append({"id": oid, "name": nm, "coverType": v.plan, "sumInsured": v.sum_assured, "recommended": rec,
                    "extrasKeys": v.riders, "breakdown": b, "limits": benefits, "excesses": waits})
    return out

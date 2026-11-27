"""AI beside the pricing (docs/10): the independent premium check, the customer's plain-language quote, the underwriter's briefing.

None of these produces money. The premium is the engine's, always. What the model does:

  * `rationale`  re-derives the premium from the rule book without seeing the engine's answer; the portal then compares the
                 two line by line, to the rupee, in code (`reconcile`). Agreement shows the working under **Why this
                 premium?**; a difference blocks nothing but is shown, side by side, as the control doing its job.
  * `explain`    writes the customer's words for each option from figures it was given; a static version is used if the model
                 is unavailable or its answer fails the rationale checks, and is labelled as such.
  * `risk`       prepares the briefing an underwriter reads before deciding. It never decides.
"""

from __future__ import annotations

import json
from typing import Any

from app.ai.context import load_rules
from app.ai.gemini import AiUnavailable, run_prompt
from app.ai.validators import RationaleError, collect_numbers, validate_rationale
from app.products import LIFE, product_of, subject_label
from app.services import quote_service
from app.services import rating_rules as rr
from app.store.json_store import get_store
from app.money import inr

Rec = dict[str, Any]

LINES = ("basicPremium", "loadingsTotal", "extrasTotal", "subtotal", "leviesTotal", "totalPayable", "commission", "netToInsurer")
LINE_LABEL = {"basicPremium": "Basic premium", "loadingsTotal": "Loadings", "extrasTotal": "Extras and riders", "subtotal": "Subtotal",
              "leviesTotal": "GST", "totalPayable": "Total payable", "commission": "Suggested broker payout", "netToInsurer": "APA's share"}


def _sfx(case: Rec, prompt: str) -> str:
    return f"{prompt}_life" if product_of(case) == LIFE else prompt


async def _rule_numbers(product: str) -> tuple[set[str], list[Rec]]:
    _, rules = await load_rules(None, product)
    return collect_numbers([r.get("statement", "") + json.dumps(r.get("basis", {})) for r in rules]), rules


def engine_lines(b: Rec) -> dict[str, int]:
    return {"basicPremium": b["basicPremium"], "loadingsTotal": sum(i["amount"] for i in b["loadings"]),
            "extrasTotal": sum(e["amount"] for e in b["extras"]), "subtotal": b["subtotal"],
            "leviesTotal": sum(x["amount"] for x in b["levies"]), "totalPayable": b["totalPayable"],
            "commission": b["commission"], "netToInsurer": b["netToInsurer"]}


def _allowance(breakdown: Rec) -> dict[str, int]:
    """How far a line may differ from the engine's and still be only a matter of *where the rounding happens*. The engine rounds
    every line to the rupee as it goes; a model that rounds once at the end of a group can land a rupee away per rounded
    item. Nothing else is excused: a missed loading or a wrong rate is hundreds or thousands, not a rupee."""
    pct_levies = sum(1 for lv in breakdown["levies"] if "%" in lv["label"])
    return {"leviesTotal": pct_levies, "totalPayable": pct_levies, "netToInsurer": pct_levies, "commission": 1}


def reconcile(derivation: Rec, breakdown: Rec) -> Rec:
    """The model's independent figures against the engine's, line by line. Done here, in code, so the model cannot wave its own
    answer through. Lines must agree to the rupee, except for rounding of GST (see `_allowance`), which is
    reported as such and not hidden."""
    eng = engine_lines(breakdown)
    allow = _allowance(breakdown)
    lines = []
    for k in LINES:
        model = derivation.get(k)
        m = int(round(float(model))) if isinstance(model, (int, float)) else None
        diff = None if m is None else m - eng[k]
        exact = m == eng[k]
        rounding = (not exact) and diff is not None and abs(diff) <= allow.get(k, 0)
        lines.append({"line": k, "label": LINE_LABEL[k], "model": m, "engine": eng[k], "difference": diff, "agreed": exact or rounding, "rounding": rounding})
    bad = [ln for ln in lines if not ln["agreed"]]
    near = [ln for ln in lines if ln["rounding"]]
    summary = ("All eight lines agree to the rupee." if not bad and not near else
               "Every line agrees; GST differs by a rupee because the model rounds it at a different point than the engine." if not bad
               else f"{len(bad)} line{'s' if len(bad) != 1 else ''} differ: " + ", ".join(LINE_LABEL[b_["line"]].lower() for b_ in bad) + ".")
    return {"status": "agreed" if not bad else "differs", "lines": lines, "disputed": [b_["line"] for b_ in bad], "roundingOnly": bool(near) and not bad,
            "summary": summary}


def _quote_input(case: Rec, vals: dict[str, Any], option: Rec, amendments: Rec) -> Rec:
    a_rate = float(amendments.get("loadingPct") or 0) / 100.0
    uw = {"rate": a_rate, "reason": amendments.get("loadingReason"), "ruleId": "ALL-UW-LOAD-01"} if a_rate else None
    if product_of(case) == LIFE:
        inp = quote_service.pricing_input(case, vals, amendments)
        return {"plan": option["coverType"], "sumAssured": option["sumInsured"], "ageAtCommencement": inp.age, "termYears": inp.term_years,
                "premiumFrequency": inp.frequency, "smoker": inp.smoker, "bodyMassIndex": inp.bmi,
                "declaresConditionOrMedication": inp.conditions, "declaresHazardousPursuit": inp.hazardous,
                "riders": option["extrasKeys"], "underwriterLoading": uw, "businessType": inp.business_type}
    inp = quote_service.pricing_input(case, vals, amendments)
    return {"coverType": option["coverType"], "sumInsured": option["sumInsured"], "extras": option["extrasKeys"],
            "periodFrom": vals.get("cover.periodFrom") or (case.get("requestedCover") or {}).get("periodFrom"),
            "vehicle": {"vehicleType": inp.vehicle_type, "yearOfManufacture": inp.year_of_manufacture, "cubicCapacity": inp.cubic_capacity,
                        "grossWeight": inp.gross_weight, "antiTheftDevice": inp.anti_theft_device, "inceptionYear": inp.inception_year,
                        "individualOwner": inp.individual_owner},
            "declaredValue": inp.sum_insured, "idv": option["breakdown"].get("idv"),
            "drivers": [{"age": a} for a in inp.driver_ages], "anyConvictionsLast5Years": inp.any_convictions,
            "businessType": inp.business_type, "claimFreeYears": inp.claim_free_years, "underwriterLoading": uw}


async def rationale(case: Rec, quote: Rec, option_id: str, extraction: Rec | None) -> Rec:
    """Why this premium? One option, independently derived and reconciled with the engine."""
    option = next((o for o in quote["options"] if o["id"] == option_id), None)
    if option is None:
        return {"status": "unavailable", "message": "That option is not on this quote."}
    cfg = await get_store().read("config")
    if cfg.get("ai", {}).get("rationaleMode", "verify") == "off":
        return {"status": "off", "message": "The independent check is switched off in the demo controls."}
    vals = quote_service.vals_of(extraction)
    try:
        qi = _quote_input(case, vals, option, quote.get("amendments") or {})
    except (rr.RatingError, ValueError) as e:
        return {"status": "unavailable", "message": getattr(e, "message", str(e))}
    product = product_of(case)
    rule_nums, _ = await _rule_numbers(product)

    def validator(data: Rec, pack_ids: list[str]) -> None:
        allowed = rule_nums | collect_numbers(qi, data.get("derivation", {}))
        validate_rationale(data["rationale"], valid_rule_ids=set(pack_ids), allowed_numbers=allowed, rules_required=True, allow_derived=True)

    try:
        r = await run_prompt(
            _sfx(case, "premium_rationale"), variables={"quoteInput": qi}, entity_type="quote", entity_id=quote["id"],
            case_facts={"product": product, "businessType": case["businessType"], "optionId": option_id},
            absent_facts=[] if qi.get("claimFreeYears") or case["businessType"] == "new_business" else ["claims history (not available)"],
            input_summary={"quoteId": quote["id"], "optionId": option_id}, validator=validator, min_output_tokens=12288,
            summarise_result=lambda d: {"total": d["derivation"]["totalPayable"]})
    except AiUnavailable as e:
        return {"status": "unavailable", "message": f"The independent check could not run ({e.message}). The engine's breakdown stands.",
                "code": e.code}
    rec = reconcile(r.data["derivation"], option["breakdown"])
    return {"status": "verified" if rec["status"] == "agreed" and r.rationale_status != "unverified" else ("differs" if rec["status"] == "differs" else "unverified"),
            "reconciliation": rec, "derivation": r.data["derivation"], "rationale": r.data["rationale"],
            "rulesNotCovered": r.data.get("rulesNotCovered", []), "assumptions": r.data.get("assumptions", []), "warnings": r.data.get("warnings", []),
            "rationaleStatus": r.rationale_status, "recordId": r.record_id, "model": r.model, "latencyMs": r.latency_ms,
            "ruleBookVersion": quote.get("ruleBookVersion"), "optionId": option_id}


# ---------------------------------------------------------------------------
# The customer's words
# ---------------------------------------------------------------------------

def static_explanation(case: Rec, quote: Rec) -> Rec:
    """Used when the model is unavailable or its answer fails the checks: plain, built only from the quote's own figures."""
    life = product_of(case) == LIFE
    opts = []
    for o in quote["options"]:
        lim, exc, b = o["limits"], o["excesses"], o["breakdown"]
        if life:
            covered = [f"Your family receives {inr(int(lim['deathBenefit']))} if you die."]
            if "accidentalDeath" in lim:
                covered.append(f"If you die in an accident, {inr(int(lim['accidentalDeath']))} is paid.")
            if "criticalIllness" in lim:
                covered.append(f"If you are diagnosed with a listed serious illness, {inr(int(lim['criticalIllness']))} is paid.")
            if "premiumWaiver" in lim:
                covered.append("If you become totally disabled, your future premiums are waived.")
            not_covered = [f"Death by suicide in the first 12 months ({exc.get('suicideExclusion', '')}).",
                           "Illness or conditions that were not declared on your proposal.",
                           "Death from a hazardous activity you did not declare."]
            excess = "Life cover has no excess. Instead there are waiting periods: " + "; ".join(f"{v}" for v in exc.values()) + "."
            headline = f"{o['name']}: {inr(int(o['sumInsured']))} for your family."
            inst = b.get("instalment") or {}
            trade = (f"It costs {inr(b['totalPayable'])} a year" + (f", or {inr(inst['amount'])} {str(inst['frequency']).replace('_', '-')}" if inst.get("amount") and inst.get("periodsPerYear", 1) > 1 else "") + ".")
        else:
            names = {"idv": "Your vehicle (IDV)", "thirdPartyProperty": "Damage to other people's property", "thirdPartyInjury": "Injury to other people",
                     "ownerDriverPA": "Personal accident cover for you as owner-driver"}
            covered = [f"{names.get(k, k)}: {inr(int(v))}" if isinstance(v, (int, float)) else f"{names.get(k, k)}: {v}" for k, v in lim.items()]
            not_covered = ["Wear and tear, or mechanical breakdown.", "Driving without a valid licence, or drunk.",
                           "Using a private vehicle for hire or reward."]
            ex_names = {"compulsoryDeductible": "Compulsory deductible", "partsDepreciation": "Depreciation on parts"}
            excess = ("If you claim for damage to your vehicle: " + "; ".join(f"{ex_names.get(k, k)}: {v}" for k, v in exc.items()) + "."
                      if exc else "Third-party claims carry no deductible.")
            headline = f"{o['name']}" + (f": your vehicle insured for {inr(int(o['sumInsured']))}." if o["sumInsured"] else ".")
            trade = f"It costs {inr(b['totalPayable'])} for the year, including GST."
        opts.append({"optionId": o["id"], "headline": headline, "whatsCovered": covered, "whatsNotCovered": not_covered,
                     "excessExplained": excess, "whyThisOption": "The broker recommends this one." if o.get("recommended") else "An alternative to compare.",
                     "tradeOff": trade, "ruleIds": []})
    return {"source": "fallback", "options": opts, "comparison": "Compare what each option pays with what it costs.",
            "statutoryNote": "GST is charged on the premium as the law requires; it is shown as its own line.",
            "nextStep": "When you accept, your application is registered with APA and your policy is prepared. You then pay APA directly through the link your broker sends.", "rationale": [],
            "rationaleStatus": "n/a"}


async def explain(case: Rec, quote: Rec, customer: Rec) -> Rec:
    product = product_of(case)
    cfg = await get_store().read("config")
    if cfg.get("ai", {}).get("rationaleMode", "verify") == "off":
        return static_explanation(case, quote)
    opts = [{k: o[k] for k in ("id", "name", "coverType", "sumInsured", "recommended", "limits", "excesses", "extrasKeys")}
            | {"totalPayable": o["breakdown"]["totalPayable"], "instalment": o["breakdown"].get("instalment"),
               "breakdown": {"basicPremium": o["breakdown"]["basicPremium"], "levies": o["breakdown"]["levies"]},
               **({"amendedTerms": o["amendedTerms"]} if o.get("amendedTerms") else {})} for o in quote["options"]]
    ctx = {"product": product, "subject": subject_label(case), "customer": customer["fullName"], "businessType": case["businessType"],
           "firstPolicyWithBroker": case["businessType"] == "new_business"}
    rule_nums, _ = await _rule_numbers(product)

    def validator(data: Rec, pack_ids: list[str]) -> None:
        allowed = rule_nums | collect_numbers(opts, ctx)
        validate_rationale(data["rationale"], valid_rule_ids=set(pack_ids), allowed_numbers=allowed, rules_required=True, allow_derived=True)
        for o in data["options"]:
            bad = [i for i in o["ruleIds"] if i not in pack_ids]
            if bad:
                raise RationaleError(f"option {o['optionId']} cites unknown rule id(s) {bad}")

    try:
        r = await run_prompt(_sfx(case, "quote_explainer"), variables={"quoteOptions": opts, "customerContext": ctx}, entity_type="quote",
                             entity_id=quote["id"], case_facts={"product": product, "businessType": case["businessType"]},
                             input_summary={"quoteId": quote["id"], "options": len(opts)}, validator=validator, min_output_tokens=8192,
                             summarise_result=lambda d: {"options": len(d["options"])})
    except AiUnavailable:
        return static_explanation(case, quote)
    if r.rationale_status == "unverified":
        return static_explanation(case, quote)
    known = {o["id"] for o in quote["options"]}
    data = {k: r.data[k] for k in ("options", "comparison", "statutoryNote", "nextStep", "rationale")}
    if {o["optionId"] for o in data["options"]} != known:
        return static_explanation(case, quote)
    return {"source": "vertex", **data, "rationaleStatus": r.rationale_status, "recordId": r.record_id, "model": r.model}


# ---------------------------------------------------------------------------
# The underwriter's briefing
# ---------------------------------------------------------------------------

def static_risk(case: Rec, ext: Rec | None, preview: Rec) -> Rec:
    v = case.get("validation") or {}
    failed = [r for r in v.get("businessRules", []) if r.get("pass") is False]
    return {"source": "fallback", "summary": ("The briefing could not be written by AI, so this is the rule check only. "
            + (f"{len(failed)} rule(s) need attention." if failed else "Every rule check passed.")),
            "findings": [{"dimension": r["label"], "severity": "high" if r["severity"] == "blocker" else "medium", "finding": r.get("detail") or r["label"],
                          "evidence": [], "ruleIds": r.get("ruleIds", []), "implication": ""} for r in failed],
            "scoring": None, "recommendation": None, "recommendationReasoning": "", "suggestedAmendments": [], "informationToRequest": [],
            "makerCheckerRequired": bool((preview.get("makerChecker") or {}).get("required")),
            "makerCheckerTriggers": (preview.get("makerChecker") or {}).get("reasons", []), "positiveFactors": [], "questionsForUnderwriter": [],
            "rationale": [], "confidenceInAssessment": None, "limitationsOfThisAssessment": ["Written without AI."], "rationaleStatus": "n/a"}


async def risk(case: Rec, customer: Rec, ext: Rec | None, preview: Rec) -> Rec:
    product = product_of(case)
    vals = quote_service.vals_of(ext)
    rec_opt = next((o for o in preview.get("options", []) if o.get("recommended")), None)
    case_summary = {"product": product, "businessType": case["businessType"], "insured": customer["fullName"], "subject": subject_label(case),
                    "cover": case.get("requestedCover"), "vehicle": case.get("vehicle") if product != LIFE else None,
                    "life": case.get("life") if product == LIFE else None, "drivers": case.get("drivers"),
                    "keyValues": {k: v for k, v in vals.items() if k.startswith(("life.", "medical.", "vehicle.", "cover.", "use.", "history.", "drivers."))}}
    ex_summary = {"overallConfidence": (ext or {}).get("overallConfidence"), "corrected": [f["path"] for f in (ext or {}).get("fields", []) if f.get("corrected")],
                  "documentsPresent": [c["key"] for c in case.get("checklist", []) if c["status"] == "present"],
                  "documentsMissing": [c["key"] for c in case.get("checklist", []) if c["required"] and c["status"] != "present"]}
    cc = {"mismatches": [{"field": m["field"], "status": m["status"], "resolved": m.get("resolved"), "resolvedValue": m.get("resolvedValue")}
                         for m in (ext or {}).get("mismatches", [])], "summary": ((ext or {}).get("crossCheck") or {}).get("summary")}
    dup = (case.get("validation") or {}).get("duplicateCheck")
    rule_nums, _ = await _rule_numbers(product)

    def validator(data: Rec, pack_ids: list[str]) -> None:
        allowed = rule_nums | collect_numbers(case_summary, ex_summary, cc, dup, rec_opt and rec_opt["breakdown"])
        # A briefing is judgement over many facts, so a step need not cite a rule (its findings do, and every id it cites must exist);
        # every number must still come from the case, the rules, or arithmetic on them.
        validate_rationale(data["rationale"], valid_rule_ids=set(pack_ids), allowed_numbers=allowed, rules_required=False, allow_derived=True)

    try:
        r = await run_prompt(
            _sfx(case, "risk_assessment"),
            variables={"caseSummary": case_summary, "extractionSummary": ex_summary, "crossCheckResult": cc, "duplicateCheck": dup,
                       "premiumBreakdown": rec_opt["breakdown"] if rec_opt else {"note": "not priced yet"}},
            entity_type="case", entity_id=case["id"], case_facts={"product": product, "businessType": case["businessType"]},
            absent_facts=["claims history from the core (not available)"] if product != LIFE else ["previous insurer history (not available)"],
            input_summary={"caseId": case["id"]}, validator=validator, min_output_tokens=12288,
            summarise_result=lambda d: {"recommendation": d["recommendation"], "band": d["scoring"]["band"]})
    except AiUnavailable:
        return static_risk(case, ext, preview)
    d = r.data
    return {"source": "vertex", **{k: d[k] for k in ("summary", "findings", "scoring", "recommendation", "recommendationReasoning",
                                                     "suggestedAmendments", "informationToRequest", "makerCheckerRequired", "makerCheckerTriggers",
                                                     "positiveFactors", "questionsForUnderwriter", "rationale", "confidenceInAssessment",
                                                     "limitationsOfThisAssessment")},
            "rationaleStatus": r.rationale_status, "recordId": r.record_id, "model": r.model, "latencyMs": r.latency_ms}

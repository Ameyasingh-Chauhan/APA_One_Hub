"""The wording of a policy: prose from Gemini, every figure from the engine.

The model writes the schedule's narrative and picks the clauses; it may not write a number. Wherever a figure belongs it writes a
token (`{{SUM_INSURED}}`) and the portal fills it from the accepted quote. A response with a literal digit, or a token that is not
on the permitted list, is rejected, and a static template is used instead (and labelled as such). Nothing the customer holds
therefore contains a figure the rating engine did not produce.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any

from app.ai.gemini import AiUnavailable, run_prompt
from app.ai.pricing_ai import _rule_numbers
from app.ai.validators import SMALL_INT_MAX, RationaleError, _numbers_in, collect_numbers, validate_rationale
from app.products import LIFE, LIFE_PLAN_LABEL, product_of, vehicle_type_label
from app.money import rs

Rec = dict[str, Any]
log = logging.getLogger("apa.wording")

TOKEN_RE = re.compile(r"\{\{([^{}]+)\}\}")
MOTOR_TOKENS = {"SUM_INSURED", "IDV", "PREMIUM", "OD_PREMIUM", "TP_PREMIUM", "CPA_PREMIUM", "GST", "TOTAL_PAYABLE", "PERIOD_FROM", "PERIOD_TO",
                "POLICY_NUMBER", "REGISTRATION", "CHASSIS", "ENGINE", "INSURED_NAME", "LIMIT_TPP", "LIMIT_CPA", "COMPULSORY_DEDUCTIBLE",
                "COMMISSION", "ISSUE_DATE", "BROKER_NAME"}
LIFE_TOKENS = {"SUM_ASSURED", "PREMIUM", "GST", "TOTAL_PAYABLE", "PERIOD_FROM", "PERIOD_TO", "POLICY_NUMBER", "INSURED_NAME", "PLAN", "TERM",
               "FREQUENCY", "SUICIDE_MONTHS", "NATURAL_DEATH_WAIT_MONTHS", "CRITICAL_ILLNESS_WAIT_DAYS", "COMMISSION",
               "ISSUE_DATE", "BROKER_NAME"}
PROSE_FIELDS = ("preamble", "coverDescription", "claimsProcedure", "statutoryNotice", "intermediaryNotice")
CERT_FIELDS = ("personsEntitledToDrive", "limitationsAsToUse", "certificationStatement", "validityNote", "dmvicNote", "fraudWarning")


def kes(n: Any) -> str:
    """Money for the policy documents: Rs. with Indian grouping (the PDF fonts have no ₹ glyph)."""
    return rs(n)


def dmy(iso: str | None) -> str:
    if not iso:
        return "—"
    d = date.fromisoformat(str(iso)[:10])
    return f"{d.day:02d} {d:%b %Y}"


# ---------------------------------------------------------------------------
# The figures the tokens stand for
# ---------------------------------------------------------------------------

def token_values(policy: Rec, party: Rec) -> dict[str, str]:
    """token -> text, from the policy (itself built from the accepted quote)."""
    b = policy["breakdown"]
    gst = sum(int(x.get("amount", 0)) for x in b.get("levies", []))
    lim = policy.get("limits") or {}
    exc = policy.get("excesses") or {}
    v = policy.get("vehicle") or {}
    life = policy.get("life") or {}
    out = {
        "SUM_INSURED": kes(policy["sumInsured"]), "IDV": kes(b.get("idv") or policy["sumInsured"]), "SUM_ASSURED": kes(policy["sumInsured"]),
        "PREMIUM": kes(b["subtotal"]), "OD_PREMIUM": kes(b.get("odPremium", b.get("basicPremium", 0))), "TP_PREMIUM": kes(b.get("tpPremium", 0)),
        "CPA_PREMIUM": kes(b.get("cpaPremium", 0)), "GST": kes(gst),
        "TOTAL_PAYABLE": kes(b["totalPayable"]), "PERIOD_FROM": dmy(policy["periodFrom"]), "PERIOD_TO": dmy(policy["periodTo"]),
        "POLICY_NUMBER": policy["id"], "REGISTRATION": str(v.get("registrationNo") or "the vehicle"), "CHASSIS": str(v.get("chassisNo") or "—"),
        "ENGINE": str(v.get("engineNo") or "—"), "INSURED_NAME": party["customerName"], "BROKER_NAME": party["brokerName"],
        "ISSUE_DATE": dmy(policy.get("issuedAt") or policy.get("draftedAt")), "COMMISSION": kes(b["commission"]),
        "LIMIT_TPP": kes(lim.get("thirdPartyProperty", 0)), "LIMIT_CPA": kes(lim.get("ownerDriverPA", 0)),
        "COMPULSORY_DEDUCTIBLE": str(exc.get("compulsoryDeductible", "not applicable")).replace("₹", "Rs. "),
        "PLAN": LIFE_PLAN_LABEL.get(str(life.get("planType")), "Life plan"),
        "TERM": f"{life['termYears']} years" if life.get("termYears") else "the term of the policy",
        "FREQUENCY": str(life.get("premiumFrequency") or "annual").replace("_", " "),
        "SUICIDE_MONTHS": "12", "NATURAL_DEATH_WAIT_MONTHS": "0", "CRITICAL_ILLNESS_WAIT_DAYS": "90",
    }
    return out


def fill(text: str | None, tokens: dict[str, str]) -> str:
    return TOKEN_RE.sub(lambda m: tokens.get(m.group(1), m.group(0)), text or "")


def fill_wording(w: Rec, tokens: dict[str, str]) -> Rec:
    """The wording with every token replaced by its figure: what is printed."""
    out: Rec = {k: fill(w.get(k), tokens) for k in PROSE_FIELDS}
    out["clauses"] = [{**c, "title": fill(c.get("title"), tokens), "body": fill(c.get("body"), tokens)} for c in w.get("clauses", [])]
    out["conditionsPrecedent"] = [fill(x, tokens) for x in w.get("conditionsPrecedent", [])]
    out["generalExceptions"] = [fill(x, tokens) for x in w.get("generalExceptions", [])]
    return out


# ---------------------------------------------------------------------------
# The no-numbers rule
# ---------------------------------------------------------------------------

def _prose(w: Rec, fields: tuple[str, ...], with_lists: bool) -> list[tuple[str, str]]:
    out = [(k, str(w.get(k) or "")) for k in fields]
    if with_lists:
        for i, c in enumerate(w.get("clauses", [])):
            out += [(f"clauses[{i}].title", str(c.get("title") or "")), (f"clauses[{i}].body", str(c.get("body") or ""))]
        out += [(f"conditionsPrecedent[{i}]", str(x)) for i, x in enumerate(w.get("conditionsPrecedent", []))]
        out += [(f"generalExceptions[{i}]", str(x)) for i, x in enumerate(w.get("generalExceptions", []))]
    return out


def check_no_figures(w: Rec, permitted: set[str], *, fields: tuple[str, ...] = PROSE_FIELDS, with_lists: bool = True,
                     allowed: set[str] | None = None) -> None:
    """Raise RationaleError when any prose carries a figure it should not, or a token that is not permitted.

    Strict by default: no digit outside a token. With `allowed` (the numbers in the rule book and in the quote), a figure that is
    printed in one of those, or a small count such as "Section 2", is let through: the model may quote a rule's own percentage, but
    it cannot introduce a number the rule book and the quote do not contain."""
    for name, text in _prose(w, fields, with_lists):
        for t in TOKEN_RE.findall(text):
            if t not in permitted:
                raise RationaleError(f"{name} uses the token {{{{{t}}}}}, which is not on the permitted list")
        rest = TOKEN_RE.sub("", text)
        if allowed is None:
            stray = re.findall(r"\d+", rest)
        else:
            stray = [n for n in _numbers_in(rest) if n not in allowed and not (n.isdigit() and int(n) <= SMALL_INT_MAX)]
        if stray:
            raise RationaleError(f"{name} contains a literal number ({stray[0]}) that is not in the rule book or the quote. Write a permitted "
                                 "token wherever a figure belongs; the portal inserts every figure itself")


def check_edit(path: str, text: str, product: str) -> None:
    """The same rule for a person's edit at gate 6: a figure typed into the wording is refused, a token is welcome."""
    permitted = LIFE_TOKENS if product == LIFE else MOTOR_TOKENS
    for t in TOKEN_RE.findall(text):
        if t not in permitted:
            raise RationaleError(f"{{{{{t}}}}} is not a token the policy knows")
    if re.search(r"\d", TOKEN_RE.sub("", text)):
        raise RationaleError("Wording cannot carry a literal figure: use a token such as {{SUM_INSURED}} so the amount always matches the quote")


# ---------------------------------------------------------------------------
# The static wording (used when the model is unavailable or its answer is refused)
# ---------------------------------------------------------------------------

def static_wording(policy: Rec) -> Rec:
    product = product_of(policy)
    ex = set(policy.get("extrasKeys") or [])
    if product == LIFE:
        riders = ex
        clauses = [
            {"key": "suicide_exclusion", "title": "Suicide Exclusion", "ruleIds": ["LF-BEN-01"], "triggeredBy": "applies to every policy",
             "body": "If the Insured dies by suicide within {{SUICIDE_MONTHS}} months of the commencement of cover, no benefit is payable and the Company shall refund the premiums paid."},
            {"key": "waiting_period", "title": "Waiting Period for Natural Death", "ruleIds": ["LF-BEN-02"], "triggeredBy": "applies to every new policy",
             "body": "Death from natural causes within {{NATURAL_DEATH_WAIT_MONTHS}} months of the commencement of a new policy is not covered. Death by accident is covered from the commencement date."},
            {"key": "premium_grace", "title": "Premium Payment, Lapse and Reinstatement", "ruleIds": [], "triggeredBy": "applies to every policy",
             "body": "Premium is payable {{FREQUENCY}} through the intermediary. A policy on which premium is unpaid after the grace period lapses, and may be reinstated on terms the Company decides."},
            {"key": "nomination", "title": "Nomination of Beneficiaries", "ruleIds": ["LF-UW-03"], "triggeredBy": "applies to every policy",
             "body": "The benefit is paid to the Beneficiaries named in the schedule in the shares stated. Shares must total one hundred percent."},
        ]
        if "accidental_death" in riders:
            clauses.append({"key": "accidental_death", "title": "Accidental Death Benefit", "ruleIds": ["LF-EXT-01"], "triggeredBy": "accidental death rider in force",
                            "body": "Where the Insured dies by accident, the death benefit is doubled."})
        if "critical_illness" in riders:
            clauses.append({"key": "critical_illness", "title": "Critical Illness Benefit", "ruleIds": ["LF-EXT-02"], "triggeredBy": "critical illness rider in force",
                            "body": "On the diagnosis of a listed critical illness, after a waiting period of {{CRITICAL_ILLNESS_WAIT_DAYS}} days, the Company pays the benefit stated in the schedule."})
        if "waiver_of_premium" in riders:
            clauses.append({"key": "waiver", "title": "Waiver of Premium", "ruleIds": ["LF-EXT-03"], "triggeredBy": "waiver of premium rider in force",
                            "body": "If the Insured becomes totally disabled, the Company waives the premium that falls due afterwards."})
        return {
            "preamble": "ACMA Insurance (the Company), having received the premium from {{INSURED_NAME}} (the Insured), agrees to pay the benefits "
                        "described in this policy on the life of the Insured, under policy {{POLICY_NUMBER}}, from {{PERIOD_FROM}}, subject to its terms, exceptions and conditions.",
            "coverDescription": "This is a {{PLAN}} plan. The death benefit is the sum assured of {{SUM_ASSURED}}, payable to the Beneficiaries named in the schedule on the death "
                                "of the Insured while the policy is in force, subject to the clauses below.\n\nThe premium is {{TOTAL_PAYABLE}}, payable {{FREQUENCY}}.",
            "clauses": clauses,
            "conditionsPrecedent": ["The Insured has disclosed fully and truthfully all matters relating to health, occupation and lifestyle.",
                                    "The Insured notifies the Company of any material change in those matters.",
                                    "Premium is paid when due.",
                                    "A claim is notified promptly with the documents the Company requires."],
            "generalExceptions": ["Death by suicide within the period stated in the Suicide Exclusion.",
                                  "Death resulting from the criminal act of the Insured.",
                                  "Death arising from war, invasion or nuclear risks.",
                                  "Death arising from a hazardous pursuit that was not disclosed.",
                                  "Any claim where the age of the Insured was misstated."],
            "claimsProcedure": "A Beneficiary notifies the Company through {{BROKER_NAME}}, and provides the death certificate, the identity document of the Insured and this policy.",
            "statutoryNotice": "The premium of {{PREMIUM}} attracts GST of {{GST}}, collected by the Company on behalf of the Government of India. "
                               "Under the Insurance Act, no risk is assumed until the premium has been received by the Company.",
            "intermediaryNotice": "This policy was placed through {{BROKER_NAME}}, an IRDAI-licensed insurance broker. The premium is paid to the Company directly; "
                                  "the Company pays the broker's remuneration.",
        }
    clauses = [
        {"key": "territorial", "title": "Geographical Area", "ruleIds": [], "triggeredBy": "applies to every policy",
         "body": "This policy applies within the Republic of India."},
        {"key": "deductible", "title": "Compulsory Deductible", "ruleIds": ["MP-EXC-01"], "triggeredBy": "applies to every own-damage claim",
         "body": "Each claim for loss of or damage to the Vehicle bears the compulsory deductible of {{COMPULSORY_DEDUCTIBLE}}."},
    ]
    if "zero_dep" in ex:
        clauses.append({"key": "zero_dep", "title": "Zero Depreciation", "ruleIds": ["MP-EXT-01", "MP-EXC-02"], "triggeredBy": "zero depreciation add-on in force",
                        "body": "On a partial loss the Company pays for parts replaced without deduction for depreciation."})
    else:
        clauses.append({"key": "depreciation", "title": "Depreciation on Parts", "ruleIds": ["MP-EXC-02"], "triggeredBy": "no zero depreciation add-on",
                        "body": "On a partial loss, parts replaced are paid less depreciation at the rates of the IRDAI schedule; labour is paid in full."})
    if "engine_protect" in ex:
        clauses.append({"key": "engine_protect", "title": "Engine Protection", "ruleIds": ["MP-EXT-02"], "triggeredBy": "engine protection add-on in force",
                        "body": "The cover is extended to damage to the engine caused by water ingress or leakage of lubricating oil."})
    if "rsa" in ex:
        clauses.append({"key": "rsa", "title": "Roadside Assistance", "ruleIds": ["MP-EXT-03"], "triggeredBy": "roadside assistance add-on in force",
                        "body": "Towing, on-site minor repairs, battery jump-start and flat-tyre help are available round the clock."})
    if "consumables" in ex:
        clauses.append({"key": "consumables", "title": "Consumables", "ruleIds": ["MP-EXT-04"], "triggeredBy": "consumables add-on in force",
                        "body": "Engine oil, nuts, bolts, washers and other consumables used in an admitted repair are paid."})
    if "return_to_invoice" in ex:
        clauses.append({"key": "return_to_invoice", "title": "Return to Invoice", "ruleIds": ["MP-EXT-05"], "triggeredBy": "return to invoice add-on in force",
                        "body": "On a total loss or theft, the Company pays the difference between the IDV and the invoice value of the Vehicle."})
    if policy.get("antiTheft"):
        clauses.append({"key": "anti_theft", "title": "Anti-Theft Device", "ruleIds": ["MP-LOAD-01"], "triggeredBy": "anti-theft discount given",
                        "body": "The anti-theft discount is given on condition that the ARAI-approved device is fitted and kept in working order."})
    ctype = policy.get("coverType")
    cover = {"comprehensive": "loss of or damage to the Vehicle (own damage), the Insured's liability to third parties, and compulsory personal accident cover for the owner-driver",
             "own_damage": "loss of or damage to the Vehicle (own damage) only; liability to third parties is covered by the Insured's separate third-party policy",
             "third_party": "the Insured's liability to third parties, and compulsory personal accident cover for the owner-driver"}.get(ctype, "the Insured's liability to third parties")
    tp = ctype in ("comprehensive", "third_party")
    od = ctype in ("comprehensive", "own_damage")
    return {
        "preamble": "ACMA Insurance (the Company), having received the premium from {{INSURED_NAME}} (the Insured), agrees to indemnify the Insured in respect "
                    "of {{REGISTRATION}} (the Vehicle) during the period {{PERIOD_FROM}} to {{PERIOD_TO}}, subject to the terms, exceptions and conditions of this policy.",
        "coverDescription": f"This policy covers {cover}." + (" The Insured Declared Value (IDV) of the Vehicle is {{IDV}}." if od else "")
                            + ("\n\nLiability for death or bodily injury to third parties is unlimited, as the Motor Vehicles Act requires; the third-party property damage limit is {{LIMIT_TPP}}. "
                               "Compulsory personal accident cover for the owner-driver is {{LIMIT_CPA}}." if tp else ""),
        "clauses": clauses,
        "conditionsPrecedent": ["The Insured has disclosed fully and truthfully every material fact.",
                                "The Insured notifies the Company of any material change during the period of insurance.",
                                "A claim is notified to the Company promptly, and no liability is admitted without the Company's consent.",
                                "The Insured takes reasonable care of the Vehicle and co-operates with the Company and its surveyor."],
        "generalExceptions": ["Wear and tear, depreciation (save as the policy provides), and mechanical or electrical breakdown.",
                              "Use of the Vehicle outside the limitations as to use.",
                              "Driving without a valid driving licence, or under the influence of intoxicating liquor or drugs.",
                              "War, invasion, nuclear risks and consequential loss.",
                              "Loss or damage outside the geographical area."],
        "claimsProcedure": "A claim is notified to the Company or through {{BROKER_NAME}}. The Insured provides the FIR or police report where required, photographs of the damage "
                           "and the driving licence; the Company appoints an IRDAI-licensed surveyor. A theft claim also needs the final police report and both sets of keys.",
        "statutoryNotice": "The premium of {{PREMIUM}} (own damage {{OD_PREMIUM}}, third party {{TP_PREMIUM}}, personal accident {{CPA_PREMIUM}}) attracts GST of {{GST}}, "
                           "collected by the Company on behalf of the Government of India. Under the Insurance Act, no risk is assumed until the premium has been received by the Company.",
        "intermediaryNotice": "This policy was placed through {{BROKER_NAME}}, an IRDAI-licensed insurance broker. The premium is paid to the Company directly; the Company pays the broker's remuneration.",
    }


def static_certificate(policy: Rec) -> Rec:
    vt = (policy.get("vehicle") or {}).get("vehicleType")
    use = ("The carriage of goods for the Insured's business, in accordance with the operating permit." if vt == "commercial"
           else "The carriage of fare-paying passengers in accordance with the public service licence." if vt == "psv"
           else "Social, domestic and pleasure purposes, and the Insured's own business. Not for hire or reward, racing, pace-making, speed testing or use in the motor trade.")
    return {
        "personsEntitledToDrive": "Any person who is driving on the Insured's order or with the Insured's permission, provided that the person driving holds a licence to drive "
                                  "the vehicle or has held and is not disqualified from holding or obtaining such a licence.",
        "limitationsAsToUse": use,
        "certificationStatement": "I/We hereby certify that the policy to which this certificate relates, as well as this certificate, is issued in accordance with the provisions of the Motor Vehicles Act on compulsory insurance.",
        "validityNote": "This certificate is valid only for the period stated and ceases to be effective if the policy is cancelled.",
        "dmvicNote": "The policy details are reported to the Insurance Information Bureau and the VAHAN register, and may be verified against the reference shown.",
        "fraudWarning": "Altering or forging a certificate of insurance is an offence.",
    }


# ---------------------------------------------------------------------------
# Asking the model
# ---------------------------------------------------------------------------

def policy_data_for_model(policy: Rec) -> Rec:
    """What the model is told about the policy. No identity numbers: the tokens carry those."""
    product = product_of(policy)
    b = policy["breakdown"]
    if product == LIFE:
        return {"product": "LIFE", "plan": (policy.get("life") or {}).get("planType"), "riders": policy.get("extrasKeys") or [],
                "loaded": bool(b.get("loadings")), "levies": b.get("levies") or [], "beneficiaryCount": len((policy.get("life") or {}).get("beneficiaries") or []),
                "frequency": (policy.get("life") or {}).get("premiumFrequency")}
    v = policy.get("vehicle") or {}
    return {"product": "MOTOR_PRIVATE", "vehicleType": v.get("vehicleType"), "vehicleClass": vehicle_type_label(v.get("vehicleType")),
            "coverType": policy.get("coverType"), "extras": policy.get("extrasKeys") or [], "antiTheftDevice": bool(policy.get("antiTheft")),
            "financierInterest": bool(v.get("financierInterest")), "youngDriver": bool(policy.get("youngDriver")), "bodyType": v.get("bodyType")}


async def generate(case: Rec, policy: Rec) -> Rec:
    """-> {wording, certificate, wordingSource, rationale, rationaleStatus, recordId, model, note}. Never raises: a refused or failed
    answer becomes the static wording, labelled."""
    product = product_of(policy)
    permitted = LIFE_TOKENS if product == LIFE else MOTOR_TOKENS
    data = policy_data_for_model(policy)
    opt = {k: policy.get(k) for k in ("optionName", "coverType", "sumInsured", "limits", "excesses", "extrasKeys")} | {"totalPayable": policy["breakdown"]["totalPayable"]}
    rule_nums, _ = await _rule_numbers(product)
    allowed = rule_nums | collect_numbers(data, opt)
    suffix = "_life" if product == LIFE else ""

    def validate_policy(d: Rec, pack_ids: list[str]) -> None:
        check_no_figures(d, permitted, allowed=allowed)
        validate_rationale(d["rationale"], valid_rule_ids=set(pack_ids), allowed_numbers=allowed, rules_required=True, allow_derived=True)
        for c in d["clauses"]:
            bad = [i for i in c["ruleIds"] if i not in pack_ids]
            if bad:
                raise RationaleError(f"clause {c['key']} cites unknown rule id(s) {bad}")

    def validate_cert(d: Rec, pack_ids: list[str]) -> None:
        check_no_figures(d, permitted, fields=CERT_FIELDS, with_lists=False, allowed=allowed)
        validate_rationale(d["rationale"], valid_rule_ids=set(pack_ids), allowed_numbers=allowed, rules_required=False, allow_derived=True)

    facts = {"product": product, "businessType": case.get("businessType")}

    async def call(prompt: str, validator: Any, tokens: int) -> Any:
        # The prompt text names the tokens ({{SUM_INSURED}}); the renderer would treat them as variables, so each is supplied as itself.
        passthrough = {t: "{{" + t + "}}" for t in MOTOR_TOKENS | LIFE_TOKENS}
        return await run_prompt(prompt, variables={**passthrough, "policyData": data, "selectedOption": opt}, entity_type="policy", entity_id=policy["id"],
                                case_facts=facts, input_summary={"policy": policy["id"], "product": product}, validator=validator, min_output_tokens=tokens)

    import asyncio
    jobs = [call("policy_wording" + suffix, validate_policy, 16384)]
    if product != LIFE:
        jobs.append(call("certificate_wording", validate_cert, 4096))
    results = await asyncio.gather(*jobs, return_exceptions=True)

    out: Rec = {"wording": static_wording(policy), "certificate": static_certificate(policy), "wordingSource": "fallback", "rationale": [],
                "rationaleStatus": "n/a", "recordId": None, "model": None, "note": None, "allowedNumbers": allowed}
    pol = results[0]
    if isinstance(pol, BaseException):
        log.warning("policy wording: %s: %s", type(pol).__name__, pol)
        out["note"] = "The AI could not draft the wording, so the standard wording is used."
    elif pol.rationale_status == "unverified":
        out["note"] = "The AI's wording could not be verified (it carried a figure or an unsupported rule), so the standard wording is used."
    else:
        keys = ("preamble", "coverDescription", "clauses", "conditionsPrecedent", "generalExceptions", "claimsProcedure", "statutoryNotice",
                "intermediaryNotice", "omittedForLackOfRule")
        out["wording"] = {k: pol.data[k] for k in keys}
        out.update(wordingSource="vertex", rationale=pol.data["rationale"], rationaleStatus=pol.rationale_status, recordId=pol.record_id, model=pol.model)
    if len(results) > 1 and not isinstance(results[1], BaseException) and results[1].rationale_status != "unverified":
        c = results[1].data
        out["certificate"] = {k: c[k] for k in CERT_FIELDS}
        out["rationale"] = [*out["rationale"], *c["rationale"]]
    return out


__all__ = ["AiUnavailable", "check_edit", "check_no_figures", "fill", "fill_wording", "generate", "kes", "static_certificate", "static_wording", "token_values"]

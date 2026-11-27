"""AI beside a claim (docs/10 prompts 7, 16, 18). None of it sets money or decides the claim.

  * `read_document`   reads one claim document (police abstract, quotation, photos, licence) into fields, noting any discrepancy with the
                      intimation. Fallback: the document is listed as "not read", labelled.
  * `validity`        the claims officer's analysis: in force, covered, excess, documents, inconsistencies, a recommendation that is never a
                      decision. Fallback: the code's own checks, labelled.
  * `settlement_check` re-derives the settlement from the rule book without seeing the engine's figure; the portal compares the two in
                      code (`reconcile`). The plain-language explanation is shown to the insured only if every number in it is one the
                      engine produced; otherwise a static sentence built from the engine's figures is used, labelled.
"""

from __future__ import annotations

import logging
from typing import Any

from app.ai.gemini import AiUnavailable, run_prompt
from app.ai.validators import RationaleError, collect_numbers, validate_rationale
from app.services import document_service
from app.money import inr

log = logging.getLogger("apa.claims_ai")
Rec = dict[str, Any]

DOC_CATEGORY = {"police_abstract": "police_abstract", "repair_quotation": "repair_quotation", "damage_photos": "damage_photo",
                "driving_licence": "driving_licence", "keys": "damage_photo", "anti_theft_status_report": "repair_quotation"}


def _policy_data(policy: Rec) -> Rec:
    v = policy.get("vehicle") or {}
    return {"policyId": policy.get("id"), "status": policy.get("status"), "coverType": policy.get("coverType"), "sumInsured": policy.get("sumInsured"),
            "periodFrom": policy.get("periodFrom"), "periodTo": policy.get("periodTo"), "extensions": policy.get("extrasKeys") or [],
            "antiTheftDevice": bool(policy.get("antiTheft")), "zeroDepreciation": "zero_dep" in (policy.get("extrasKeys") or []), "idv": policy.get("sumInsured"),"premiumPaid": policy.get("status") == "active",
            "vehicle": {k: v.get(k) for k in ("registrationNo", "make", "model", "yearOfManufacture")}, "premiumPaidAt": policy.get("activatedAt")}


def _claim_data(claim: Rec) -> Rec:
    return {k: claim.get(k) for k in ("id", "claimType", "incidentDate", "incidentTime", "incidentLocation", "description", "estimatedLoss")}


async def read_document(doc: Rec, claim: Rec, policy: Rec) -> Rec:
    key = doc.get("checklistKey") or "other"
    parts, _ = await document_service.gemini_input(doc)
    ctx = {"policyId": policy.get("id"), "vehicle": (policy.get("vehicle") or {}).get("registrationNo"), "incidentDate": claim.get("incidentDate"),
           "incidentLocation": claim.get("incidentLocation")}
    r = await run_prompt("extract_claim_document", variables={"documentCategory": DOC_CATEGORY.get(key, "damage_photo"), "claimContext": ctx}, parts=parts,
                         entity_type="document", entity_id=doc["id"], input_summary={"documentId": doc["id"], "claimId": claim["id"], "category": key}, min_output_tokens=8192,
                         summarise_result=lambda d: {"fields": len(d["fields"]), "discrepancies": len(d["discrepancies"])})
    d = r.data
    fields = [{"path": f["path"], "value": f["value"], "confidence": f["confidence"]} for f in d["fields"] if f.get("value") not in (None, "")]
    return {"documentId": doc["id"], "key": key, "filename": doc["originalFilename"], "source": "vertex", "fields": fields[:40],
            "discrepancies": d["discrepancies"], "legibility": d["overallLegibility"], "issue": d.get("documentIssue"),
            "categoryMismatch": d.get("categoryMismatch"), "recordId": r.record_id, "model": r.model}


def quotation_total(readings: list[Rec]) -> int | None:
    for rd in readings:
        if rd.get("key") != "repair_quotation":
            continue
        for f in rd.get("fields", []):
            if f["path"].split(".")[-1] in ("total", "grandTotal", "totalAmount"):
                try:
                    v = int(round(float(str(f["value"]).replace(",", "").replace("KES", "").replace("₹", "").replace("Rs.", "").replace("INR", "").strip())))
                    if v > 0:
                        return v
                except ValueError:
                    continue
    return None


def static_validity(claim: Rec, checklist: list[Rec], excess: int) -> Rec:
    pv = claim.get("policyValidation") or {}
    missing = [c["key"] for c in checklist if c.get("required") and c.get("status") != "present"]
    ok = pv.get("policyActive") and pv.get("incidentInPeriod") and pv.get("coverIncludesClaimType")
    rec = "request_information" if missing else ("appears_payable" if ok else "grounds_to_decline")
    return {"source": "fallback", "recommendation": rec,
            "overallAssessment": ("The policy checks pass and every required document is on file." if ok and not missing else
                                  "Documents are missing: " + ", ".join(missing) + "." if missing else
                                  "One or more policy checks failed: see the policy validation card."),
            "recommendationReasoning": "Worked out from the portal's own checks (MP-CLM-01, MP-CLM-05); the AI analysis was unavailable.",
            "checks": [{"label": c["label"], "ok": c["ok"], "detail": c["detail"], "ruleIds": [c["ruleId"]]} for c in pv.get("checks", [])],
            "excessEstimate": excess, "inconsistencies": [], "points": [], "rationale": [], "rationaleStatus": "unverified"}


async def validity(claim: Rec, policy: Rec, readings: list[Rec], checklist: list[Rec], excess: int, rule_ids: set[str]) -> Rec:
    def validator(data: Rec, pack_ids: list[str]) -> None:
        allowed = collect_numbers(_claim_data(claim), _policy_data(policy), readings, data.get("excess", {}))
        validate_rationale(data["rationale"], valid_rule_ids=set(pack_ids), allowed_numbers=allowed, rules_required=True, allow_derived=True)

    try:
        r = await run_prompt("claim_validity", variables={"claimData": _claim_data(claim), "policyData": _policy_data(policy),
                                                          "extractedDocuments": [{k: rd.get(k) for k in ("key", "fields", "discrepancies", "legibility")} for rd in readings]},
                             entity_type="claim", entity_id=claim["id"], case_facts={"product": "MOTOR_PRIVATE", "claimType": claim["claimType"]},
                             input_summary={"claimId": claim["id"], "documents": len(readings)}, validator=validator, min_output_tokens=16384,
                             summarise_result=lambda d: {"recommendation": d["recommendation"]})
    except AiUnavailable as e:
        out = static_validity(claim, checklist, excess)
        out["error"] = e.message
        return out
    d = r.data
    checks = [{"label": "Policy in force on the incident date", "ok": d["policyInForce"]["result"], "detail": d["policyInForce"]["working"], "ruleIds": d["policyInForce"]["ruleIds"]},
              {"label": "Claim type covered", "ok": d["claimTypeCovered"]["result"], "detail": d["claimTypeCovered"]["working"], "ruleIds": d["claimTypeCovered"]["ruleIds"]},
              {"label": "Driver authorised", "ok": d["driverAuthorised"]["result"], "detail": d["driverAuthorised"]["working"], "ruleIds": []},
              {"label": "Within the limits", "ok": d["withinLimits"]["result"], "detail": d["withinLimits"]["working"], "ruleIds": d["withinLimits"]["ruleIds"]},
              {"label": "Mandatory documents", "ok": d["documentsComplete"]["result"],
               "detail": "All on file." if d["documentsComplete"]["result"] else "Missing: " + ", ".join(d["documentsComplete"]["missing"]),
               "ruleIds": d["documentsComplete"]["ruleIds"]}]
    return {"source": "vertex", "recommendation": d["recommendation"], "overallAssessment": d["overallAssessment"],
            "recommendationReasoning": d["recommendationReasoning"], "checks": checks, "excessEstimate": d["excess"]["totalExcess"],
            "excessComponents": d["excess"]["components"], "inconsistencies": d["inconsistencies"], "points": d["pointsForTheClaimsOfficer"],
            "limitations": d["limitations"], "exceptionsEngaged": d["exceptionsEngaged"], "rationale": d["rationale"], "rationaleStatus": r.rationale_status,
            "recordId": r.record_id, "model": r.model}


LINES = (("assessedAmount", "Assessed amount"), ("totalExcess", "Excess"), ("salvage", "Salvage"), ("netPayable", "Net payable"))


def reconcile(derivation: Rec, engine: Rec) -> Rec:
    """The model's independent figures against the engine's, to the shilling. Done in code so the model cannot wave its answer through."""
    eng = {"assessedAmount": engine["assessedAmount"], "totalExcess": engine["excess"], "salvage": engine["salvage"], "netPayable": engine["netPayable"]}
    lines = []
    for k, label in LINES:
        m = derivation.get(k)
        mv = int(round(float(m))) if isinstance(m, (int, float)) else None
        lines.append({"line": k, "label": label, "model": mv, "engine": eng[k], "difference": None if mv is None else mv - eng[k], "agreed": mv == eng[k]})
    bad = [ln for ln in lines if not ln["agreed"]]
    return {"status": "agreed" if not bad else "differs", "lines": lines,
            "summary": f"All four lines agree. Net payable {inr(engine['netPayable'])}." if not bad else
            f"{len(bad)} line{'s' if len(bad) != 1 else ''} differ: " + ", ".join(b["label"].lower() for b in bad) + ". The engine's figure stands; review before approving."}


def static_plain(engine: Rec) -> str:
    parts = [f"The assessor valued the loss at {inr(engine['assessedAmount'])}."]
    if engine["excess"]:
        parts.append(f"Your policy's excess of {inr(engine['excess'])} is deducted.")
    else:
        parts.append("No excess applies.")
    if engine["salvage"]:
        parts.append(f"Salvage of {inr(engine['salvage'])} that you keep is deducted.")
    if engine.get("capped"):
        parts.append(f"The payment is limited to the {engine['capLabel']} of {inr(engine['cap'])}.")
    parts.append(f"You receive {inr(engine['netPayable'])}.")
    return " ".join(parts)


async def settlement_check(claim: Rec, policy: Rec, assessment: Rec, engine: Rec) -> Rec:
    eng_nums = collect_numbers({k: engine.get(k) for k in ("assessedAmount", "excess", "salvage", "netPayable", "cap", "authorityLimit")},
                               [c.get("calculated") for c in engine["excessComponents"]], [c.get("applied") for c in engine["excessComponents"]])

    def validator(data: Rec, pack_ids: list[str]) -> None:
        allowed = collect_numbers(_claim_data(claim), _policy_data(policy), assessment, data.get("derivation", {}))
        validate_rationale(data["rationale"], valid_rule_ids=set(pack_ids), allowed_numbers=allowed, rules_required=True, allow_derived=True)

    try:
        r = await run_prompt("claim_settlement_rationale", variables={"claimData": _claim_data(claim), "policyData": _policy_data(policy),
                                                                      "assessment": {k: assessment.get(k) for k in ("assessorName", "assessedAmount", "notes", "quotationAmount", "salvage")}},
                             entity_type="claim", entity_id=claim["id"], case_facts={"product": "MOTOR_PRIVATE", "claimType": claim["claimType"]},
                             input_summary={"claimId": claim["id"], "assessed": assessment.get("assessedAmount")}, validator=validator, min_output_tokens=12288,
                             summarise_result=lambda d: {"net": d["derivation"]["netPayable"]})
    except AiUnavailable as e:
        return {"status": "unavailable", "summary": f"The independent check could not run ({e.message}). The engine's figures stand.",
                "plainLanguage": static_plain(engine), "plainSource": "static", "lines": []}
    rec = reconcile(r.data["derivation"], engine)
    plain = r.data.get("plainLanguageExplanation") or ""
    try:
        validate_rationale([{"step": 1, "ruleIds": ["MP-CLM-02"], "inputs": {}, "working": plain}], valid_rule_ids={"MP-CLM-02"},
                           allowed_numbers=eng_nums, rules_required=False)
        plain_ok = rec["status"] == "agreed" and bool(plain.strip())
    except RationaleError:
        plain_ok = False
    status = "verified" if rec["status"] == "agreed" and r.rationale_status != "unverified" else ("differs" if rec["status"] == "differs" else "unverified")
    return {"status": status, "summary": rec["summary"], "lines": rec["lines"], "derivation": r.data["derivation"], "rationale": r.data["rationale"],
            "queries": r.data.get("queriesForTheOfficer", []), "warnings": r.data.get("warnings", []), "rationaleStatus": r.rationale_status,
            "recordId": r.record_id, "model": r.model, "plainLanguage": plain if plain_ok else static_plain(engine), "plainSource": "vertex" if plain_ok else "static"}

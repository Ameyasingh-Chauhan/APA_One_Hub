"""Life insurance alongside Motor: product choice, new vs renewal, checklists, extraction field map, rules."""

from __future__ import annotations

from tests.conftest import LIFE_NEW, MOTOR_NEW  # noqa: F401

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.ai import extraction as ex
from app.ai import field_sets as fs
from app.ai import prompt_loader as pl
from app.services import case_service, validation_service

Headers = dict[str, str]


def _cfg() -> dict:
    from app.store.default_config import DEFAULT_CONFIG
    return DEFAULT_CONFIG


def test_products_catalogue_lists_documents_for_each_product(client: TestClient, broker: Headers) -> None:
    items = client.get("/api/products", headers=broker).json()["data"]
    by = {p["id"]: p for p in items}
    assert set(by) == {"MOTOR_PRIVATE", "LIFE"} and by["LIFE"]["label"] == "Life" and by["MOTOR_PRIVATE"]["label"] == "Motor"
    life_new = {d["key"] for d in by["LIFE"]["documents"]["new_business"]}
    assert {"kyc_id", "address_proof", "birth_certificate", "income_proof", "life_proposal_form", "medical_report"} <= life_new
    life_req = {d["key"] for d in by["LIFE"]["documents"]["new_business"] if d["required"]}
    assert life_req == {"kyc_id", "address_proof", "birth_certificate", "income_proof"}
    motor_req = {d["key"] for d in by["MOTOR_PRIVATE"]["documents"]["new_business"] if d["required"]}
    assert motor_req == {"logbook", "kyc_id", "driving_licence", "address_proof"}
    types = {t["id"]: t for t in by["MOTOR_PRIVATE"]["vehicleTypes"]}
    assert set(types) == {"two_wheeler", "three_wheeler", "four_wheeler", "commercial", "psv"}
    assert "commercial_permit" not in {d["key"] for d in types["four_wheeler"]["documents"]}
    assert next(d for d in types["commercial"]["documents"] if d["key"] == "commercial_permit")["required"]
    assert "purchase_bill" in {d["key"] for d in types["two_wheeler"]["documents"] if not d["required"]}
    assert "logbook" not in life_new
    assert "logbook" in {d["key"] for d in by["MOTOR_PRIVATE"]["documents"]["new_business"]}


def test_life_case_gets_the_life_checklist(client: TestClient, broker: Headers) -> None:
    r = client.post("/api/cases", json={"product": "LIFE", "businessType": "new_business", "customerId": "CUS-1001", **LIFE_NEW}, headers=broker).json()
    assert r["ok"], r
    case = r["data"]
    assert case["product"] == "LIFE"
    keys = {c["key"] for c in case["checklist"]}
    assert "life_proposal_form" in keys and "logbook" not in keys
    medical = next(c for c in case["checklist"] if c["key"] == "medical_report")
    # the plan and the sum assured are declared up front now, so the medical report's condition is decidable at once (₹30 lakh: not needed)
    assert medical["status"] == "not_applicable" and "sum assured" in medical["note"]
    assert {c["key"] for c in case["checklist"] if c["required"]} == {"kyc_id", "address_proof", "birth_certificate", "income_proof"}
    big = client.post("/api/cases", json={"product": "LIFE", "businessType": "new_business", "customerId": "CUS-1001",
                                          "life": {"planType": "whole_life", "sumAssured": 8000000}}, headers=broker).json()["data"]
    assert next(c for c in big["checklist"] if c["key"] == "medical_report")["required"] is True
    bad = client.post("/api/cases", json={"product": "LIFE", "businessType": "new_business", "customerId": "CUS-1001"}, headers=broker)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "PLAN_REQUIRED"
    bad = client.post("/api/cases", json={"businessType": "new_business", "customerId": "CUS-1001",
                                          "vehicle": {"vehicleType": "spaceship"}, "requestedCover": {"type": "comprehensive", "sumInsured": 900000}}, headers=broker)
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "VEHICLE_TYPE_REQUIRED"
    psv = client.post("/api/cases", json={"businessType": "new_business", "customerId": "CUS-1001", "vehicle": {"vehicleType": "psv"},
                                          "requestedCover": {"type": "comprehensive", "sumInsured": 3200000}}, headers=broker).json()["data"]
    permit = next(c for c in psv["checklist"] if c["key"] == "commercial_permit")
    assert permit["required"] and permit["status"] == "missing"
    assert psv["requestedCover"]["periodTo"] > psv["requestedCover"]["periodFrom"] and psv["vehicle"]["estimatedValue"] == 3200000


def test_unknown_product_is_refused(client: TestClient, broker: Headers) -> None:
    r = client.post("/api/cases", json={"product": "PET", "businessType": "new_business", "customerId": "CUS-1001"}, headers=broker)
    assert r.status_code == 422


def test_renewal_lists_policies_of_that_product_only(client: TestClient, broker: Headers) -> None:
    life = client.get("/api/renewals?product=LIFE", headers=broker).json()["data"]
    motor = client.get("/api/renewals?product=MOTOR_PRIVATE", headers=broker).json()["data"]
    assert life and motor
    assert all(r["product"] == "LIFE" for r in life) and all(r["product"] == "MOTOR_PRIVATE" for r in motor)
    assert any(r["expired"] for r in life), "a lapsed life policy can be reinstated"
    assert [r["daysToExpiry"] for r in life] == sorted(r["daysToExpiry"] for r in life)


def test_customer_only_sees_own_renewals(client: TestClient, customer: Headers) -> None:
    rows = client.get("/api/renewals?product=LIFE", headers=customer).json()["data"]
    assert rows and all(r["customerId"] == "CUS-1001" for r in rows)


def test_renewal_case_starts_from_the_expiring_policy(client: TestClient, broker: Headers) -> None:
    pol = next(r for r in client.get("/api/renewals?product=LIFE", headers=broker).json()["data"] if r["customerId"] == "CUS-1001")
    r = client.post("/api/cases", json={"product": "LIFE", "businessType": "renewal", "renewalOfPolicyId": pol["policyId"]},
                    headers=broker).json()
    assert r["ok"], r
    c = r["data"]
    assert c["customerId"] == "CUS-1001" and c["renewalOfPolicyId"] == pol["policyId"]
    assert c["life"]["planType"] == "education" and "life_renewal_form" in {i["key"] for i in c["checklist"]}
    # renewal needs a policy, and the policy must be of the same product
    bad = client.post("/api/cases", json={"product": "LIFE", "businessType": "renewal", "customerId": "CUS-1001"}, headers=broker)
    assert bad.status_code == 422
    mp = client.get("/api/renewals?product=MOTOR_PRIVATE", headers=broker).json()["data"][0]
    mismatch = client.post("/api/cases", json={"product": "LIFE", "businessType": "renewal", "renewalOfPolicyId": mp["policyId"]},
                           headers=broker)
    assert mismatch.status_code == 422


def test_motor_flow_is_unchanged(client: TestClient, broker: Headers) -> None:
    c = client.post("/api/cases", json={"businessType": "new_business", "customerId": "CUS-1001", **MOTOR_NEW}, headers=broker).json()["data"]
    assert c["product"] == "MOTOR_PRIVATE" and "logbook" in {i["key"] for i in c["checklist"]}


def test_life_categories_and_prompts_are_wired() -> None:
    for cat in ("life_proposal_form", "life_renewal_form", "medical_report", "beneficiary_form", "bank_mandate"):
        assert cat in ex.KNOWN_CATEGORIES
    assert fs.EXTRACTOR["life_proposal_form"] == "extract_life_proposal" == fs.EXTRACTOR["life_renewal_form"]
    assert fs.EXTRACTOR["medical_report"] == "extract_medical_report"
    for pid in ("classify_document_life", "extract_life_proposal", "extract_medical_report"):
        assert pl.load(pid).meta["product"] == "LIFE"
    r = pl.load("classify_document_life").render(filename="x.pdf", businessType="renewal")
    assert "Motor Private" not in r.system and "Life" in r.system and "medical_report" in r.user


def test_filename_fallback_respects_the_product() -> None:
    assert ex.classify_fallback("medical_report_ameya.pdf", "LIFE")["category"] == "medical_report"
    assert ex.classify_fallback("life_proposal.pdf", "LIFE")["category"] == "life_proposal_form"
    assert ex.classify_fallback("proposal.pdf", "MOTOR_PRIVATE")["category"] == "proposal_form"
    assert ex.classify_fallback("logbook.pdf", "LIFE")["category"] != "logbook"


def test_life_proposal_fields_map_to_canonical_paths() -> None:
    d, _ = fs.resolve_def("life_proposal_form", "plan.sumAssured")
    assert d.path == "life.sumAssured" and d.kind == "money" and d.group == "plan"
    d, _ = fs.resolve_def("life_proposal_form", "beneficiaries.1.share")
    assert d.path == "beneficiaries.1.share" and d.kind == "int" and d.group == "beneficiaries"
    d, _ = fs.resolve_def("life_proposal_form", "beneficiaries.2.fullName")      # uncatalogued: falls through generically
    assert "Beneficiary 3" in d.label
    d, _ = fs.resolve_def("medical_report", "exam.heightCm")
    assert d.path == "medical.heightCm" and d.group == "medical"
    assert fs.required_paths("LIFE", "new_business")[0] == "insured.fullName"
    assert "life.sumAssured" in fs.required_paths("LIFE") and "vehicle.chassisNo" not in fs.required_paths("LIFE")
    assert "vehicle.chassisNo" in fs.required_paths("MOTOR_PRIVATE")


def test_life_height_weight_are_cross_checked_against_the_medical_report() -> None:
    assert "medical.heightCm" in fs.CROSS_FIELDS["heightCm"] and fs.AUTHORITY["heightCm"] == ["medical_report"]
    assert fs.classify_difference("dateOfBirth", "1991-04-18", "18/04/1991") == "formatting"
    assert fs.classify_difference("heightCm", "178", "187") == "substantive"


def _f(path: str, value, conf: float = 0.95, kind: str = "str") -> dict:
    return {"path": path, "value": value, "confidence": conf, "kind": kind}


def _life_case(biz: str = "new_business") -> dict:
    return {"product": "LIFE", "businessType": biz, "life": {}, "requestedCover": {}, "checklist": [
        {"key": "life_proposal_form", "required": True, "status": "present"}]}


def _evaluate(fields: list[dict], case: dict | None = None) -> dict:
    case = case or _life_case()
    checklist = case_service.compute_checklist(_cfg(), case["businessType"], [], case)
    for c in checklist:
        if c["key"] == "life_proposal_form":
            c["status"] = "present"
    return validation_service.evaluate(case, checklist, fields, [], [], _cfg(), None, today=date(2026, 11, 13))


def _by(v: dict) -> dict:
    return {r["rule"]: r for r in v["businessRules"]}


def test_life_rules_pass_for_a_clean_proposal() -> None:
    v = _evaluate([
        _f("insured.dateOfBirth", "1991-04-18"), _f("life.sumAssured", 5000000), _f("life.termYears", 20),
        _f("beneficiaries.0.fullName", "Meera"), _f("beneficiaries.0.share", 70), _f("beneficiaries.1.share", 30),
        _f("declaration.signaturePresent", True), _f("insured.kraPin", "A003491291Z")])
    r = _by(v)
    assert r["entry_age"]["pass"] and r["sum_assured_present"]["pass"] and r["beneficiary_shares"]["pass"]
    assert r["declaration_signed"]["pass"] and "medical_referral" not in r
    assert "period_dates_valid" not in r and "rating_tables_applied" not in r        # motor rules do not leak in


def test_life_rules_catch_age_shares_signature_and_medical_referral() -> None:
    v = _evaluate([
        _f("insured.dateOfBirth", "1950-01-01"), _f("life.sumAssured", 5000000), _f("beneficiaries.0.fullName", "A"),
        _f("beneficiaries.0.share", 60), _f("beneficiaries.1.share", 30), _f("declaration.signaturePresent", False),
        _f("life.smoker", True), _f("life.existingConditions", "hypertension")])
    r = _by(v)
    assert r["entry_age"]["pass"] is False and "LF-UW-02" in r["entry_age"]["ruleIds"]
    assert r["beneficiary_shares"]["pass"] is False and "90%" in r["beneficiary_shares"]["detail"]
    assert r["declaration_signed"]["pass"] is False
    assert r["medical_referral"]["pass"] is False and r["medical_referral"]["severity"] == "warn"
    assert any("Entry age" in b for b in v["blockers"]) and not any("Medical" in b for b in v["blockers"])


def test_life_completeness_uses_life_required_fields() -> None:
    v = _evaluate([_f("insured.fullName", "Ameya")])
    assert "life.sumAssured" in v["mandatoryFieldsMissing"] and "vehicle.chassisNo" not in v["mandatoryFieldsMissing"]
    full = validation_service.overall_confidence([_f(p, "x", 0.9) for p in fs.required_paths("LIFE")], False, "LIFE", "new_business")
    assert full == pytest.approx(0.9, abs=0.01)


@pytest.mark.asyncio
async def test_reference_pack_only_cites_the_products_own_rules(client: TestClient) -> None:
    from app.ai.context import build_reference_pack
    life_pack, life_ids, _ = await build_reference_pack(["documentation", "underwriting"], {"product": "LIFE"})
    motor_pack, motor_ids, _ = await build_reference_pack(["documentation", "underwriting"], {})
    assert "LF-DOC-01" in life_ids and "MP-DOC-01" not in life_ids and "Product: Life" in life_pack
    assert "MP-DOC-01" in motor_ids and not any(i.startswith("LF-") for i in motor_ids) and "Motor Private" in motor_pack


def test_life_case_appears_in_the_list_with_its_subject(client: TestClient, admin: Headers) -> None:
    broker_h = {**admin, "X-Acting-As": "broker"}
    r = client.post("/api/cases", json={"product": "LIFE", "businessType": "new_business", "customerId": "CUS-1002", **LIFE_NEW},
                    headers=broker_h).json()
    assert r["ok"] and r["data"]["product"] == "LIFE"
    listed = client.get("/api/cases?pageSize=200", headers=broker_h).json()["data"]["items"]
    row = next(i for i in listed if i["id"] == r["data"]["id"])
    assert row["product"] == "LIFE" and row["subject"] == "Term life · ₹30,00,000"


def test_extraction_fills_the_life_case_header() -> None:
    fields = [_f("life.planType", "term"), _f("life.sumAssured", 5000000), _f("life.termYears", 20),
              _f("life.commencementDate", "2026-12-01"), _f("beneficiaries.0.fullName", "Meera"), _f("beneficiaries.0.share", 70),
              _f("beneficiaries.1.fullName", "Aarav"), _f("beneficiaries.1.share", 30)]
    patch = ex.case_patch({"product": "LIFE", "life": {}, "requestedCover": {}}, fields)
    assert patch["life"]["planType"] == "term" and patch["life"]["sumAssured"] == 5000000
    assert [b["share"] for b in patch["life"]["beneficiaries"]] == [70, 30]
    assert patch["requestedCover"]["type"] == "term" and patch["requestedCover"]["sumInsured"] == 5000000
    assert "vehicle" not in patch

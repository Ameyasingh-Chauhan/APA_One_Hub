"""Pure logic: field catalogue, rationale validators, state machine, validation rules, cross-check rules,
checklist and the prompt library. No network, no store."""

from __future__ import annotations

import pytest

from app.ai import extraction as ex
from app.ai import field_sets as fs
from app.ai import prompt_loader as pl
from app.ai.validators import RationaleError, validate_rationale
from app.services import case_service, case_state, validation_service
from app.store.default_config import DEFAULT_CONFIG as CFG


# --- field catalogue ----------------------------------------------------------------------------
@pytest.mark.parametrize("cross,a,b,expected", [
    ("registrationNumber", "KDJ 483S", "KDJ483S", "formatting"),
    ("chassisNumber", "NZE141-9108812", "NZE141-9108B12", "transcription"),
    ("kraPin", "A003491291Z", "AOO3491291Z", "transcription"),
    ("insuredName", "Chauhan Ameya", "Ameya Chauhan", "name_order"),
    ("insuredName", "AMEYA CHAUHAN", "Ameya Chauhan", "formatting"),
    ("sumInsured", "1250000", "980000", "substantive"),
    ("registrationNumber", "KDJ 483S", "KDM 483S", "substantive"),
    ("kraPin", "A003491291Z", None, "missing"),
    ("periodFrom", "2026-11-20", "20/11/2026", "formatting"),
])
def test_classify_difference(cross, a, b, expected):
    assert fs.classify_difference(cross, a, b) == expected


def test_coercion_never_invents():
    assert fs.coerce("1,250,000", "money") == 1250000
    assert fs.coerce("Rs. 1,38,400", "money") == 138400
    assert fs.coerce("₹1,38,400", "money") == 138400
    assert fs.coerce("04/12/2026", "date") == "2026-12-04"            # DD/MM, not MM/DD
    assert fs.coerce("true", "bool") is True and fs.coerce("maybe", "bool") == "maybe"
    assert fs.coerce("not a number", "int") == "not a number" and fs.coerce("  ", "str") is None


def test_generic_paths_get_their_owner_prefix_and_types():
    d, _ = fs.resolve_def("national_id", "dateOfIssue")
    assert (d.path, d.group, d.kind) == ("insured.dateOfIssue", "customer", "date")
    d, _ = fs.resolve_def("proposal_form", "drivers.1.age")
    assert d.kind == "int" and "Driver 2" in d.label
    d, special = fs.resolve_def("proposal_form", "vehicle.0.makeAndModel")
    assert special == "@makeModel"


def test_every_cross_field_has_authority_and_target():
    assert set(fs.CROSS_FIELDS) == set(fs.CROSS_CANON) == {*fs.AUTHORITY, "makeModel"} | set(fs.CROSS_FIELDS)
    assert all(fs.CROSS_CANON[k] in fs.CANON for k in fs.CROSS_FIELDS)


# --- rationale contract -------------------------------------------------------------------------
def _step(**kw):
    return {"step": 1, "claim": "c", "ruleIds": ["MP-DOC-01"], "inputs": {"si": "1250000"}, "working": "Rs. 12,50,000", **kw}


def test_rationale_accepts_a_traceable_step():
    validate_rationale([_step()], valid_rule_ids={"MP-DOC-01"}, allowed_numbers=set())


@pytest.mark.parametrize("bad,why", [
    ({"ruleIds": []}, "cites no rule"),
    ({"ruleIds": ["MP-NOPE-9"]}, "unknown rule id"),
    ({"working": "the premium is 58,078"}, "not in its inputs"),
])
def test_rationale_rejects(bad, why):
    with pytest.raises(RationaleError, match=why):
        validate_rationale([_step(**bad)], valid_rule_ids={"MP-DOC-01"}, allowed_numbers=set())


def test_rationale_allows_small_counts_and_pack_numbers():
    validate_rationale([_step(working="3 of the 4 documents; Rs. 20,00,000 threshold")],
                       valid_rule_ids={"MP-DOC-01"}, allowed_numbers={"2000000"})


# --- state machine ------------------------------------------------------------------------------
def test_state_machine_is_closed_and_consistent():
    for status, spec in case_state.STATES.items():
        assert all(n in case_state.STATES for n in spec["next"]), status
    assert case_state.can_move("submitted_to_broker", "extracting") and not case_state.can_move("draft", "policy_active")
    covered = {s for step in case_state.CUSTOMER_STEPS for s in step["statuses"]}
    assert {s for s in case_state.STATES if s not in ("withdrawn", "expired")} <= covered     # every live status maps to a customer step
    assert case_state.customer_step("ocr_review")["label"] == "Being reviewed by your broker"


def test_transition_rejects_an_illegal_move(client, broker, new_case):
    cid = new_case()
    from app.core import ApiError
    from app.store.json_store import get_store

    async def go():
        async with get_store().transaction(["cases"]) as tx:
            case_state.transition(tx, cid, "policy_active", actor_user_id="USR-001", actor_role="broker", event="x", label="x")
    with pytest.raises(ApiError) as e:
        client.portal.call(go)
    assert e.value.code == "INVALID_TRANSITION" and e.value.status == 409


# --- checklist ----------------------------------------------------------------------------------
def _doc(cat):
    return {"id": f"D-{cat}", "classifiedAs": cat}


def test_checklist_statuses():
    docs = [_doc("logbook"), _doc("national_id"), _doc("address_proof")]
    cl = {c["key"]: c for c in case_service.compute_checklist(CFG, "new_business", docs, {"vehicle": {"vehicleType": "four_wheeler"}, "requestedCover": {}})}
    assert cl["logbook"]["status"] == "present" and cl["kyc_id"]["status"] == "present" and cl["driving_licence"]["status"] == "missing"
    assert cl["valuation"]["status"] == "conditional"                  # sum insured not known yet
    assert cl["commercial_permit"]["status"] == "not_applicable"       # a private car needs no operating permit
    assert case_service.missing_required(list(cl.values())) == ["driving_licence"]
    # a commercial vehicle must also bring its permit; a KRA PIN certificate or a PAN card also counts as the KYC document
    docs = [_doc("logbook"), _doc("kra_pin"), _doc("driving_licence"), _doc("address_proof")]
    cl = {c["key"]: c for c in case_service.compute_checklist(CFG, "new_business", docs, {"vehicle": {"vehicleType": "commercial"}, "requestedCover": {}})}
    assert cl["kyc_id"]["status"] == "present" and cl["commercial_permit"]["required"]
    assert case_service.missing_required(list(cl.values())) == ["commercial_permit"]


def test_valuation_becomes_required_above_two_million():
    case = {"vehicle": {}, "requestedCover": {}}
    cl = {c["key"]: c for c in case_service.compute_checklist(CFG, "new_business", [], case, {"cover.sumInsured": 2_500_000})}
    assert cl["valuation"]["required"] and cl["valuation"]["status"] == "missing"
    cl = {c["key"]: c for c in case_service.compute_checklist(CFG, "new_business", [], case, {"cover.sumInsured": 1_250_000})}
    assert cl["valuation"]["status"] == "not_applicable"


# --- validation ---------------------------------------------------------------------------------
def _f(path, value, conf=0.99, **kw):
    d = fs.CANON.get(path)
    return {"path": path, "value": value, "confidence": conf, "group": d.group if d else "cover", "kind": "str", **kw}


GOOD = [_f("insured.fullName", "A B"), _f("insured.kraPin", "A003491291Z"), _f("vehicle.registrationNo", "KDJ 483S"),
        _f("vehicle.chassisNo", "X"), _f("vehicle.engineNo", "Y"), _f("vehicle.yearOfManufacture", 2018),
        _f("cover.type", "comprehensive"), _f("cover.periodFrom", "2027-01-10"), _f("cover.periodTo", "2028-01-09"),
        _f("cover.sumInsured", 1_250_000), _f("declaration.signaturePresent", True)]


def _evaluate(fields, checklist=None, mismatches=None):
    from datetime import date
    cl = checklist or [{"key": "proposal_form", "required": True, "status": "present"}]
    return validation_service.evaluate({"businessType": "new_business", "requestedCover": {}}, cl, fields, mismatches or [], [], CFG,
                                       {"run": True, "duplicateFound": False}, today=date(2026, 11, 13))


def test_clean_case_has_no_blockers():
    v = _evaluate(GOOD)
    assert v["blockers"] == [] and v["completeness"] == 1.0 and v["mandatoryFieldsMissing"] == []


def test_unsigned_declaration_and_bad_pin_block():
    fields = [f for f in GOOD if f["path"] != "insured.kraPin"] + [_f("insured.kraPin", "A00349129"), _f("declaration.signaturePresent", False)]
    v = _evaluate(fields, [{"key": "proposal_form", "required": True, "status": "present"}])
    assert any("KRA PIN" in b for b in v["blockers"]) and any("not signed" in b for b in v["blockers"])


def test_fare_paying_use_is_ineligible_under_mp_uw_03():
    v = _evaluate([*GOOD, _f("use.carriageOfFarePayingPassengers", True)])
    rule = next(r for r in v["businessRules"] if r["rule"] == "eligible_use")
    assert rule["pass"] is False and rule["ruleIds"] == ["MP-UW-03"] and v["blockers"]


def test_missing_required_documents_and_unresolved_mismatch():
    cl = [{"key": "kra_pin", "required": True, "status": "missing"}, {"key": "logbook", "required": True, "status": "present"}]
    v = _evaluate(GOOD, cl, [{"field": "vehicle.chassisNo", "resolved": False}])
    assert v["missingDocuments"] == ["kra_pin"] and v["documentCompleteness"] == 0.5
    assert next(r for r in v["businessRules"] if r["rule"] == "cross_document_match")["pass"] is False


def test_past_start_date_is_a_warning_not_a_blocker():
    fields = [f for f in GOOD if f["path"] != "cover.periodFrom"] + [_f("cover.periodFrom", "2026-11-01")]
    fields = [f for f in fields if f["path"] != "cover.periodTo"] + [_f("cover.periodTo", "2027-10-31")]
    v = _evaluate(fields)
    warn = next(r for r in v["businessRules"] if r["rule"] == "start_date_not_past")
    assert warn["severity"] == "warn" and not any("in the past" in b for b in v["blockers"])


def test_overall_confidence_weights_rating_drivers_and_counts_missing_as_zero():
    full = validation_service.overall_confidence([_f(p, "x", 1.0) for p in fs.REQUIRED_PATHS])
    assert full == 1.0
    missing_driver = validation_service.overall_confidence([_f(p, "x", 1.0) for p in fs.REQUIRED_PATHS if p != "cover.sumInsured"])
    missing_plain = validation_service.overall_confidence([_f(p, "x", 1.0) for p in fs.REQUIRED_PATHS if p != "vehicle.engineNo"])
    assert missing_driver < missing_plain < 1.0                         # a rating driver counts double
    assert validation_service.overall_confidence([_f(p, "x", 1.0) for p in fs.REQUIRED_PATHS if p != "cover.sumInsured"],
                                                 third_party=True) == 1.0


# --- cross-check rules path ---------------------------------------------------------------------
def _c(doc, typ, value, conf=0.95):
    return {"documentId": doc, "documentType": typ, "value": value, "confidence": conf, "verbatim": value}


def test_rules_cross_check_applies_authority_and_flags_transcription():
    cands = {"chassisNumber": [_c("L", "logbook", "NZE141-9108812", 0.98), _c("P", "proposal_form", "NZE141-9108B12", 0.92)],
             "registrationNumber": [_c("L", "logbook", "KDJ 483S"), _c("P", "proposal_form", "KDJ483S")],
             "sumInsured": [_c("P", "proposal_form", "1250000")]}
    res = ex.rules_cross_check(cands, [])
    by = {f["field"]: f for f in res["fields"]}
    assert by["chassisNumber"]["status"] == "transcription" and by["chassisNumber"]["requiresHumanConfirmation"]
    assert by["chassisNumber"]["resolvedFromType"] == "logbook"
    assert by["registrationNumber"]["status"] == "formatting" and not by["registrationNumber"]["requiresHumanConfirmation"]
    assert by["sumInsured"]["status"] == "missing"                       # one source: nothing to compare
    assert res["summary"]["needingConfirmation"] == 1


def test_substantive_conflict_is_a_blocker_and_never_auto_resolved():
    cands = {"sumInsured": [_c("V", "valuation", "980000"), _c("P", "proposal_form", "1250000")]}
    res = ex.rules_cross_check(cands, [])
    assert res["fields"][0]["status"] == "substantive" and res["blockers"]
    fields = ex.merge_fields([ex.DocExtraction("P", "proposal_form", "vertex", [
        {**_f("cover.sumInsured", 1250000, 0.98), "documentId": "P", "docType": "proposal_form", "verbatim": "", "box": None,
         "sourcePage": 1, "label": "Sum insured", "kind": "money"}])])
    ex.apply_cross_check(fields, res)
    assert fields[0]["value"] == 1250000 and fields[0]["needsConfirmation"]    # kept, flagged: the human decides


def test_only_discrepancies_go_to_the_model():
    import asyncio
    cands = {"chassisNumber": [_c("L", "logbook", "A1"), _c("P", "proposal_form", "A1")]}     # they agree
    res = asyncio.run(ex.cross_check(cands, {"id": "X", "businessType": "new_business"}, [], ["logbook", "proposal_form"]))
    assert res["source"] == "rules" and res["judged"] == [] and res["rationaleStatus"] == "n/a"     # no AI call was needed


def test_case_patch_maps_extraction_onto_the_case():
    fields = [_f("vehicle.registrationNo", "KDJ 483S"), _f("vehicle.make", "TOYOTA"), _f("cover.sumInsured", 1250000),
              _f("cover.type", "comprehensive"), _f("extraBenefits.zeroDepreciation", True), _f("extraBenefits.roadsideAssistance", True),
              _f("drivers.0.name", "A B"), _f("drivers.0.age", 35), _f("drivers.0.convictionsLastFiveYears", False)]
    patch = ex.case_patch({"vehicle": {"keep": 1}, "requestedCover": {}}, fields)
    assert patch["vehicle"]["registrationNo"] == "KDJ 483S" and patch["vehicle"]["estimatedValue"] == 1250000 and patch["vehicle"]["keep"] == 1
    assert patch["requestedCover"]["extras"] == ["rsa", "zero_dep"] and patch["requestedCover"]["sumInsured"] == 1250000
    assert patch["drivers"] == [{"name": "A B", "age": 35, "occupation": None, "licenceIssueDate": None, "licenceType": None,
                                 "convictionsLast5Years": False}]


# --- prompt library -----------------------------------------------------------------------------
def test_all_prompts_load_and_ids_match_files():
    ids = pl.all_prompt_ids()
    assert len(ids) == 27 and all(pl.load(i).id == i for i in ids)     # 20 motor + 7 life


def test_verifier_prompts_have_two_turns_and_others_one():
    two = {i for i in pl.all_prompt_ids() if len(pl.load(i).turns) == 2}
    assert two == {"premium_rationale", "claim_settlement_rationale"}


def test_render_inlines_preamble_and_rejects_missing_variables():
    r = pl.load("classify_document").render(filename="a.jpg", businessType="new_business")
    assert "Never invent" in r.system and "a.jpg" in r.user
    with pytest.raises(pl.PromptError, match="needs variable"):
        pl.load("classify_document").render(filename="a.jpg")


def test_extraction_schemas_exist_and_carry_the_flat_fields_list():
    for pid in ("classify_document", "extract_proposal_form", "extract_risk_note", "extract_logbook", "extract_identity",
                "extract_valuation", "cross_check_fields"):
        schema = pl.load(pid).schema
        assert schema.__name__ == pl.load(pid).schema_name
        if pid.startswith("extract_"):
            assert "fields" in schema.model_fields


# --- transient AI errors are retried, not fatal ----------------------------------------------------
def test_network_errors_are_classified_retryable_even_when_not_httpx_subclasses():
    from app.ai.gemini import _classify_error

    class ReadError(Exception):                      # stands in for httpcore.ReadError (not an httpx.TransportError)
        pass

    class RemoteProtocolError(Exception):
        pass

    for exc in (ReadError("connection reset"), RemoteProtocolError("peer closed"), TimeoutError()):
        code, message, retryable = _classify_error(exc)
        assert retryable and code in ("VERTEX_NETWORK", "VERTEX_TIMEOUT"), exc
        assert "reset" not in message                # never echoes request content or internals
    code, _, retryable = _classify_error(ValueError("bug"))
    assert code == "VERTEX_ERROR" and not retryable   # genuine programming errors are not retried

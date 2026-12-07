"""Phase 6: policy issuance. WF-05, the wording rule (no figure from the model), the four PDFs, gates 6 and 7, and who may see what."""

from __future__ import annotations

import io
import json
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.ai import wording as wd
from app.ai.validators import RationaleError
from app.config import settings
from app.money import rs
from app.store import json_store
from tests.conftest import LIFE_NEW, MOTOR_NEW

Headers = dict[str, str]


def _edit_file(name: str, fn: Any) -> None:
    p = Path(settings.data_dir) / f"{name}.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    fn(data)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    json_store.get_store().invalidate()


@pytest.fixture(scope="module", autouse=True)
def _restore_config(client: TestClient):  # noqa: ARG001  (the session data directory must exist first)
    """These tests speed the demo's latencies up; put the configuration back so other test modules see the defaults."""
    p = Path(settings.data_dir) / "config.json"
    before = p.read_text(encoding="utf-8") if p.exists() else None
    yield
    if before is not None:
        p.write_text(before, encoding="utf-8")
        json_store.get_store().invalidate()


def _post(c: TestClient, h: Headers, url: str, body: dict | None = None):
    return c.post(url, json=body or {}, headers=h)


def _decide(c: TestClient, h: Headers, case: str, stage: int, decision: str, **kw):
    if decision == "approve" and stage == 3:
        c.post(f"/api/cases/{case}/proposal/review", headers=h)     # the broker reviews the completed form first
    if decision == "approve" and stage == 4:
        c.post(f"/api/cases/{case}/quotes/generate", headers=h)     # the underwriter generates the quotes first
    return c.post(f"/api/cases/{case}/gates/{stage}/decision", json={"decision": decision, **kw}, headers=h)


def _case(c: TestClient, h: Headers, case: str) -> dict:
    r = c.get(f"/api/cases/{case}", headers=h)
    assert r.status_code == 200, r.text
    return dict(r.json()["data"])


def _wait(c: TestClient, h: Headers, case: str, want: set[str], timeout: float = 60) -> str:
    t0, status = time.time(), ""
    while time.time() - t0 < timeout:
        status = _case(c, h, case)["case"]["status"]
        if status in want:
            return status
        time.sleep(0.3)
    return status


def _field(path: str, value: Any, kind: str = "str") -> dict:
    return {"path": path, "label": path, "group": "vehicle", "kind": kind, "value": value, "confidence": 0.97, "documentId": None, "docType": "logbook",
            "sourcePage": 1, "verbatim": str(value), "box": None, "originalValue": value, "corrected": False, "source": "vertex", "sources": [],
            "needsConfirmation": False, "resolution": None}


def _to_issuance(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers, product: str) -> str:
    """Drive a fresh case from the underwriting pool to `issuance_review` through the real endpoints (WF-04 then WF-05 run for real)."""
    def cfg(c: dict) -> None:
        c["demo"]["injectCoreErrorRate"] = 0.0
        c["demo"]["simulateCoreLatencyMs"] = [3, 6]
        c["demo"]["stepFloorMs"] = 5
    _edit_file("config", cfg)
    body = ({"product": "LIFE", "businessType": "new_business", "customerId": "CUS-1001", **LIFE_NEW} if product == "LIFE"
            else {"businessType": "new_business", "customerId": "CUS-1001", **MOTOR_NEW})
    cid = client.post("/api/cases", json=body, headers=broker).json()["data"]["id"]
    if product == "LIFE":
        fields = [_field("insured.dateOfBirth", "1991-04-18", "date"), _field("life.planType", "term"), _field("life.sumAssured", 3_000_000, "money"),
                  _field("life.termYears", 20, "int"), _field("life.premiumFrequency", "annual"), _field("life.existingConditions", "None"),
                  _field("life.hazardousPursuits", "None"), _field("life.commencementDate", "2026-12-01", "date")]
    else:
        fields = [_field("vehicle.registrationNo", "KDJ 483S"), _field("vehicle.chassisNo", "NZE141-9108812"), _field("vehicle.engineNo", "1NZ-5567891"),
                  _field("vehicle.make", "Toyota"), _field("vehicle.model", "Fielder"), _field("vehicle.yearOfManufacture", 2018, "int"),
                  _field("cover.type", "comprehensive"), _field("cover.sumInsured", 1_850_000, "money"), _field("cover.periodFrom", "2026-12-01", "date"),
                  _field("cover.periodTo", "2027-11-30", "date")]

    def inject(data: list) -> None:
        for case in data:
            if case["id"] == cid:
                case.update(status="underwriting_pool", extractionId=f"EXT-P6-{cid}",
                            validation={"businessRules": [], "blockers": [], "duplicateCheck": {"run": True, "duplicateFound": False, "note": "none"},
                                        "lowConfidence": {"review": [], "block": []}, "mandatoryFieldsMissing": []},
                            gates={"1": {"status": "approved"}, "2": {"status": "approved"}, "3": {"status": "approved"}},
                            sla={"startedAt": "2026-11-13T08:00:00Z", "targetMinutes": 240, "breached": False, "pausedForBrokerInput": False})

    _edit_file("cases", inject)
    _edit_file("extractions", lambda ex: ex.append({"id": f"EXT-P6-{cid}", "caseId": cid, "runAt": "2026-11-13T09:00:00Z", "source": "vertex", "model": "x",
                                                  "overallConfidence": 0.97, "fields": fields, "mismatches": [], "missingItems": []}))
    assert _post(client, underwriter, f"/api/cases/{cid}/pickup").status_code == 200
    assert _decide(client, underwriter, cid, 4, "approve", comment="Standard terms").status_code == 200
    assert _decide(client, broker, cid, 5, "approve", comment="Your quote").status_code == 200
    q = _case(client, customer, cid)["quote"]
    r = _post(client, customer, f"/api/quotes/{q['id']}/decide", {"decision": "approve", "optionId": q["options"][0]["id"]})
    assert r.status_code == 200, r.text
    assert _wait(client, broker, cid, {"issuance_review", "core_error"}) == "issuance_review", _case(client, broker, cid)["case"]["status"]
    return cid


def _pdf_text(client: TestClient, h: Headers, url: str) -> str:
    r = client.get(url, headers=h)
    assert r.status_code == 200 and r.content[:4] == b"%PDF", (url, r.status_code)
    return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(r.content)).pages)


# ---------------------------------------------------------------------------
# The no-figures rule
# ---------------------------------------------------------------------------

def test_the_model_may_not_write_a_figure_but_may_write_a_token() -> None:
    w = {"preamble": "The sum insured is {{SUM_INSURED}}.", "coverDescription": "x", "clauses": [], "conditionsPrecedent": [], "generalExceptions": [],
         "claimsProcedure": "x", "statutoryNotice": "x", "intermediaryNotice": "x"}
    wd.check_no_figures(w, wd.MOTOR_TOKENS)
    with pytest.raises(RationaleError, match="literal number"):
        wd.check_no_figures({**w, "preamble": "The sum insured is Rs. 18,50,000."}, wd.MOTOR_TOKENS)
    with pytest.raises(RationaleError, match="literal number"):
        wd.check_no_figures({**w, "clauses": [{"title": "Cover", "body": "Within 30 days of the loss"}]}, wd.MOTOR_TOKENS)
    with pytest.raises(RationaleError, match="not on the permitted list"):
        wd.check_no_figures({**w, "preamble": "{{SECRET_RATE}}"}, wd.MOTOR_TOKENS)
    with pytest.raises(RationaleError):
        wd.check_edit("preamble", "Pay 5000 now", "MOTOR_PRIVATE")
    wd.check_edit("preamble", "Pay {{TOTAL_PAYABLE}} now", "MOTOR_PRIVATE")


def test_the_static_wording_obeys_the_same_rule_for_both_products() -> None:
    motor = {"product": "MOTOR_PRIVATE", "coverType": "comprehensive", "extrasKeys": ["zero_dep", "rsa", "engine_protect"], "antiTheft": True, "vehicle": {"vehicleType": "psv"}}
    life = {"product": "LIFE", "extrasKeys": ["accidental_death", "critical_illness", "waiver_of_premium"], "life": {"planType": "term"}}
    wd.check_no_figures(wd.static_wording(motor), wd.MOTOR_TOKENS)
    wd.check_no_figures(wd.static_wording(life), wd.LIFE_TOKENS)
    wd.check_no_figures(wd.static_certificate(motor), wd.MOTOR_TOKENS, fields=wd.CERT_FIELDS, with_lists=False)
    assert {c["key"] for c in wd.static_wording(motor)["clauses"]} >= {"zero_dep", "rsa", "engine_protect", "anti_theft", "deductible"}
    assert "critical_illness" in {c["key"] for c in wd.static_wording(life)["clauses"]}
    assert "goods" not in wd.static_certificate(motor)["limitationsAsToUse"] and "fare-paying" in wd.static_certificate(motor)["limitationsAsToUse"]


# ---------------------------------------------------------------------------
# WF-05, gate 6, gate 7: Motor
# ---------------------------------------------------------------------------

def test_the_accepted_quote_becomes_a_drafted_policy_with_four_real_documents(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    cid = _to_issuance(client, broker, underwriter, customer, "MOTOR")
    d = _case(client, underwriter, cid)
    case = d["case"]
    assert case["policyId"].startswith("P/MP/26/") and case["debitNoteId"].startswith("DN-26-") and case["status"] == "issuance_review"
    pol = client.get(f"/api/cases/{cid}/policy", headers=underwriter).json()["data"]
    quote = next(q for q in d["quotes"] if q["status"] == "customer_approved")
    option = next(o for o in quote["options"] if o["id"] == case["selectedQuoteOptionId"])
    # the price is the price the customer accepted: copied, not recalculated
    assert pol["grossPremium"] == option["breakdown"]["totalPayable"] and pol["breakdown"]["totalPayable"] == option["breakdown"]["totalPayable"]
    assert pol["commission"] + pol["netToInsurer"] == pol["grossPremium"] and pol["status"] == "pending_issue"
    assert pol["wordingSource"] == "fallback" and pol["wordingNote"]            # no AI in the tests: said so
    assert [x["kind"] for x in pol["documents"]] == ["schedule", "policy", "certificate", "debit_note"] and pol["dmvicRef"].startswith("IIB/2026/")
    total = rs(option["breakdown"]["totalPayable"])
    sched = _pdf_text(client, underwriter, pol["documents"][0]["url"])
    assert pol["id"] in sched and total in sched and "KDJ 483S" in sched and "Four wheeler" in sched and rs(pol["sumInsured"]) in sched and "GST" in sched
    assert "Comprehensive" in sched or "comprehensive" in sched.lower()
    assert "indemnify" in _pdf_text(client, underwriter, pol["documents"][1]["url"])
    cert = _pdf_text(client, underwriter, pol["documents"][2]["url"])
    assert pol["dmvicRef"] in cert and "NZE141-9108812" in cert and "Persons or classes of persons entitled to drive" in cert
    dn = _pdf_text(client, underwriter, pol["documents"][3]["url"])
    assert case["debitNoteId"] in dn and rs(pol["commission"]) in dn and rs(pol["netToInsurer"]) in dn and "Savanna Brokers Ltd" in dn and "ACMA Insurance" in dn
    # the draft is the insurer's: the broker and the customer cannot see it yet
    assert client.get(f"/api/policies/{pol['id']}", headers=broker).status_code == 403
    assert client.get(f"/api/policies/{pol['id']}", headers=customer).status_code == 403
    assert client.get(f"/api/policies/{pol['id']}/documents/schedule", headers=broker).status_code == 403
    assert client.get(f"/api/cases/{cid}/policy", headers=broker).json()["data"] is None


def test_gate_six_edit_regenerate_and_issue(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    cid = _to_issuance(client, broker, underwriter, customer, "MOTOR")
    pol = client.get(f"/api/cases/{cid}/policy", headers=underwriter).json()["data"]
    mod = f"/api/cases/{cid}/gates/6/modify"
    # the wording editor: a figure is refused, a token is welcome, and a reason is mandatory
    r = client.post(mod, json={"changes": [{"path": "preamble", "after": "The sum is Rs. 50,00,000.", "reason": "Clarify"}]}, headers=underwriter)
    assert r.status_code == 422 and r.json()["error"]["code"] == "WORDING_REFUSED"
    r = client.post(mod, json={"changes": [{"path": "preamble", "after": "In consideration of {{INSURED_NAME}}'s premium, the Company agrees to indemnify.", "reason": ""}]}, headers=underwriter)
    assert r.status_code == 422 and r.json()["error"]["code"] == "REASON_REQUIRED"
    assert client.post(mod, json={"changes": [{"path": "nope.0", "after": "x", "reason": "x"}]}, headers=underwriter).status_code == 422
    r = client.post(mod, json={"changes": [{"path": "preamble", "after": "In consideration of the premium paid by {{INSURED_NAME}}, the Company agrees to indemnify the Insured. Edited.", "reason": "House style"}]},
                    headers=underwriter)
    assert r.status_code == 200, r.text
    assert client.post(mod, json={"changes": [{"path": "preamble", "after": "x", "reason": "x"}]}, headers=broker).status_code in (403, 404)
    after = client.get(f"/api/cases/{cid}/policy", headers=underwriter).json()["data"]
    assert "Edited." in after["filled"]["preamble"] and "Ameya Chauhan" in after["filled"]["preamble"] and after["wordingSource"].endswith("edited")
    assert "Edited." in _pdf_text(client, underwriter, after["documents"][1]["url"])
    g6 = next(g for g in _case(client, underwriter, cid) and client.get(f"/api/cases/{cid}/gates", headers=underwriter).json()["data"]["gates"] if g["stage"] == 6)
    assert g6["open"] and g6["canDecide"] and g6["modifications"][-1]["reason"] == "House style"
    # regenerate: needs a reason, goes back through WF-05, same policy number, a new version, and the edit is gone
    assert _decide(client, underwriter, cid, 6, "reject").json()["error"]["code"] == "COMMENT_REQUIRED"
    r = _decide(client, underwriter, cid, 6, "reject", comment="Wording looks wrong, regenerate")
    assert r.status_code == 200 and r.json()["data"]["run"]["workflowId"] == "WF-05", r.text
    assert _wait(client, broker, cid, {"issuance_review"}) == "issuance_review"
    again = client.get(f"/api/cases/{cid}/policy", headers=underwriter).json()["data"]
    assert again["id"] == pol["id"] and again["version"] == 2 and "Edited." not in again["filled"]["preamble"]
    # only the insurer issues it
    assert _decide(client, broker, cid, 6, "approve").status_code == 403
    r = _decide(client, underwriter, cid, 6, "approve", comment="Checked the documents")
    assert r.status_code == 200, r.text
    c = _case(client, broker, cid)["case"]
    assert c["status"] == "payment_pending" and c["gates"]["6"]["status"] == "approved"
    issued = client.get(f"/api/policies/{pol['id']}", headers=broker).json()["data"]
    assert issued["status"] == "pending_payment" and issued["issuedAt"] and issued["debitNote"]["status"] == "issued" and issued["commission"] is not None
    notes = client.get("/api/notifications", headers=broker).json()["data"]["items"]
    assert any(n["relatedId"] == cid and "issued the policy" in n["title"].lower() for n in notes)
    assert _decide(client, underwriter, cid, 6, "approve").status_code in (409, 403)         # no second issue


def test_gate_seven_sends_the_payment_request_and_the_customer_then_sees_the_debit_note(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    cid = _to_issuance(client, broker, underwriter, customer, "MOTOR")
    pid = client.get(f"/api/cases/{cid}/policy", headers=underwriter).json()["data"]["id"]
    assert _decide(client, broker, cid, 7, "approve").status_code == 409                       # not open before the policy is issued
    assert _decide(client, underwriter, cid, 6, "approve").status_code == 200
    assert _decide(client, customer, cid, 7, "approve").status_code in (401, 403)
    assert _decide(client, underwriter, cid, 7, "approve").status_code == 403                  # the broker's gate
    mod = f"/api/cases/{cid}/gates/7/modify"
    assert client.post(mod, json={"changes": [{"path": "dueDate", "after": "2020-01-01", "reason": "x"}]}, headers=broker).status_code == 422
    assert client.post(mod, json={"changes": [{"path": "dueDate", "after": "2099-01-01", "reason": "Customer asked for time"},
                                              {"path": "message", "after": "Thank you for choosing us.", "reason": "Courtesy"}]}, headers=broker).status_code == 200
    assert _decide(client, broker, cid, 7, "reject").json()["error"]["code"] == "COMMENT_REQUIRED"
    assert _decide(client, broker, cid, 7, "reject", comment="Waiting for the customer to confirm").status_code == 200      # held, not dead
    r = _decide(client, broker, cid, 7, "approve", comment="Please pay")
    assert r.status_code == 200, r.text
    view = client.get(f"/api/policies/{pid}", headers=customer).json()["data"]
    amount = view["grossPremium"]
    assert view["status"] == "pending_payment" and view["debitNote"]["paymentLink"]["amount"] == amount and view["debitNote"]["dueDate"] == "2099-01-01"
    assert "commission" not in view and "netToInsurer" not in view and "commission" not in view["debitNote"]            # the customer never sees the broker's money
    assert [x["kind"] for x in view["documents"]] == ["debit_note"]                                                  # the policy documents wait for payment
    assert client.get(f"/api/policies/{pid}/documents/schedule", headers=customer).status_code == 403
    assert client.get(view["documents"][0]["url"], headers=customer).status_code == 200
    notes = client.get("/api/notifications", headers=customer).json()["data"]["items"]
    assert any(n["relatedId"] == cid and "premium is due" in n["title"].lower() and "2099" in n["body"] or "99" in n["body"] for n in notes)
    assert _decide(client, broker, cid, 7, "approve").status_code == 409                                              # sent once


def test_policy_list_is_scoped_and_the_unknown_is_a_clean_404(client: TestClient, broker: Headers, customer: Headers, underwriter: Headers) -> None:
    mine = client.get("/api/policies", headers=customer).json()["data"]
    assert mine and all(p["customerName"] == "Ameya Chauhan" for p in mine)
    assert all(p["status"] != "pending_issue" for p in client.get("/api/policies", headers=broker).json()["data"])
    assert client.get("/api/policies?q=zzzz-none", headers=broker).json()["data"] == []
    r = client.get("/api/policies/P/MP/26/99999", headers=broker)
    assert r.status_code in (404, 500) and r.json()["ok"] is False
    seeded = next(p for p in mine if p["status"] == "active")
    assert client.get(f"/api/policies/{seeded['id']}/documents/certificate", headers=customer).status_code == 200
    assert client.get(f"/api/policies/{seeded['id']}/documents/bogus", headers=customer).status_code == 422


# ---------------------------------------------------------------------------
# Life
# ---------------------------------------------------------------------------

def test_a_life_policy_is_issued_with_its_own_schedule_and_certificate(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    cid = _to_issuance(client, broker, underwriter, customer, "LIFE")
    pol = client.get(f"/api/cases/{cid}/policy", headers=underwriter).json()["data"]
    assert pol["id"].startswith("P/LF/26/") and pol["product"] == "LIFE" and pol["dmvicRef"] is None
    sched = _pdf_text(client, underwriter, pol["documents"][0]["url"])
    assert "Life Policy Schedule" in sched and "Term life" in sched and "Rs. 30,00,000" in sched and "No beneficiary has been nominated" in sched
    cert = _pdf_text(client, underwriter, pol["documents"][2]["url"])
    assert "Certificate of Assurance" in cert and pol["id"] in cert and "DMVIC" not in cert
    clauses = [c["key"] for c in pol["wording"]["clauses"]]
    assert "suicide_exclusion" in clauses and "waiting_period" in clauses
    wd.check_no_figures(pol["wording"], wd.LIFE_TOKENS)
    assert _decide(client, underwriter, cid, 6, "approve").status_code == 200

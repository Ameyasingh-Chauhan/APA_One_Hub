"""Phase 8: claims. Intimation (WF-07), the checklist and a document request, the assessment (WF-07A), the settlement engine
(assessed − excess − salvage, from the rule book), gate 8 with the second approval above the authority limit, repudiation with a
reason, Modify, and settlement through WF-08 with a payment advice."""

from __future__ import annotations

import io
import time
from typing import Any

from fastapi.testclient import TestClient

from app.services import claim_service
from tests.conftest import make_png
from tests.test_phase6 import _edit_file, _restore_config  # noqa: F401  (the fixture restores config)

Headers = dict[str, str]
POLICY = "P/MP/26/00408"          # Ameya's seeded comprehensive policy: Mazda CX-5 2019, 2000 cc, IDV ₹10,60,000 (agreed value, 7 years old)


def _rules() -> dict:
    import json
    from pathlib import Path
    book = json.loads((Path(__file__).parents[1] / "app" / "store" / "seed_assets" / "rules.json").read_text(encoding="utf-8"))
    return {r["id"]: r for r in book["rules"]}


def _fast(c: dict) -> None:
    c["demo"].update(stepFloorMs=5, simulateCoreLatencyMs=[3, 6], simulateGatewayLatencyMs=[3, 6], upiApproveHoldMs=10,
                     injectCoreErrorRate=0.0, injectPaymentFailure=False)


def _claim(c: TestClient, h: Headers, cid: str) -> dict[str, Any]:
    r = c.get(f"/api/claims/{cid}", headers=h)
    assert r.status_code == 200, r.text
    return dict(r.json()["data"])


def _wait(c: TestClient, h: Headers, cid: str, want: set[str], timeout: float = 30) -> str:
    t0, st = time.time(), ""
    while time.time() - t0 < timeout:
        st = _claim(c, h, cid)["status"]
        if st in want:
            return st
        time.sleep(0.1)
    return st


def _upload(c: TestClient, h: Headers, cid: str, key: str) -> dict[str, Any]:
    r = c.post(f"/api/claims/{cid}/documents", data={"key": key}, files=[("files", (f"{key}.png", io.BytesIO(make_png()), "image/png"))], headers=h)
    assert r.status_code == 200, r.text
    return dict(r.json()["data"]["claim"])


def _file(c: TestClient, h: Headers, estimate: int, claim_type: str = "own_damage", incident: str = "2026-11-10") -> str:
    r = c.post("/api/claims", json={"policyId": POLICY, "incidentDate": incident, "incidentTime": "18:40", "incidentLocation": "Ngong Road, Nairobi",
                                    "description": "Rear-ended at a junction; rear bumper and boot damaged.", "estimatedLoss": estimate, "claimType": claim_type}, headers=h)
    assert r.status_code == 200, r.text
    return str(r.json()["data"]["claimId"])


def _to_assessed(c: TestClient, customer: Headers, broker: Headers, estimate: int) -> str:
    cid = _file(c, customer, estimate)
    assert _wait(c, customer, cid, {"awaiting_documents"}) == "awaiting_documents"
    for k in ("police_abstract", "damage_photos", "driving_licence"):
        _upload(c, customer, cid, k)
    assert _claim(c, broker, cid)["status"] == "under_assessment"
    r = c.post(f"/api/claims/{cid}/assess", headers=broker)
    assert r.status_code == 200, r.text
    t0 = time.time()
    while time.time() - t0 < 30 and not _claim(c, broker, cid).get("settlement"):
        time.sleep(0.1)
    return cid


def test_the_settlement_engine_follows_the_rule_book() -> None:
    rules = _rules()
    pol = {"sumInsured": 500_000, "extrasKeys": [], "vehicle": {"vehicleType": "four_wheeler", "yearOfManufacture": 2024, "cubicCapacity": 1197}}
    on = "2026-11-10"                                                                                   # the car is 2 years old: metal parts 10%
    s = claim_service.compute_settlement(pol, "own_damage", 100_000, 0, rules, {}, incident_date=on)
    # metal 45% of 1,00,000 at 10% = 4,500; plastic 20% at 50% = 10,000; glass nil; labour nil; deductible 1,000 (MP-EXC-01/02)
    assert (s["excess"], s["netPayable"], s["secondApprovalRequired"]) == (15_500, 84_500, False)
    assert {c["ruleId"] for c in s["excessComponents"]} == {"MP-EXC-01", "MP-EXC-02"}
    s = claim_service.compute_settlement({**pol, "extrasKeys": ["zero_dep"]}, "own_damage", 100_000, 0, rules, {}, incident_date=on)
    assert s["excess"] == 1000 and s["netPayable"] == 99_000                                            # zero depreciation waives MP-EXC-02, not the deductible
    s = claim_service.compute_settlement(pol, "theft", 0, 0, rules, {}, incident_date=on)
    assert s["totalLoss"] and s["assessedAmount"] == 500_000 and s["netPayable"] == 499_000 and s["secondApprovalRequired"]   # IDV less the deductible
    s = claim_service.compute_settlement(pol, "own_damage", 600_000, 0, rules, {}, incident_date=on)
    assert s["constructiveTotalLoss"] and s["netPayable"] == 499_000                                    # repair above 75% of the IDV: settled at the IDV
    s = claim_service.compute_settlement({**pol, "vehicle": {**pol["vehicle"], "cubicCapacity": 1600}}, "windscreen", 30_000, 0, rules, {}, incident_date=on)
    assert s["excess"] == 2000 and s["netPayable"] == 28_000                                            # glass: no depreciation; above 1500 cc: ₹2,000


def test_precheck_shows_the_strips_and_refuses_a_life_policy(client: TestClient, customer: Headers) -> None:
    ok = client.post("/api/claims/precheck", json={"policyId": POLICY, "incidentDate": "2026-11-10", "claimType": "own_damage", "estimatedLoss": 185000},
                     headers=customer).json()["data"]
    # 2019 car, 7 years old: metal 40% of 83,250 = 33,300; plastic 50% of 37,000 = 18,500; deductible above 1500 cc 2,000
    assert ok["policyActive"] and ok["incidentInPeriod"] and ok["coverIncludesClaimType"] and ok["excessApplicable"] == 53_800
    assert [c["key"] for c in ok["checklist"]][:3] == ["police_abstract", "damage_photos", "driving_licence"]
    out = client.post("/api/claims/precheck", json={"policyId": POLICY, "incidentDate": "2026-01-10", "claimType": "own_damage", "estimatedLoss": 1},
                      headers=customer).json()["data"]
    assert out["incidentInPeriod"] is False
    # Ameya's seeded Life policy (its number carries the year it was issued, so look it up rather than name it)
    life_id = next(p["id"] for p in client.get("/api/policies", headers=customer).json()["data"] if p.get("product") == "LIFE")
    life = client.post("/api/claims/precheck", json={"policyId": life_id, "incidentDate": "2026-11-10", "claimType": "own_damage"}, headers=customer)
    assert life.json()["error"]["code"] == "LIFE_CLAIM"


def test_claim_from_intimation_to_settlement(client: TestClient, customer: Headers, broker: Headers, underwriter: Headers) -> None:
    _edit_file("config", _fast)
    cid = _file(client, customer, 185000)
    assert _wait(client, customer, cid, {"awaiting_documents"}) == "awaiting_documents"
    v = _claim(client, broker, cid)
    assert v["coreRef"] and all(not c["status"] == "present" for c in v["requiredDocuments"] if c["required"])
    assert client.post(f"/api/claims/{cid}/assess", headers=broker).json()["error"]["code"] == "NOT_READY"
    _upload(client, customer, cid, "police_abstract")
    _upload(client, customer, cid, "damage_photos")
    r = client.post(f"/api/claims/{cid}/request-documents", json={"items": ["driving_licence"], "message": "The licence of whoever was driving"}, headers=broker)
    assert r.status_code == 200 and r.json()["data"]["requestedItems"] == ["driving_licence"]
    assert client.post(f"/api/claims/{cid}/request-documents", json={"items": ["driving_licence"]}, headers=customer).status_code in (401, 403)
    notes = client.get("/api/notifications", headers=customer).json()["data"]["items"]
    assert any(n["relatedId"] == cid and "needs documents" in n["title"] for n in notes)
    assert _upload(client, customer, cid, "driving_licence")["status"] == "under_assessment"
    view = _claim(client, customer, cid)
    assert view["settlement"] is None and "gate" not in view and "signals" not in view                # nothing internal for the customer

    run = client.post(f"/api/claims/{cid}/assess", headers=broker).json()["data"]
    assert run["workflowId"] == "WF-07A" and [s["id"] for s in run["steps"]][-1] == "ready"
    t0 = time.time()
    while time.time() - t0 < 30 and not _claim(client, broker, cid).get("settlement"):
        time.sleep(0.1)
    b = _claim(client, broker, cid)
    s = b["settlement"]
    assert b["assessment"]["source"] == "simulated_assessor" and b["assessment"]["assessedAmount"] == 166500     # 90% of 185,000, to ₹500
    assert s["excess"] == 48_620 and s["netPayable"] == 117_880 and s["assessedAmount"] - s["excess"] - s["salvage"] == s["netPayable"]
    assert b["validity"]["source"] == "fallback" and s["verification"]["status"] == "unavailable"                 # no Vertex in tests: labelled
    edited = client.patch(f"/api/claims/{cid}/assessment", json={"assessedAmount": 170000, "notes": "Boot panel replaced"}, headers=broker).json()["data"]
    assert edited["settlement"]["netPayable"] == 120_400 and edited["assessment"]["edited"]

    assert client.post(f"/api/claims/{cid}/gates/8/decision", json={"decision": "approve"}, headers=underwriter).json()["error"]["code"] == "GATE_NOT_OPEN"
    assert client.post(f"/api/claims/{cid}/lodge", json={"recommendation": "settle"}, headers=broker).status_code == 200
    assert client.post(f"/api/claims/{cid}/gates/8/decision", json={"decision": "approve"}, headers=broker).status_code == 403   # APA decides
    gate = _claim(client, underwriter, cid)["gate"]
    assert gate["open"] and gate["canDecide"] and gate["stage"] == 8
    assert client.post(f"/api/claims/{cid}/gates/8/decision", json={"decision": "approve", "comment": "In order"}, headers=underwriter).status_code == 200
    c = _claim(client, customer, cid)
    assert c["status"] == "approved" and c["settlement"]["netPayable"] == 120_400 and c["settlement"]["expectedPaymentDate"]

    r = client.post(f"/api/claims/{cid}/settle", json={"method": "bank_transfer", "methodDetail": {}}, headers=broker)
    assert r.status_code == 200, r.text
    pid = r.json()["data"]["paymentId"]
    assert _wait(client, broker, cid, {"settled"}) == "settled"
    pay = client.get(f"/api/payments/{pid}", headers=customer).json()["data"]
    assert pay["status"] == "confirmed" and pay["leg"] == "claim_settlement" and pay["amount"] == 120_400
    advice = client.get(f"/api/payments/{pid}/receipt", headers=customer)
    assert advice.status_code == 200 and advice.content[:4] == b"%PDF"
    notes = client.get("/api/notifications", headers=customer).json()["data"]["items"]
    assert any(n["relatedId"] == cid and "has been paid" in n["title"] for n in notes)


def test_above_the_authority_limit_needs_a_second_approval(client: TestClient, customer: Headers, broker: Headers, underwriter: Headers, admin: Headers) -> None:
    _edit_file("config", _fast)
    cid = _to_assessed(client, customer, broker, 420000)
    s = _claim(client, broker, cid)["settlement"]
    assert s["netPayable"] > 250000 and s["secondApprovalRequired"]
    client.post(f"/api/claims/{cid}/lodge", json={"recommendation": "settle"}, headers=broker)
    assert client.post(f"/api/claims/{cid}/gates/8/decision", json={"decision": "approve"}, headers=underwriter).status_code == 200
    v = _claim(client, underwriter, cid)
    assert v["status"] == "awaiting_checker" and v["gate"]["phase"] == "checker" and v["gate"]["makerChecker"]["required"]
    acting = {**admin, "X-Acting-As": "underwriter"}
    assert client.post(f"/api/claims/{cid}/gates/8/decision", json={"decision": "approve", "comment": "Checked"}, headers=acting).status_code == 200
    v = _claim(client, underwriter, cid)
    assert v["status"] == "approved" and v["gate"]["makerChecker"]["checker"]["sameAsMaker"] is False


def test_modify_and_repudiation_with_a_reason(client: TestClient, customer: Headers, broker: Headers, underwriter: Headers) -> None:
    _edit_file("config", _fast)
    cid = _to_assessed(client, customer, broker, 120000)
    client.post(f"/api/claims/{cid}/lodge", json={"recommendation": "settle"}, headers=broker)
    m = client.post(f"/api/claims/{cid}/gates/8/modify", json={"changes": [{"path": "salvage", "after": 5000, "reason": "Insured keeps the old bumper"}]}, headers=underwriter)
    assert m.status_code == 200, m.text
    s = m.json()["data"]["settlement"]
    assert s["salvage"] == 5000 and s["netPayable"] == s["assessedAmount"] - s["excess"] - 5000
    assert client.post(f"/api/claims/{cid}/gates/8/modify", json={"changes": [{"path": "salvage", "after": 1, "reason": ""}]}, headers=underwriter).json()["error"]["code"] == "REASON_REQUIRED"
    assert client.post(f"/api/claims/{cid}/gates/8/decision", json={"decision": "reject"}, headers=underwriter).json()["error"]["code"] == "COMMENT_REQUIRED"
    reason = "The driver's licence had expired on the incident date, so the driver was not authorised under the policy."
    assert client.post(f"/api/claims/{cid}/gates/8/decision", json={"decision": "reject", "comment": reason}, headers=underwriter).status_code == 200
    c = _claim(client, customer, cid)
    assert c["status"] == "repudiated" and c["repudiation"]["reason"] == reason
    q = client.post(f"/api/claims/{cid}/messages", json={"body": "I renewed it the week before; here is the receipt.", "channel": "customer", "kind": "decision_query"},
                    headers=customer)
    assert q.status_code == 200 and q.json()["data"]["requestType"] == "decision_query"


def test_claims_are_scoped(client: TestClient, customer: Headers, broker: Headers, underwriter: Headers) -> None:
    mine = client.get("/api/claims", headers=customer).json()["data"]
    assert mine and all(c["policyId"] in (POLICY, "P/MP/25/00400") for c in mine)
    assert client.get("/api/claims/CLM-26-00867", headers=customer).status_code == 403                 # another customer's claim
    assert len(client.get("/api/claims", headers=broker).json()["data"]) >= 4
    assert client.get("/api/claims/CLM-26-00867", headers=underwriter).status_code == 200

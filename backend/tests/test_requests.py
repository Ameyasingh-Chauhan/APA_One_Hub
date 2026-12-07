"""The broker asks the customer for more (a document or a detail) at intake, OCR review or the proposal, and the
customer answers by uploading or by replying in words. Also: lists put the newest work on top."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import wait_run

Headers = dict[str, str]
PROPOSAL = "SUB-2026-004117"


def _decide(client: TestClient, h: Headers, case: str, stage: int, decision: str, **body):
    if decision == "approve" and stage == 3:
        client.post(f"/api/cases/{case}/proposal/review", headers=h)     # the broker reviews the completed form first
    if decision == "approve" and stage == 4:
        client.post(f"/api/cases/{case}/quotes/generate", headers=h)     # the underwriter generates the quotes first
    return client.post(f"/api/cases/{case}/gates/{stage}/decision", json={"decision": decision, **body}, headers=h)


def _case(client: TestClient, h: Headers, case: str) -> dict:
    return client.get(f"/api/cases/{case}", headers=h).json()["data"]["case"]


def test_the_proposal_gate_can_ask_the_customer(client: TestClient, broker: Headers) -> None:
    bad = _decide(client, broker, PROPOSAL, 3, "reject", comment="Need the year", outcome="decline")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "BAD_OUTCOME"
    r = _decide(client, broker, PROPOSAL, 3, "reject", comment="Please confirm the year of manufacture", outcome="ask_customer")
    assert r.status_code == 200, r.text
    c = _case(client, broker, PROPOSAL)
    assert c["status"] == "awaiting_customer_docs" and c["requestFromStage"] == 3
    assert c["requestComment"] == "Please confirm the year of manufacture"


def test_the_customer_answers_in_words_and_the_case_returns_to_the_asking_gate(client: TestClient, broker: Headers, customer: Headers,
                                                                              new_case, upload) -> None:
    cid = new_case("CUS-1001")
    upload(cid, "logbook_KDJ483S.png")
    run = client.post(f"/api/cases/{cid}/documents/classify", json={}, headers=broker).json()["data"]
    wait_run(client, broker, run["requestId"])
    started = client.post(f"/api/cases/{cid}/extract", json={}, headers=broker).json()["data"]
    assert wait_run(client, broker, started["requestId"])["status"] == "completed"
    assert _case(client, broker, cid)["status"] == "ocr_review"

    # Nothing has been asked yet: a reply is refused.
    assert client.post(f"/api/cases/{cid}/reply", json={"message": "hello"}, headers=customer).json()["error"]["code"] == "NO_OPEN_REQUEST"

    assert _decide(client, broker, cid, 2, "reject", comment="Which year was the vehicle made?").status_code == 200
    assert _case(client, broker, cid)["status"] == "awaiting_customer_docs"
    # Only the customer answers; an empty answer is refused.
    assert client.post(f"/api/cases/{cid}/reply", json={"message": "2019"}, headers=broker).status_code == 403
    assert client.post(f"/api/cases/{cid}/reply", json={"message": " "}, headers=customer).status_code == 422

    view = client.get(f"/api/cases/{cid}", headers=customer).json()["data"]
    assert view["request"]["comment"] == "Which year was the vehicle made?" and view["canAddDocuments"] is True

    r = client.post(f"/api/cases/{cid}/reply", json={"message": "It was manufactured in 2019."}, headers=customer)
    assert r.status_code == 200, r.text
    c = _case(client, broker, cid)
    assert c["status"] == "ocr_review" and c["extractionId"]          # the extraction is kept
    assert c["gates"]["2"]["status"] == "pending" and c["requestComment"] is None
    assert any(t["event"] == "request_answered" for t in c["timeline"])
    msgs = client.get(f"/api/cases/{cid}/messages?channel=customer", headers=broker).json()["data"]
    assert msgs[-1]["body"] == "It was manufactured in 2019." and msgs[-1]["fromRole"] == "customer"


def test_life_intake_takes_the_term_and_the_premium_frequency(client: TestClient, broker: Headers) -> None:
    body = {"businessType": "new_business", "customerId": "CUS-1001", "product": "LIFE",
            "life": {"planType": "term", "sumAssured": 3000000, "termYears": 15, "premiumFrequency": "monthly"}}
    c = client.post("/api/cases", json=body, headers=broker).json()["data"]
    assert c["life"]["termYears"] == 15 and c["life"]["premiumFrequency"] == "monthly"
    bad = client.post("/api/cases", json={**body, "life": {**body["life"], "termYears": 60}}, headers=broker).json()
    assert bad["error"]["code"] == "BAD_TERM"
    whole = client.post("/api/cases", json={**body, "life": {"planType": "whole_life", "sumAssured": 3000000, "termYears": 15}}, headers=broker).json()["data"]
    assert "termYears" not in whole["life"]                           # whole life has no fixed term


def test_lists_put_the_newest_work_on_top(client: TestClient, broker: Headers, underwriter: Headers) -> None:
    pool = client.get("/api/underwriting/pool?view=all", headers=underwriter).json()["data"]
    assert pool["sort"] == "newest"
    stamps = [i["updatedAt"] for i in pool["items"]]
    assert stamps == sorted(stamps, reverse=True)
    pols = client.get("/api/policies", headers=broker).json()["data"]
    issued = [p["issuedAt"] for p in pols if p.get("issuedAt")]
    assert issued == sorted(issued, reverse=True)
    claims = client.get("/api/claims", headers=broker).json()["data"]
    upd = [c["updatedAt"] for c in claims]
    assert upd == sorted(upd, reverse=True)

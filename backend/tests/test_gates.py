"""Gates 1 to 3: sequence, blockers, decisions, field corrections, reopen (docs/07)."""

from __future__ import annotations

from fastapi.testclient import TestClient

Headers = dict[str, str]
SUBMITTED_A, SUBMITTED_B, PROPOSAL = "SUB-2026-004115", "SUB-2026-004116", "SUB-2026-004117"


def _decide(client: TestClient, h: Headers, case: str, stage: int, decision: str, **body):
    if decision == "approve" and stage == 3:
        client.post(f"/api/cases/{case}/proposal/review", headers=h)     # the broker reviews the completed form first
    if decision == "approve" and stage == 4:
        client.post(f"/api/cases/{case}/quotes/generate", headers=h)     # the underwriter generates the quotes first
    return client.post(f"/api/cases/{case}/gates/{stage}/decision", json={"decision": decision, **body}, headers=h)


def _gates(client: TestClient, h: Headers, case: str) -> dict:
    return client.get(f"/api/cases/{case}/gates", headers=h).json()["data"]


def _case(client: TestClient, h: Headers, case: str) -> dict:
    return client.get(f"/api/cases/{case}", headers=h).json()["data"]["case"]


def test_gate_view_names_the_open_gate_and_who_can_decide(client: TestClient, broker: Headers, underwriter: Headers) -> None:
    g = _gates(client, broker, SUBMITTED_A)
    assert g["openStage"] == 1 and [x["stage"] for x in g["gates"]] == list(range(1, 9))
    one = g["gates"][0]
    assert one["open"] and one["canDecide"] and one["actor"] == "broker"
    assert not any(x["canDecide"] for x in _gates(client, underwriter, "SUB-2026-004118")["gates"] if x["stage"] in (1, 2, 3))


def test_out_of_sequence_and_unbuilt_gates_are_refused(client: TestClient, broker: Headers) -> None:
    r = _decide(client, broker, SUBMITTED_A, 3, "approve")
    assert r.status_code == 409 and r.json()["error"]["code"] == "GATE_OUT_OF_SEQUENCE"
    assert _decide(client, broker, SUBMITTED_A, 4, "approve").status_code in (403, 501)
    assert _decide(client, broker, SUBMITTED_A, 9, "approve").status_code == 404
    assert _decide(client, broker, SUBMITTED_A, 1, "maybe").status_code == 422


def test_reject_needs_a_reason_and_sends_the_case_back_to_the_customer(client: TestClient, broker: Headers) -> None:
    assert _decide(client, broker, SUBMITTED_B, 1, "reject").json()["error"]["code"] == "COMMENT_REQUIRED"
    r = _decide(client, broker, SUBMITTED_B, 1, "reject", comment="The logbook photo is cut off", requestedItems=["logbook"])
    assert r.status_code == 200, r.text
    c = _case(client, broker, SUBMITTED_B)
    assert c["status"] == "awaiting_customer_docs" and c["requestedItems"] == ["logbook"]
    assert c["gates"]["1"]["status"] == "rejected" and c["gates"]["1"]["comment"].startswith("The logbook")
    assert any(t["event"] == "documents_requested" for t in c["timeline"])


def test_only_the_broker_decides_the_broker_gates(client: TestClient, underwriter: Headers, customer: Headers) -> None:
    assert _decide(client, underwriter, PROPOSAL, 3, "approve").status_code in (403, 404)
    assert client.get(f"/api/cases/{PROPOSAL}/gates", headers=customer).status_code == 403
    assert client.patch(f"/api/cases/{PROPOSAL}/extraction/fields", json={"path": "insured.phone", "value": "0700"}, headers=customer).status_code == 403


def test_field_corrections_are_persisted_audited_and_recorded_on_the_gate(client: TestClient, broker: Headers) -> None:
    url = f"/api/cases/{PROPOSAL}/extraction/fields"
    r = client.patch(url, json={"path": "insured.phone", "value": "+254 700 000 111", "reason": "Customer called to correct it"}, headers=broker)
    assert r.status_code == 200, r.text
    f = r.json()["data"]["field"]
    assert f["value"] == "+254 700 000 111" and f["corrected"] is True and f["originalValue"]
    gate3 = next(x for x in _gates(client, broker, PROPOSAL)["gates"] if x["stage"] == 3)
    assert gate3["modifications"][-1]["path"] == "insured.phone" and gate3["modifications"][-1]["reason"].startswith("Customer called")
    audit = client.get(f"/api/cases/{PROPOSAL}/audit", headers=broker).json()["data"]
    assert any(a["action"] == "extraction.field_corrected" for a in audit)
    undone = client.patch(url, json={"path": "insured.phone", "undo": True}, headers=broker).json()["data"]["field"]
    assert undone["corrected"] is False and undone["value"] == f["originalValue"]
    assert client.patch(url, json={"path": "insured.phone", "undo": True}, headers=broker).status_code == 409
    conf = client.patch(url, json={"path": "insured.fullName", "confirm": True}, headers=broker).json()["data"]["field"]
    assert conf["confirmed"] is True and conf["corrected"] is False
    assert client.patch(url, json={"path": "no.such.field", "value": "x"}, headers=broker).status_code == 422
    assert client.patch(url, json={"path": "insured.phone"}, headers=broker).status_code == 422       # nothing to do


def test_the_three_gates_in_order_with_reopen(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    # Gate 3 rejected: back to OCR review, gate 2 open again as a fresh decision.
    assert _decide(client, broker, PROPOSAL, 3, "reject", comment="Check the sum insured again").status_code == 200
    assert _case(client, broker, PROPOSAL)["status"] == "ocr_review"
    assert _decide(client, broker, PROPOSAL, 3, "approve").json()["error"]["code"] in ("GATE_OUT_OF_SEQUENCE", "GATE_NOT_OPEN")
    # Gate 2 approved: on to the proposal.
    r = _decide(client, broker, PROPOSAL, 2, "approve", comment="Checked against the logbook")
    assert r.status_code == 200, r.text
    assert _case(client, broker, PROPOSAL)["status"] == "proposal_review"
    # The broker may reopen OCR review while the proposal has not left.
    assert client.post(f"/api/cases/{PROPOSAL}/gates/2/reopen", json={}, headers=broker).json()["error"]["code"] == "COMMENT_REQUIRED"
    assert client.post(f"/api/cases/{PROPOSAL}/gates/2/reopen", json={"comment": "One more look"}, headers=broker).status_code == 200
    c = _case(client, broker, PROPOSAL)
    assert c["status"] == "ocr_review" and c["gates"]["2"]["status"] == "pending" and c["gates"]["2"]["history"]
    assert _decide(client, broker, PROPOSAL, 2, "approve").status_code == 200
    # The proposal form: the broker sees it, the customer does not, and it cannot be submitted before the broker has reviewed it.
    form = client.get(f"/api/cases/{PROPOSAL}/proposal", headers=broker).json()["data"]
    assert form["editable"] and form["form"]["sections"] and form["review"]["reviewedAt"] is None
    assert any(r["path"] == "vehicle.registrationNo" for s in form["form"]["sections"] for r in s["fields"])
    assert client.get(f"/api/cases/{PROPOSAL}/proposal", headers=customer).status_code == 403
    blocked = client.post(f"/api/cases/{PROPOSAL}/gates/3/decision", json={"decision": "approve"}, headers=broker).json()
    assert blocked["error"]["code"] == "GATE_BLOCKED" and "Review the completed proposal form" in blocked["error"]["message"]
    reviewed = client.post(f"/api/cases/{PROPOSAL}/proposal/review", headers=broker).json()["data"]
    assert reviewed["review"]["reviewedAt"] and reviewed["review"]["hasPdf"] and not reviewed["review"]["stale"]
    pdf = client.get(f"/api/cases/{PROPOSAL}/proposal/pdf", headers=broker)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    # A change after the review makes it stale: review again before submitting.
    assert client.patch(f"/api/cases/{PROPOSAL}/extraction/fields", json={"path": "insured.occupation", "value": "Teacher"}, headers=broker).status_code == 200
    assert client.get(f"/api/cases/{PROPOSAL}/proposal", headers=broker).json()["data"]["review"]["stale"] is True
    again = client.post(f"/api/cases/{PROPOSAL}/gates/3/decision", json={"decision": "approve"}, headers=broker).json()
    assert "review it again" in again["error"]["message"]
    # Gate 3 approved (the helper reviews first): the case reaches the underwriter, who is told, and can read the submitted form.
    assert _decide(client, broker, PROPOSAL, 3, "approve").status_code == 200, "proposal gate"
    sub = client.get(f"/api/cases/{PROPOSAL}/proposal", headers=underwriter).json()["data"]
    assert sub["submitted"] and sub["review"]["submittedAt"] and not sub["editable"]
    assert any(r["value"] == "Teacher" for s in sub["submitted"]["sections"] for r in s["fields"])
    c = _case(client, broker, PROPOSAL)
    assert c["status"] == "underwriting_pool" and c["sla"]["targetMinutes"] and c["gates"]["3"]["by"] == "USR-001"
    ids = [i["id"] for i in client.get("/api/cases?pageSize=200", headers=underwriter).json()["data"]["items"]]
    assert PROPOSAL in ids
    notes = client.get("/api/notifications", headers=underwriter).json()["data"]["items"]
    assert any(n["relatedId"] == PROPOSAL and "ready for underwriting" in n["body"] for n in notes)
    # Once with the underwriter the broker can still pull it back while it is unclaimed; then it is pending again.
    assert client.post(f"/api/cases/{PROPOSAL}/gates/3/reopen", json={"comment": "Wrong sum insured"}, headers=broker).status_code == 200
    assert _case(client, broker, PROPOSAL)["status"] == "proposal_review"
    assert client.post(f"/api/cases/{PROPOSAL}/gates/3/reopen", json={"comment": "again"}, headers=broker).status_code == 409


def test_reclassifying_a_document_updates_the_checklist_and_the_gate(client: TestClient, broker: Headers, new_case, upload) -> None:
    cid = new_case("CUS-1001")
    doc = upload(cid)
    r = client.patch(f"/api/documents/{doc['id']}", json={"classifiedAs": "logbook"}, headers=broker)
    assert r.status_code == 200 and r.json()["data"]["classifiedAs"] == "logbook" and r.json()["data"]["classificationSource"] == "manual"
    assert next(i for i in _case(client, broker, cid)["checklist"] if i["key"] == "logbook")["status"] == "present"
    assert client.patch(f"/api/documents/{doc['id']}", json={"classifiedAs": "not_a_type"}, headers=broker).status_code == 422


def test_customer_answers_a_document_request_and_the_case_returns_to_the_broker(
        client: TestClient, broker: Headers, customer: Headers, underwriter: Headers, new_case, upload) -> None:
    from tests.conftest import make_png

    cid = new_case("CUS-1001")
    upload(cid)
    assert client.post(f"/api/cases/{cid}/submit", headers=broker).status_code == 200
    r = _decide(client, broker, cid, 1, "reject", comment="Please send the logbook", requestedItems=["logbook", "national_id"])
    assert r.status_code == 200, r.text
    # The customer is told what is needed, in plain words, and can see it on their own view of the case.
    mine = client.get(f"/api/cases/{cid}", headers=customer).json()["data"]
    assert mine["request"]["comment"] == "Please send the logbook" and {i["key"] for i in mine["request"]["items"]} == {"logbook", "national_id"}
    notes = client.get("/api/notifications", headers=customer).json()["data"]["items"]
    assert any(n["relatedId"] == cid and "needs" in n["body"] for n in notes)
    # They upload; the case goes back to the broker, intake is open again with its earlier decision kept in history.
    up = client.post(f"/api/cases/{cid}/documents", files=[("files", ("logbook.png", make_png()))], headers=customer)
    assert up.status_code == 200
    c = _case(client, broker, cid)
    assert c["status"] == "submitted_to_broker" and c["gates"]["1"]["status"] == "pending" and c["gates"]["1"]["history"][0]["status"] == "rejected"
    assert c["requestedItems"] == []
    assert client.get(f"/api/cases/{cid}", headers=customer).json()["data"]["request"] is None
    broker_notes = client.get("/api/notifications", headers=broker).json()["data"]["items"]
    assert any(n["relatedId"] == cid and "supplied" in n["body"] for n in broker_notes)
    # The underwriter never sees a case still being prepared.
    assert client.get(f"/api/cases/{cid}", headers=underwriter).status_code == 403

"""Phase 7: payments on the Indian model. The customer pays the premium to APA directly (through APA's link, which the broker
forwards); the policy goes active; APA decides the broker's payout and pays it. Receipts, idempotency, the injected failure and
its retry, reconciliation, and commission (payout) + net == gross on every debit note."""

from __future__ import annotations

import time
from typing import Any

from fastapi.testclient import TestClient

from tests.test_phase6 import _case, _decide, _edit_file, _restore_config, _to_issuance  # noqa: F401  (the fixture restores config)

Headers = dict[str, str]
UPI = {"vpa": "ameya.c@okhdfcbank"}


def _fast(c: dict) -> None:
    c["demo"].update(stepFloorMs=5, simulateCoreLatencyMs=[3, 6], simulateGatewayLatencyMs=[3, 6], upiApproveHoldMs=10,
                     injectCoreErrorRate=0.0, injectPaymentFailure=False)


def _wait_payment(client: TestClient, h: Headers, pid: str, timeout: float = 30) -> dict[str, Any]:
    t0 = time.time()
    p: dict[str, Any] = {}
    while time.time() - t0 < timeout:
        p = client.get(f"/api/payments/{pid}", headers=h).json()["data"]
        if p["status"] in ("confirmed", "failed"):
            return p
        time.sleep(0.1)
    return p


def _payable(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> tuple[str, str, dict[str, Any]]:
    """A policy issued by the insurer, with APA's payment link forwarded: (case, debit note, the customer's view of the note)."""
    _edit_file("config", _fast)
    cid = _to_issuance(client, broker, underwriter, customer, "MOTOR")
    _edit_file("config", _fast)
    assert _decide(client, underwriter, cid, 6, "approve").status_code == 200
    assert _decide(client, broker, cid, 7, "approve", comment="Please pay").status_code == 200
    dn = _case(client, broker, cid)["case"]["debitNoteId"]
    note = client.get(f"/api/debit-notes/{dn}", headers=customer).json()["data"]
    return cid, dn, note


def _pay(client: TestClient, h: Headers, ids: list[str], leg: str, amount: int, method: str = "upi", detail: dict | None = None) -> dict[str, Any]:
    r = client.post("/api/payments/initiate", json={"debitNoteIds": ids, "leg": leg, "method": method,
                                                    "methodDetail": detail if detail is not None else UPI, "amount": amount}, headers=h)
    assert r.status_code == 200, r.text
    return dict(r.json()["data"])


def test_issuance_creates_apas_link_and_the_broker_forwards_it(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    _edit_file("config", _fast)
    cid = _to_issuance(client, broker, underwriter, customer, "MOTOR")
    assert _decide(client, underwriter, cid, 6, "approve").status_code == 200
    dn = _case(client, broker, cid)["case"]["debitNoteId"]
    staff = client.get(f"/api/debit-notes/{dn}", headers=broker).json()["data"]
    assert staff["insurerLink"]["payee"] == "ACMA Insurance" and staff["paymentLink"] is None
    assert client.get(f"/api/debit-notes/{dn}", headers=customer).status_code == 403      # not the customer's until it is forwarded
    assert _decide(client, broker, cid, 7, "approve").status_code == 200
    note = client.get(f"/api/debit-notes/{dn}", headers=customer).json()["data"]
    assert note["paymentLink"]["payee"] == "ACMA Insurance" and note["payee"] == "ACMA Insurance"


def test_customer_pays_apa_and_the_policy_goes_active(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    cid, dn, note = _payable(client, broker, underwriter, customer)
    assert note["status"] == "awaiting_payment" and "commission" not in note and "brokerPayout" not in note
    gross = note["grossAmount"]
    bad = client.post("/api/payments/initiate", json={"debitNoteId": dn, "leg": "customer_to_insurer", "method": "upi",
                                                      "methodDetail": UPI, "amount": gross - 1}, headers=customer)
    assert bad.json()["error"]["code"] == "AMOUNT_MISMATCH"
    assert client.post("/api/payments/initiate", json={"debitNoteId": dn, "leg": "insurer_to_broker", "method": "bank_transfer",
                                                       "methodDetail": {}, "amount": gross}, headers=customer).status_code == 403
    assert client.post("/api/payments/initiate", json={"debitNoteId": dn, "leg": "customer_to_insurer", "method": "upi",
                                                       "methodDetail": UPI, "amount": gross}, headers=broker).status_code == 403   # the broker never collects
    started = _pay(client, customer, [dn], "customer_to_insurer", gross)
    assert started["requestId"] and [s["id"] for s in started["steps"]][:3] == ["initiate", "gateway", "confirm"]
    again = _pay(client, customer, [dn], "customer_to_insurer", gross)                    # a double click: the same payment, not a second charge
    assert again["paymentId"] == started["paymentId"] and again["existing"] is True
    p = _wait_payment(client, customer, started["paymentId"])
    assert p["status"] == "confirmed" and p["receiptNo"].startswith("RCP-") and p["methodDetail"]["vpa"] == "am•••@okhdfcbank"
    assert p["payeeLabel"] == "ACMA Insurance"
    run = client.get(f"/api/workflows/runs/{started['requestId']}", headers=customer).json()["data"]
    assert run["status"] == "completed" and [s["status"] for s in run["steps"]] == ["done"] * 7 and "logs" not in run
    assert _case(client, broker, cid)["case"]["status"] == "policy_active"
    policy = client.get(f"/api/policies/{note['policyId']}", headers=customer).json()["data"]
    assert policy["status"] == "active" and {d["kind"] for d in policy["documents"]} >= {"schedule", "policy", "certificate"}
    r = client.get(f"/api/payments/{p['id']}/receipt", headers=customer)
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    paid_again = client.post("/api/payments/initiate", json={"debitNoteId": dn, "leg": "customer_to_insurer", "method": "card", "methodDetail": {},
                                                             "amount": gross}, headers=customer)
    assert paid_again.json()["error"]["code"] in ("ALREADY_PAID",)
    notes = client.get("/api/notifications", headers=customer).json()["data"]["items"]
    assert any("policy is active" in n["title"] for n in notes)
    assert any("payout" in n["title"].lower() for n in client.get("/api/notifications", headers=underwriter).json()["data"]["items"])


def test_apa_decides_and_pays_the_broker_payout(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    _, dn, note = _payable(client, broker, underwriter, customer)
    full = client.get(f"/api/debit-notes/{dn}", headers=underwriter).json()["data"]
    assert full["commission"] + full["netAmount"] == full["grossAmount"] and full["brokerPayout"]["status"] == "pending"
    early = client.post(f"/api/debit-notes/{dn}/payout", json={"amount": 100}, headers=underwriter)
    assert early.json()["error"]["code"] == "NOT_RECEIVED"                                  # nothing to pay before the premium arrives
    p1 = _pay(client, customer, [dn], "customer_to_insurer", note["grossAmount"], method="card", detail={})
    assert _wait_payment(client, customer, p1["paymentId"])["status"] == "confirmed"
    assert client.get(f"/api/debit-notes/{dn}", headers=broker).json()["data"]["status"] == "part_settled"

    # only APA decides, within the premium excluding GST
    assert client.post(f"/api/debit-notes/{dn}/payout", json={"amount": 100}, headers=broker).status_code == 403
    too_much = client.post(f"/api/debit-notes/{dn}/payout", json={"amount": full["grossAmount"]}, headers=underwriter)
    assert too_much.json()["error"]["code"] == "BAD_AMOUNT"
    amount = full["brokerPayout"]["suggested"] - 50
    r = client.post(f"/api/debit-notes/{dn}/payout", json={"amount": amount, "note": "Rounded down"}, headers=underwriter)
    assert r.status_code == 200, r.text
    decided = r.json()["data"]
    assert decided["brokerPayout"]["status"] == "decided" and decided["commission"] == amount
    assert decided["commission"] + decided["netAmount"] == decided["grossAmount"]
    assert client.get(f"/api/debit-notes/{dn}", headers=broker).json()["data"]["brokerPayout"]["amount"] == amount   # the broker sees it

    # the broker cannot pay itself; APA pays by bank transfer, the exact decided amount
    assert client.post("/api/payments/initiate", json={"debitNoteIds": [dn], "leg": "insurer_to_broker", "method": "bank_transfer",
                                                       "methodDetail": {}, "amount": amount}, headers=broker).status_code == 403
    wrong = client.post("/api/payments/initiate", json={"debitNoteIds": [dn], "leg": "insurer_to_broker", "method": "bank_transfer",
                                                        "methodDetail": {}, "amount": amount + 1}, headers=underwriter)
    assert wrong.json()["error"]["code"] == "AMOUNT_MISMATCH"
    p2 = _pay(client, underwriter, [dn], "insurer_to_broker", amount, method="bank_transfer", detail={})
    pay = _wait_payment(client, underwriter, p2["paymentId"])
    assert pay["status"] == "confirmed" and pay["payerLabel"] == "ACMA Insurance" and pay["payeeLabel"] == "Savanna Brokers Ltd" and pay["amount"] == amount
    settled = client.get(f"/api/debit-notes/{dn}", headers=broker).json()["data"]
    assert settled["status"] == "settled" and settled["brokerPayout"]["status"] == "paid"
    assert client.post(f"/api/debit-notes/{dn}/payout", json={"amount": 1}, headers=underwriter).json()["error"]["code"] == "ALREADY_PAID"
    assert all(x["leg"] == "customer_to_insurer" for x in client.get("/api/payments", headers=customer).json()["data"])
    assert any(x["id"] == pay["id"] for x in client.get("/api/payments", headers=broker).json()["data"])
    receipt = client.get(f"/api/payments/{pay['id']}/receipt", headers=broker)
    assert receipt.status_code == 200 and receipt.content[:4] == b"%PDF"


def test_an_injected_failure_fails_cleanly_and_the_retry_succeeds(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    _, dn, note = _payable(client, broker, underwriter, customer)
    assert client.put("/api/payments/demo", json={"injectPaymentFailure": True}, headers=broker).status_code == 200
    try:
        first = _pay(client, customer, [dn], "customer_to_insurer", note["grossAmount"])
        failed = _wait_payment(client, customer, first["paymentId"])
        assert failed["status"] == "failed" and "No money has left your account" in failed["failureReason"]
        run = client.get(f"/api/workflows/runs/{first['requestId']}", headers=customer).json()["data"]
        assert run["status"] == "failed" and run["error"]["stepId"] == "confirm"
        assert client.get(f"/api/policies/{note['policyId']}", headers=customer).json()["data"]["status"] == "pending_payment"
        second = _pay(client, customer, [dn], "customer_to_insurer", note["grossAmount"])
        assert second["paymentId"] != first["paymentId"]
        assert _wait_payment(client, customer, second["paymentId"])["status"] == "confirmed"
    finally:
        client.put("/api/payments/demo", json={"injectPaymentFailure": False}, headers=broker)


def test_reconciliation_and_resolving_an_exception(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    rec = client.get("/api/payments/reconciliation", headers=underwriter).json()["data"]
    assert set(rec["counts"]) >= {"matched", "pending", "exception", "failed"} and len(rec["trend"]) == 14
    assert rec["unmatched"], "the seed leaves a pending match so the queue is not empty"
    pid = rec["unmatched"][0]["id"]
    assert client.post(f"/api/payments/{pid}/resolve-exception", json={"action": "match", "note": ""}, headers=underwriter).json()["error"]["code"] == "NOTE_REQUIRED"
    r = client.post(f"/api/payments/{pid}/resolve-exception", json={"action": "match", "note": "Matched to the HDFC statement line"}, headers=underwriter)
    assert r.status_code == 200 and r.json()["data"]["reconciliation"]["status"] == "matched"
    assert client.get("/api/payments/reconciliation", headers=customer).status_code == 403


def test_commission_plus_net_is_gross_on_every_debit_note(client: TestClient, broker: Headers, underwriter: Headers) -> None:
    for h in (broker, underwriter):
        notes = client.get("/api/debit-notes", headers=h).json()["data"]
        assert notes
        for n in notes:
            assert n["commission"] + n["netAmount"] == n["grossAmount"], n["id"]

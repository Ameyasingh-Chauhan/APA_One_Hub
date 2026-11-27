"""docs/04 §8 on the Indian model: the customer's premium and APA's payout settle a debit note, and the payout plus APA's share
reconcile to the gross premium.

The detailed payment behaviour (idempotency, failures, receipts, reconciliation) lives in test_phase7.py; this file holds the
invariants, checked across the policy, its debit note and the money that moved."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.test_phase6 import _restore_config  # noqa: F401  (autouse fixture: restores config after each test)
from tests.test_phase7 import _pay, _payable, _wait_payment

Headers = dict[str, str]


def test_policy_debit_note_and_payments_reconcile(client: TestClient, broker: Headers, underwriter: Headers) -> None:
    notes = {n["policyId"]: n for n in client.get("/api/debit-notes", headers=broker).json()["data"]}
    policies = client.get("/api/policies", headers=broker).json()["data"]
    items = policies["items"] if isinstance(policies, dict) else policies
    checked = 0
    for p in items:
        full = client.get(f"/api/policies/{p['id']}", headers=broker).json()["data"]
        gross, commission, net = full.get("grossPremium"), full.get("commission"), full.get("netToInsurer")
        if None in (gross, commission, net):
            continue
        assert net + commission == gross, p["id"]
        n = notes.get(p["id"])
        if n:
            # APA may set a payout different from the suggestion; the split still adds up to the same gross.
            assert n["grossAmount"] == gross and n["commission"] + n["netAmount"] == gross, p["id"]
            if n["brokerPayout"]["status"] == "pending":
                assert n["commission"] == commission, p["id"]
        checked += 1
    assert checked, "no policy carried its premium split"


def test_premium_and_payout_settle_the_debit_note(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    _, dn, note = _payable(client, broker, underwriter, customer)
    leg1 = _wait_payment(client, customer, _pay(client, customer, [dn], "customer_to_insurer", note["grossAmount"])["paymentId"])
    full = client.get(f"/api/debit-notes/{dn}", headers=underwriter).json()["data"]
    payout = full["brokerPayout"]["effective"]
    leg2 = _wait_payment(client, underwriter, _pay(client, underwriter, [dn], "insurer_to_broker", payout, method="bank_transfer", detail={})["paymentId"])
    assert leg1["status"] == leg2["status"] == "confirmed"
    done = client.get(f"/api/debit-notes/{dn}", headers=broker).json()["data"]
    assert leg1["amount"] - leg2["amount"] == done["netAmount"]                   # APA keeps exactly its share
    assert done["status"] == "settled" and done["customerLeg"]["status"] == "paid" and done["brokerPayout"]["status"] == "paid"

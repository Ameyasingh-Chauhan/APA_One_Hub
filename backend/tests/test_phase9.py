"""Phase 9: the customer's own pages. Home (actions, tracker, policies, activity), threads with unread counts, documents, the profile
with masked identifiers and an audited reveal, notification preferences honoured by notify(), and the contact-change OTP."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.services import notification_service
from app.store.json_store import get_store

Headers = dict[str, str]


def test_home_is_for_the_customer_and_speaks_plainly(client: TestClient, customer: Headers, broker: Headers) -> None:
    assert client.get("/api/me/home", headers=broker).status_code == 403
    h = client.get("/api/me/home", headers=customer).json()["data"]
    assert {"actions", "tracker", "policies", "activity", "counts"} <= set(h)
    kinds = {a["kind"] for a in h["actions"]}
    assert "quote" in kinds                                              # seed: SUB-2026-004122 waits on Ameya's quote
    assert h["tracker"] and h["tracker"]["now"] and len(h["tracker"]["steps"]) >= 5
    assert all(p["status"] in ("active", "pending_payment") for p in h["policies"]) and h["counts"]["activePolicies"] >= 1
    text = str(h).lower()
    for word in ("underwriting_pool", "ocr", "gate ", "confidence", "debit note"):
        assert word not in text, word


def test_threads_list_and_mark_read(client: TestClient, customer: Headers, broker: Headers) -> None:
    case = client.get("/api/cases?pageSize=50", headers=customer).json()["data"]["items"][0]["id"]
    assert client.post(f"/api/cases/{case}/messages", json={"body": "Your documents look good.", "channel": "customer"}, headers=broker).status_code == 200
    rows = client.get("/api/me/threads", headers=customer).json()["data"]
    t = next(r for r in rows if r["id"] == case)
    assert t["unread"] >= 1 and t["last"]["body"] == "Your documents look good." and t["last"]["mine"] is False
    assert client.post(f"/api/me/threads/{case}/read", headers=customer).json()["data"]["marked"] >= 1
    assert next(r for r in client.get("/api/me/threads", headers=customer).json()["data"] if r["id"] == case)["unread"] == 0
    assert client.post("/api/me/threads/CLM-26-00867/read", headers=customer).status_code == 403          # another customer's claim


def test_documents_group_issued_receipts_and_uploads(client: TestClient, customer: Headers) -> None:
    d = client.get("/api/me/documents", headers=customer).json()["data"]
    assert set(d) == {"issued", "receipts", "uploaded"}
    assert all(x["label"] != "Debit note" for x in d["issued"])             # it is a premium invoice to the customer


def test_profile_masks_and_reveals_with_an_audit_entry(client: TestClient, customer: Headers) -> None:
    p = client.get("/api/me/profile", headers=customer).json()["data"]
    assert "A003491291Z" not in str(p) and "32145678" not in str(p) and p["kraPinMasked"].startswith("A00")
    assert p["broker"]["name"] == "Savanna Brokers Ltd" and p["vehicles"]
    r = client.post("/api/me/profile/reveal", json={"field": "kraPin"}, headers=customer).json()["data"]
    assert r["value"] == "A003491291Z"
    audit = get_store()._load("audit")  # noqa: SLF001
    assert any(a["action"] == "profile.reveal" for a in audit)


def test_preferences_are_honoured_by_notify(client: TestClient, customer: Headers) -> None:
    prefs = client.get("/api/me/profile", headers=customer).json()["data"]["preferences"]
    prefs["claim"] = {"in_app": True, "email": False, "sms": False}
    assert client.put("/api/me/preferences", json={"preferences": prefs}, headers=customer).status_code == 200
    cust = next(c for c in get_store()._load("customers") if c["id"] == "CUS-1001")  # noqa: SLF001

    class Tx:
        def __init__(self) -> None:
            self.rows: list[dict] = []

        def insert(self, name: str, rec: dict) -> None:
            self.rows.append(rec)

    tx = Tx()
    notification_service.notify(tx, "claim_settled", customer=cust, broker_user_ids=[], href_customer=None, href_broker=None, related=None,  # type: ignore[arg-type]
                                claim="CLM-1", amount="KES 1", receipt="RCP-1", customer_name="A")
    assert [r["channel"] for r in tx.rows] == ["in_app"]
    prefs["claim"] = {"in_app": True, "email": True, "sms": True}
    client.put("/api/me/preferences", json={"preferences": prefs}, headers=customer)


def test_changing_the_phone_needs_the_code(client: TestClient, customer: Headers) -> None:
    assert client.post("/api/me/contact/otp", json={"field": "phone", "value": "12"}, headers=customer).json()["error"]["code"] == "BAD_PHONE"
    r = client.post("/api/me/contact/otp", json={"field": "phone", "value": "0722 123 456"}, headers=customer).json()["data"]
    assert r["sentTo"].endswith("456") and r["demoCode"]
    wrong = "000000" if r["demoCode"] != "000000" else "111111"
    assert client.post("/api/me/contact/verify", json={"field": "phone", "code": wrong}, headers=customer).json()["error"]["code"] == "WRONG_CODE"
    ok = client.post("/api/me/contact/verify", json={"field": "phone", "code": r["demoCode"]}, headers=customer)
    assert ok.status_code == 200 and ok.json()["data"]["phone"] == "+254 722 123 456"
    outbox = [n for n in get_store()._load("notifications") if n.get("channel") == "sms" and "verification code" in n.get("body", "")]  # noqa: SLF001
    assert outbox
    # put it back for the other tests
    r = client.post("/api/me/contact/otp", json={"field": "phone", "value": "0711 555 982"}, headers=customer).json()["data"]
    client.post("/api/me/contact/verify", json={"field": "phone", "code": r["demoCode"]}, headers=customer)

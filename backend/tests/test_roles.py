"""Underwriter and system-admin roles: login, scoping and the admin's acting-as persona."""

from __future__ import annotations

from tests.conftest import LIFE_NEW, MOTOR_NEW  # noqa: F401

from fastapi.testclient import TestClient

Headers = dict[str, str]


def _me(client: TestClient, h: Headers) -> dict:
    return client.get("/api/auth/me", headers=h).json()["data"]


def test_four_demo_tiles(client: TestClient) -> None:
    tiles = client.get("/api/auth/demo-users").json()["data"]
    assert [t["username"] for t in tiles] == ["Santosh Kute", "Ameya Chauhan", "Piraji", "Sushil"]
    assert {t["primaryRole"] for t in tiles} == {"broker", "customer", "underwriter", "admin"}


def test_primary_roles(client: TestClient, broker: Headers, underwriter: Headers, admin: Headers) -> None:
    assert _me(client, broker)["primaryRole"] == "broker"
    assert _me(client, underwriter)["primaryRole"] == "underwriter"
    assert _me(client, admin)["primaryRole"] == "admin"
    assert "underwriter" not in _me(client, broker)["roles"]


def test_underwriter_only_sees_submitted_cases(client: TestClient, underwriter: Headers, broker: Headers) -> None:
    all_cases = client.get("/api/cases?pageSize=200", headers=broker).json()["data"]["items"]
    uw_cases = client.get("/api/cases?pageSize=200", headers=underwriter).json()["data"]["items"]
    assert uw_cases, "seed has cases with the underwriter"
    assert len(uw_cases) < len(all_cases)
    pre = next(c for c in all_cases if c["status"] in ("draft", "ocr_review", "submitted_to_broker"))
    r = client.get(f"/api/cases/{pre['id']}", headers=underwriter)
    assert r.status_code == 403


def test_underwriter_cannot_use_broker_actions(client: TestClient, underwriter: Headers) -> None:
    r = client.post("/api/cases", json={"businessType": "new_business", "customerId": "CUS-1001", **MOTOR_NEW}, headers=underwriter)
    assert r.status_code == 403


def test_admin_acts_as_each_persona(client: TestClient, admin: Headers) -> None:
    def cases(persona: str | None) -> list[dict]:
        h = {**admin, **({"X-Acting-As": persona} if persona else {})}
        return client.get("/api/cases?pageSize=200", headers=h).json()["data"]["items"]

    everything, as_broker, as_uw, as_customer = cases(None), cases("broker"), cases("underwriter"), cases("customer")
    assert len(everything) >= len(as_broker) > 0
    assert 0 < len(as_uw) < len(as_broker)
    assert all(c["customerId"] == "CUS-1001" for c in as_customer)
    # Acting as a customer, broker-only actions are refused: personas are real, not cosmetic.
    r = client.post("/api/cases/extract-all", headers={**admin, "X-Acting-As": "customer"})
    assert r.status_code in (403, 404, 405)


def test_acting_as_header_ignored_for_non_admins(client: TestClient, customer: Headers) -> None:
    r = client.get("/api/cases", headers={**customer, "X-Acting-As": "broker"})
    assert all(c["customerId"] == "CUS-1001" for c in r.json()["data"]["items"])


def test_flow_b_quote_comes_after_underwriting() -> None:
    """Flow B: proposal -> underwriting -> final quote (broker, customer) -> issuance. No quote before underwriting."""
    from app.services import case_state as cs

    assert "quote_preparation" not in cs.STATES
    assert cs.can_move("ocr_review", "proposal_review")
    assert not cs.can_move("ocr_review", "awaiting_customer_quote")
    assert cs.can_move("proposal_review", "underwriting_pool")
    assert cs.can_move("underwriting_review", "quote_review")      # accept -> final quote
    assert cs.can_move("awaiting_checker", "quote_review")
    assert cs.can_move("quote_review", "awaiting_customer_quote")
    assert cs.can_move("awaiting_customer_quote", "pushing_to_core")  # customer accepts -> core -> policy
    assert not cs.can_move("underwriting_review", "pushing_to_core")
    assert cs.STATES["underwriting_review"]["gate"] == 4 and cs.STATES["quote_review"]["gate"] == 5
    assert cs.STATES["issuance_review"]["actor"] == "underwriter"
    steps = [s["key"] for s in cs.CUSTOMER_STEPS]
    assert steps.index("with_insurer") < steps.index("your_quote") < steps.index("issuing")
    # every status the machine references exists
    for st, d in cs.STATES.items():
        assert all(n in cs.STATES for n in d["next"]), st


def test_underwriter_sees_quote_stage_cases(client: TestClient, underwriter: Headers) -> None:
    items = client.get("/api/cases?pageSize=200", headers=underwriter).json()["data"]["items"]
    statuses = {c["status"] for c in items}
    assert "awaiting_customer_quote" in statuses
    assert not statuses & {"draft", "ocr_review", "proposal_review", "submitted_to_broker"}

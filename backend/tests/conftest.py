"""Shared fixtures. The app is exercised through a real TestClient against a throwaway, freshly
seeded data directory, with Vertex disabled: no test ever touches the network."""

from __future__ import annotations

import io
import json
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import settings
from app.main import app
from app.store import json_store

Headers = dict[str, str]


@pytest.fixture(scope="session")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    data = tmp_path_factory.mktemp("apa-data")
    settings.data_dir = str(data)
    settings.google_application_credentials = str(data / "no-such-key.json")   # → fallback mode, no network
    json_store._store = None
    with TestClient(app) as c:
        yield c
    json_store._store = None


# What an applicant declares before uploading anything: the class of vehicle and the cover, or the plan and the sum assured.
MOTOR_NEW = {"vehicle": {"vehicleType": "four_wheeler"}, "requestedCover": {"type": "comprehensive", "sumInsured": 1850000}}
LIFE_NEW = {"life": {"planType": "term", "sumAssured": 3000000}}


def _login(client: TestClient, user: str, pw: str) -> Headers:
    r = client.post("/api/auth/login", json={"username": user, "password": pw}).json()
    return {"Authorization": f"Bearer {r['data']['token']}"}


@pytest.fixture(scope="session")
def broker(client: TestClient) -> Headers:
    return _login(client, "Santosh Kute", "123")


@pytest.fixture(scope="session")
def customer(client: TestClient) -> Headers:
    return _login(client, "Ameya Chauhan", "1234")


def make_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 220), (240, 236, 220)).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def new_case(client: TestClient, broker: Headers) -> Callable[..., str]:
    """Factory: a draft case for a customer, created by the broker."""
    def make(customer_id: str = "CUS-1001") -> str:
        r = client.post("/api/cases", json={"businessType": "new_business", "customerId": customer_id, **MOTOR_NEW}, headers=broker).json()
        assert r["ok"], r
        return str(r["data"]["id"])
    return make


@pytest.fixture
def upload(client: TestClient, broker: Headers) -> Callable[..., dict[str, Any]]:
    def go(case_id: str, filename: str = "logbook_KDJ483S.png", data: bytes | None = None,
           headers: Headers | None = None) -> dict[str, Any]:
        r = client.post(f"/api/cases/{case_id}/documents", files=[("files", (filename, data or make_png()))],
                        headers=headers or broker).json()
        assert r["ok"], r
        return dict(r["data"]["documents"][0])
    return go


def wait_run(client: TestClient, headers: Headers, request_id: str) -> dict[str, Any]:
    """Consume the SSE stream to its terminal event, then return the persisted run."""
    with client.stream("GET", f"/api/stream/workflow/{request_id}", headers=headers) as s:
        for line in s.iter_lines():
            if line.startswith("data:") and json.loads(line[5:])["type"] in ("complete", "error"):
                break
    return dict(client.get(f"/api/workflows/runs/{request_id}", headers=headers).json()["data"])


@pytest.fixture(scope="session")
def underwriter(client: TestClient) -> Headers:
    return _login(client, "Piraji", "12")


@pytest.fixture(scope="session")
def admin(client: TestClient) -> Headers:
    return _login(client, "Sushil", "11")

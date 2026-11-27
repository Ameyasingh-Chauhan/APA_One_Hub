"""Phase 10: the dashboards, parameterised reports and export, the document repository, the integration map and its test calls,
service requests, and Administration (the rating editor changes the next quote; config editors; audit; Outbox; users; core)."""

from __future__ import annotations

import io
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings
from app.store import json_store
from tests.conftest import wait_run

Headers = dict[str, str]


def test_broker_dashboard_counts_real_data(client: TestClient, broker: Headers, customer: Headers) -> None:
    assert client.get("/api/reports/dashboard", headers=customer).status_code in (401, 403)
    d = client.get("/api/reports/dashboard", headers=broker).json()["data"]
    assert len(d["trend"]) == 12 and [f["key"] for f in d["funnel"]] == ["intake", "extracted", "underwriting", "quoted", "issued", "paid"]
    counts = [f["count"] for f in d["funnel"]]
    assert counts == sorted(counts, reverse=True) and counts[0] == len(d["rows"])            # a funnel only narrows
    assert {k["key"] for k in d["kpis"]} >= {"submissions", "turnaround", "ftc", "accuracy", "premium"}
    assert sum(m["count"] for m in d["coverMix"]) == len(d["policyRows"])
    assert d["sla"]["total"] == d["sla"]["onTrack"] + d["sla"]["atRisk"] + d["sla"]["breached"]
    life = client.get("/api/reports/dashboard?product=LIFE", headers=broker).json()["data"]
    assert all(r["product"] == "LIFE" for r in life["rows"])


def test_insurer_dashboard(client: TestClient, underwriter: Headers) -> None:
    d = client.get("/api/reports/insurer", headers=underwriter).json()["data"]
    assert len(d["decisions"]) == 12 and len(d["premium"]) == 12 and d["brokers"]
    assert {k["key"] for k in d["kpis"]} >= {"pending", "acceptance", "premium", "claimsPaid"}


def test_reports_run_and_export(client: TestClient, broker: Headers) -> None:
    cat = client.get("/api/reports/catalogue", headers=broker).json()["data"]
    assert {c["key"] for c in cat} == {"submissions", "turnaround", "approvals", "production", "claims", "collections"}
    for c in cat:
        r = client.get(f"/api/reports/run/{c['key']}", headers=broker).json()["data"]
        assert r["columns"] and isinstance(r["rows"], list)
    f = client.get("/api/reports/run/production?status=active&product=MOTOR_PRIVATE", headers=broker).json()["data"]
    assert all(r["status"] == "active" and r["product"] == "MOTOR_PRIVATE" for r in f["rows"])
    csv = client.get("/api/reports/export/production?format=csv", headers=broker)
    assert csv.status_code == 200 and csv.content.startswith(b"\xef\xbb\xbfPolicy,")
    xl = client.get("/api/reports/export/production?format=xlsx", headers=broker)
    assert xl.status_code == 200 and xl.content[:2] == b"PK"
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(xl.content)).active
    assert ws["A4"].value == "Policy" and ws.max_row >= 5
    assert client.get("/api/reports/run/nope", headers=broker).json()["error"]["code"] == "UNKNOWN_REPORT"


def test_document_repository(client: TestClient, broker: Headers) -> None:
    d = client.get("/api/reports/documents", headers=broker).json()["data"]
    assert d["rows"] and all(r["dmsRef"].startswith("DMS/") for r in d["rows"])
    assert {"submitted", "generated"} >= {r["source"] for r in d["rows"]}
    gen = client.get("/api/reports/documents?kind=generated", headers=broker).json()["data"]
    assert all(r["source"] == "generated" for r in gen["rows"])


def test_integration_map_and_a_test_call(client: TestClient, broker: Headers) -> None:
    s = client.get("/api/integration/systems", headers=broker).json()["data"]
    ids = {x["id"] for x in s["systems"]}
    assert {"VERTEX_AI", "APAG_CORE", "PAYMENT_GATEWAY", "DMS"} <= ids
    before = next(x for x in s["systems"] if x["id"] == "DMS")["calls"]
    r = client.post("/api/integration/test/DMS", headers=broker).json()["data"]
    run = wait_run(client, broker, r["requestId"])
    assert run["status"] == "completed" and run["result"]["simulated"] is True
    after = next(x for x in client.get("/api/integration/systems", headers=broker).json()["data"]["systems"] if x["id"] == "DMS")["calls"]
    assert after == before + 1
    v = client.post("/api/integration/test/VERTEX_AI", headers=broker).json()["data"]
    assert wait_run(client, broker, v["requestId"])["status"] == "failed"              # no Vertex in tests: the test says so, honestly
    assert client.post("/api/integration/test/NOPE", headers=broker).status_code == 422
    assert "active" in client.get("/api/integration/live", headers=broker).json()["data"]


def test_service_request_lifecycle(client: TestClient, broker: Headers) -> None:
    t = client.post("/api/tickets", json={"category": "correction", "subject": "Wrong engine number", "description": "The schedule shows the wrong engine number.",
                                          "relatedType": "policy", "relatedId": "P/MP/26/00408"}, headers=broker).json()["data"]
    tid = t["id"]
    assert t["status"] == "open" and t["sla"]["state"] in ("on_track", "at_risk")
    assert client.post(f"/api/tickets/{tid}/reply", json={"body": "Checking with underwriting", "internal": True}, headers=broker).json()["data"]["status"] == "open"
    assert client.post(f"/api/tickets/{tid}/reply", json={"body": "We are on it"}, headers=broker).json()["data"]["status"] == "in_progress"
    assert client.post(f"/api/tickets/{tid}/assign", json={"team": "underwriting"}, headers=broker).json()["data"]["assignedTeam"] == "underwriting"
    assert client.post(f"/api/tickets/{tid}/close", json={"satisfaction": 5}, headers=broker).json()["error"]["code"] == "NOT_RESOLVED"
    assert client.post(f"/api/tickets/{tid}/resolve", json={"note": ""}, headers=broker).json()["error"]["code"] == "NOTE_REQUIRED"
    assert client.post(f"/api/tickets/{tid}/resolve", json={"note": "Endorsement issued with the right engine number"}, headers=broker).json()["data"]["status"] == "resolved"
    closed = client.post(f"/api/tickets/{tid}/close", json={"satisfaction": 5}, headers=broker).json()["data"]
    assert closed["status"] == "closed" and closed["satisfaction"] == 5 and closed["canReopen"]
    assert client.post(f"/api/tickets/{tid}/reopen", json={"note": "Still wrong on the certificate"}, headers=broker).json()["data"]["status"] == "reopened"
    assert any(x["id"] == tid for x in client.get("/api/tickets", headers=broker).json()["data"])


def test_changing_a_base_rate_changes_the_next_quote(client: TestClient, broker: Headers) -> None:
    r = client.get("/api/admin/rating", headers=broker).json()["data"]
    # The worked example is a 1197 cc car, 3 years old: the OD rate for 1000-1500 cc, up to 5 years.
    path = "odRates.four_wheeler.bands.1.rates.0"
    base = next(f for g in r["groups"] for rule in g["rules"] if rule["id"] == "MP-RATE-01" for f in rule["fields"] if f["path"] == path)
    new = round(base["value"] + 0.01, 10)
    total = r["example"]["totalPayable"]
    p = client.post("/api/admin/rating/preview", json={"edits": {"MP-RATE-01": {path: new}}}, headers=broker).json()["data"]
    assert p["edited"]["totalPayable"] > p["current"]["totalPayable"] == total and p["changes"][0]["after"] == new
    assert client.put("/api/admin/rating", json={"edits": {"MP-RATE-01": {path: new}}, "reason": ""}, headers=broker).json()["error"]["code"] == "REASON_REQUIRED"
    rules_path = Path(settings.data_dir) / "rules.json"
    keep = rules_path.read_text(encoding="utf-8")
    try:
        saved = client.put("/api/admin/rating", json={"edits": {"MP-RATE-01": {path: new}}, "reason": "Q4 repricing"}, headers=broker).json()["data"]
        assert saved["example"]["totalPayable"] > total and saved["version"] != r["version"]
        rule = next(x for x in json.loads(rules_path.read_text(encoding="utf-8"))["rules"] if x["id"] == "MP-RATE-01")
        assert rule["basis"]["odRates"]["four_wheeler"]["bands"][1]["rates"][0] == new
        assert client.post("/api/admin/rating/preview", json={"edits": {"MP-RATE-01": {path: 4}}}, headers=broker).json()["error"]["code"] == "BAD_VALUE"
    finally:
        rules_path.write_text(keep, encoding="utf-8")
        json_store.get_store().invalidate()


def test_config_editors_audit_outbox_users_core(client: TestClient, broker: Headers, admin: Headers) -> None:
    p = Path(settings.data_dir) / "config.json"
    keep = p.read_text(encoding="utf-8")
    try:
        t = client.put("/api/admin/config/thresholds", json={"completenessIsHardGate": True, "claimAuthorityLimit": 300000}, headers=broker).json()["data"]
        assert t["completenessIsHardGate"] is True and t["claimAuthorityLimit"] == 300000
        assert client.put("/api/admin/config/thresholds", json={"confidenceBlockBelow": 0.95}, headers=broker).json()["error"]["code"] == "BAD_VALUE"
        assert client.put("/api/admin/config/thresholds", json={"nope": 1}, headers=broker).json()["error"]["code"] == "UNKNOWN_SETTING"
        assert client.put("/api/admin/config/ai", json={}, headers=broker).json()["error"]["code"] == "NOT_EDITABLE"
        cfg = client.get("/api/admin/config", headers=broker).json()["data"]
        items = list(reversed(cfg["checklists"]["CLAIM"]))
        items[0] = {**items[0], "required": not items[0]["required"]}
        c = client.put("/api/admin/config/checklists", json={"CLAIM": items}, headers=broker).json()["data"]
        assert [i["key"] for i in c["CLAIM"]] == [i["key"] for i in items]
    finally:
        p.write_text(keep, encoding="utf-8")
        json_store.get_store().invalidate()
    a = client.get("/api/admin/audit?action=config", headers=broker).json()["data"]
    assert a and all(x["action"].startswith("config") for x in a)
    ob = client.get("/api/admin/outbox", headers=broker).json()["data"]
    assert all(x["channel"] in ("email", "sms") for x in ob)
    us = client.get("/api/admin/users", headers=admin).json()["data"]
    assert len(us) >= 4 and all("password" not in u for u in us)
    assert client.patch("/api/admin/users/USR-001", json={"active": False}, headers=admin).json()["error"]["code"] == "DEMO_ACCOUNT"
    assert client.patch("/api/admin/users/USR-001", json={"active": False}, headers=broker).status_code == 403
    core = client.get("/api/admin/core", headers=broker).json()["data"]
    assert set(core["counts"]) == {"submissions", "certificates", "claims", "receipts"}


def test_insurer_threads(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    assert client.get("/api/reports/threads", headers=customer).status_code in (401, 403)
    rows = client.get("/api/reports/threads", headers=underwriter).json()["data"]
    assert rows and all({"caseId", "count", "unread", "lastAt"} <= set(r) for r in rows)
    dated = [r["lastAt"] for r in rows if r["lastAt"]]
    assert dated == sorted(dated, reverse=True)                                   # newest conversation first
    assert all(r["lastAt"] is None for r in rows[len(dated):])                    # cases with no message follow
    assert client.get("/api/reports/threads", headers=broker).status_code == 200

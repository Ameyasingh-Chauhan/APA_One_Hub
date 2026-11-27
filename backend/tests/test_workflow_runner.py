"""The workflow runner: the start → requestId → progress events → result contract (docs/04 §3)."""

from __future__ import annotations

from tests.conftest import LIFE_NEW, MOTOR_NEW  # noqa: F401

import asyncio
import json
from typing import Any

import pytest

from app.workflows import runner
from app.workflows.registry import REGISTRY
from app.workflows.runner import RunContext, WorkflowDef


async def _ok(ctx: RunContext, payload: dict[str, Any]) -> None:
    await ctx.step("a", detail="first")
    await ctx.system("DMS", "calling")
    await ctx.log("info", "hello")
    await ctx.item("doc-1", "read", pages=2)
    await ctx.progress("a", 0.5, "halfway")
    await ctx.done("a")
    await ctx.step("b")
    await ctx.done("b", detail="second")
    ctx.result = {"answer": payload.get("n", 0) + 1}


async def _fail(ctx: RunContext, payload: dict[str, Any]) -> None:
    await ctx.step("a")
    await ctx.done("a")
    await ctx.step("b")
    await ctx.fail("b", "X_FAILED", "The core said no.", True)


async def _boom(ctx: RunContext, payload: dict[str, Any]) -> None:
    await ctx.step("a")
    raise ValueError("secret internal detail")


async def _hang(ctx: RunContext, payload: dict[str, Any]) -> None:
    await ctx.step("a")
    await asyncio.sleep(3600)


_STEPS = [{"id": "a", "label": "Step A", "description": "first"}, {"id": "b", "label": "Step B", "description": "second"}]
for wid, fn in (("T-OK", _ok), ("T-FAIL", _fail), ("T-BOOM", _boom), ("T-HANG", _hang)):
    REGISTRY[wid] = WorkflowDef(wid, f"Test {wid}", "case", _STEPS, fn)


@pytest.fixture(scope="module")
def cid(client, broker) -> str:
    """Runs are scoped through the entity they act on, so they need a real case."""
    return str(client.post("/api/cases", json={"businessType": "new_business", "customerId": "CUS-1001", **MOTOR_NEW},
                           headers=broker).json()["data"]["id"])


def start(client, cid: str, wid: str, **kw: Any) -> dict[str, Any]:
    return client.portal.call(lambda: runner.start(wid, entity_type="case", entity_id=cid, payload=kw.pop("payload", {}),
                                                   user_id="USR-001", **kw))


def events(client, broker, rid: str) -> list[dict[str, Any]]:
    out = []
    with client.stream("GET", f"/api/stream/workflow/{rid}", headers=broker) as s:
        for line in s.iter_lines():
            if line.startswith("data:"):
                out.append(json.loads(line[5:]))
                if out[-1]["type"] in ("complete", "error"):
                    break
    return out


def test_start_returns_immediately_with_all_steps_pending(client, cid):
    run = start(client, cid, "T-OK")
    assert run["id"].startswith("AE-") and run["correlationId"]
    assert [s["id"] for s in run["steps"]] == ["a", "b"] and {s["status"] for s in run["steps"]} == {"pending"}


def test_events_follow_the_work_and_are_persisted(client, broker, cid):
    run = start(client, cid, "T-OK", payload={"n": 41})
    evs = events(client, broker, run["id"])
    kinds = [(e["type"], e.get("stepId") or e.get("itemId") or e.get("system")) for e in evs]
    assert kinds[0] == ("step", "a") and ("system", "DMS") in kinds and ("item", "doc-1") in kinds
    assert [e["status"] for e in evs if e["type"] == "step" and e["stepId"] == "a"][0] == "running"
    assert evs[-1] == {**evs[-1], "type": "complete", "result": {"answer": 42}}
    assert [e["seq"] for e in evs] == sorted(e["seq"] for e in evs)
    rec = client.get(f"/api/workflows/runs/{run['id']}", headers=broker).json()["data"]
    assert rec["status"] == "completed" and rec["result"] == {"answer": 42} and "DMS" in rec["systemsTouched"]
    # the demo step floor: even instant steps stay visible
    assert all(s["status"] == "done" and s["durationMs"] >= 290 for s in rec["steps"])
    assert any(lg["message"] == "hello" for lg in rec["logs"])


def test_late_subscriber_replays_the_whole_run(client, broker, cid):
    run = start(client, cid, "T-OK")
    first = events(client, broker, run["id"])
    again = events(client, broker, run["id"])          # connects after the run has finished
    assert [e["type"] for e in again] == [e["type"] for e in first]
    assert again[-1]["type"] == "complete"


def test_failed_step_keeps_completed_steps_and_can_be_retried(client, broker, cid):
    run = start(client, cid, "T-FAIL", payload={"force": True})
    evs = events(client, broker, run["id"])
    assert evs[-1]["type"] == "error" and evs[-1]["code"] == "X_FAILED" and evs[-1]["recoverable"] is True
    rec = client.get(f"/api/workflows/runs/{run['id']}", headers=broker).json()["data"]
    assert rec["status"] == "failed" and [(s["id"], s["status"]) for s in rec["steps"]] == [("a", "done"), ("b", "failed")]
    r = client.post(f"/api/workflows/runs/{run['id']}/retry", headers=broker).json()["data"]
    retried = client.get(f"/api/workflows/runs/{r['requestId']}", headers=broker).json()["data"]
    assert retried["retryOf"] == run["id"] and retried["retryCount"] == 1
    assert retried["payload"]["force"] is False and retried["payload"]["retry"] is True   # `force` is never inherited


def test_unhandled_exception_fails_safely(client, broker, cid):
    run = start(client, cid, "T-BOOM")
    evs = events(client, broker, run["id"])
    assert evs[-1]["type"] == "error" and evs[-1]["code"] == "INTERNAL_ERROR"
    assert "secret internal detail" not in json.dumps(evs)       # no internals leak to the UI
    rec = client.get(f"/api/workflows/runs/{run['id']}", headers=broker).json()["data"]
    assert rec["status"] == "failed" and rec["steps"][0]["status"] == "failed"


def test_idempotency_key_returns_the_existing_run(client, cid):
    a = start(client, cid, "T-OK", idempotency_key="SUB-TEST:ok:1")
    b = start(client, cid, "T-OK", idempotency_key="SUB-TEST:ok:1")
    c = start(client, cid, "T-OK", idempotency_key="SUB-TEST:ok:2")
    assert a["id"] == b["id"] and a["id"] != c["id"]


def test_watchdog_fails_a_stalled_run(client, broker, cid):
    run = start(client, cid, "T-HANG")
    deadline = 0
    while deadline < 40 and client.get(f"/api/workflows/runs/{run['id']}", headers=broker).json()["data"]["steps"][0]["status"] != "running":
        client.portal.call(lambda: asyncio.sleep(0.05))
        deadline += 1
    assert client.portal.call(lambda: runner.sweep_stalled(0)) >= 1
    rec = client.get(f"/api/workflows/runs/{run['id']}", headers=broker).json()["data"]
    assert rec["status"] == "failed" and rec["error"]["code"] == "WORKFLOW_STALLED" and rec["error"]["recoverable"] is True


def test_unknown_workflow_is_a_404(client, broker):
    r = client.post("/api/workflows/NOPE/start", json={"entityId": "x", "entityType": "other"}, headers=broker)
    assert r.status_code == 404


@pytest.mark.parametrize("wid", ["WF-01", "WF-02", "WF-03"])
def test_phase3_workflows_are_registered_with_their_steps(wid):
    assert wid in REGISTRY and REGISTRY[wid].steps
    assert REGISTRY["WF-02"].steps[0]["id"] == "upload" and REGISTRY["WF-02"].steps[-1]["id"] == "score"

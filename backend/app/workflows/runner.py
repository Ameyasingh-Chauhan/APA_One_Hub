"""The workflow runner (docs/04 §3) — the single door into every simulated AutomationEdge
workflow. Same call shape as a real one:  start() → requestId → progress events → result.

    run = await runner.start("WF-02", entity_type="case", entity_id=..., payload={...}, user_id=...)
    # HTTP returns immediately; the handler runs as an asyncio.Task.
    # Progress is published to an in-process bus and recorded on the run; the SSE endpoint
    # replays everything already recorded first, so a late subscriber sees the whole run.

Handlers receive a `RunContext` (`ctx.step/progress/system/log/item/done/fail`, `ctx.result`).
`ctx.done()` enforces the demo step floor so a step that completes in 20 ms is still visible —
the ONLY place an artificial delay is allowed (floor is `config.demo.stepFloorMs`).
"""

from __future__ import annotations

import asyncio
import copy
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from app.core import ApiError, NotFound, get_context, iso_now, to_iso, utc_now
from app.store.counters import next_ref
from app.store.json_store import get_store

log = logging.getLogger("apa.workflow")

IDEMPOTENCY_WINDOW = timedelta(minutes=10)
STALL_SECONDS = 120
WATCHDOG_INTERVAL = 10
KEEP_LIVE = 200

Rec = dict[str, Any]
Handler = Callable[["RunContext", Rec], Awaitable[None]]
FailureHook = Callable[[Rec, Rec], Awaitable[None]]


class WorkflowStepFailed(Exception):
    """Raised by ctx.fail(): the run stops, keeps the steps completed so far, and shows Retry."""

    def __init__(self, step_id: str, code: str, message: str, recoverable: bool = True) -> None:
        super().__init__(message)
        self.step_id, self.code, self.message, self.recoverable = step_id, code, message, recoverable


@dataclass(frozen=True)
class WorkflowDef:
    id: str
    name: str
    entity_type: str
    steps: list[Rec]                       # [{id, label, description, systems}]
    handler: Handler
    on_failure: FailureHook | None = None


@dataclass
class LiveRun:
    record: Rec
    events: list[Rec] = field(default_factory=list)
    subscribers: list[asyncio.Queue[Rec]] = field(default_factory=list)
    task: asyncio.Task[None] | None = None
    last_event_at: float = field(default_factory=time.monotonic)
    finished: asyncio.Event = field(default_factory=asyncio.Event)
    last_persist: float = 0.0


_LIVE: dict[str, LiveRun] = {}


def _registry() -> dict[str, WorkflowDef]:
    from app.workflows.registry import REGISTRY
    return REGISTRY


async def step_floor_ms() -> int:
    cfg = (await get_store().read("config")).get("demo", {})
    return int(cfg.get("stepFloorMs", 300))


# ---------------------------------------------------------------------------
# Context handed to handlers
# ---------------------------------------------------------------------------

class RunContext:
    def __init__(self, live: LiveRun, definition: WorkflowDef) -> None:
        self._live = live
        self._def = definition
        self.result: Rec = {}
        self._started: dict[str, float] = {}

    @property
    def request_id(self) -> str:
        return self._live.record["id"]

    @property
    def correlation_id(self) -> str:
        return self._live.record["correlationId"]

    @property
    def user_id(self) -> str | None:
        return self._live.record["triggeredBy"]

    def _step(self, step_id: str) -> Rec:
        for s in self._live.record["steps"]:
            if s["id"] == step_id:
                return s
        raise KeyError(f"workflow {self._def.id} has no step '{step_id}'")

    async def step(self, step_id: str, label: str | None = None, detail: str | None = None) -> None:
        s = self._step(step_id)
        s.update(status="running", startedAt=iso_now(), detail=detail, warning=None)
        if label:
            s["label"] = label
        self._started[step_id] = time.monotonic()
        await _publish(self._live, {"type": "step", "stepId": step_id, "status": "running", "progress": 0.0,
                                    "label": s["label"], "detail": detail})
        await _persist(self._live, force=True)

    async def progress(self, step_id: str, fraction: float, detail: str | None = None) -> None:
        s = self._step(step_id)
        if detail is not None:
            s["detail"] = detail
        await _publish(self._live, {"type": "step", "stepId": step_id, "status": "running",
                                    "progress": round(max(0.0, min(1.0, fraction)), 3), "label": s["label"],
                                    "detail": s.get("detail")})

    async def done(self, step_id: str, detail: str | None = None, warning: str | None = None) -> None:
        floor = await step_floor_ms()
        elapsed = (time.monotonic() - self._started.get(step_id, time.monotonic())) * 1000
        if floor > elapsed:
            await asyncio.sleep((floor - elapsed) / 1000)
        s = self._step(step_id)
        dur = int((time.monotonic() - self._started.get(step_id, time.monotonic())) * 1000)
        s.update(status="done", durationMs=dur)
        if detail is not None:
            s["detail"] = detail
        if warning:
            s["warning"] = warning
        ev: Rec = {"type": "step", "stepId": step_id, "status": "done", "durationMs": dur, "progress": 1.0,
                   "label": s["label"], "detail": s.get("detail")}
        if warning:
            ev["warning"] = warning
        await _publish(self._live, ev)
        await _persist(self._live, force=True)

    def set_systems(self, step_id: str, systems: list[str]) -> None:
        """Name the systems a step touches when that is only known at run time (a test call to one chosen system)."""
        self._step(step_id)["systems"] = list(systems)

    def heartbeat(self, step_id: str, label: str, every: float = 8.0) -> "_Heartbeat":
        """While a long call runs (a model thinking for a minute), publish the real elapsed time every few seconds, so the screen
        shows the step is alive and the watchdog does not end it. It reports time, never invented progress."""
        return _Heartbeat(self, step_id, label, every)

    async def fail(self, step_id: str, code: str, message: str, recoverable: bool = True) -> None:
        raise WorkflowStepFailed(step_id, code, message, recoverable)

    async def system(self, system: str, state: str) -> None:
        touched = self._live.record["systemsTouched"]
        if system not in touched:
            touched.append(system)
        await _publish(self._live, {"type": "system", "system": system, "state": state})

    async def log(self, level: str, message: str) -> None:
        entry = {"at": iso_now(), "level": level, "message": message}
        self._live.record["logs"].append(entry)
        await _publish(self._live, {"type": "log", **entry})

    async def item(self, item_id: str, status: str, **data: Any) -> None:
        """A per-item update inside a step (e.g. one document in a batch) — drives the
        per-file cards on the extraction pipeline and the classification chips."""
        await _publish(self._live, {"type": "item", "itemId": item_id, "status": status, "data": data})


class _Heartbeat:
    def __init__(self, ctx: RunContext, step_id: str, label: str, every: float) -> None:
        self.ctx, self.step_id, self.label, self.every = ctx, step_id, label, every
        self._task: asyncio.Task[None] | None = None

    async def _beat(self) -> None:
        t0 = time.monotonic()
        while True:
            await asyncio.sleep(self.every)
            s = self.ctx._step(self.step_id)  # noqa: SLF001
            await _publish(self.ctx._live, {"type": "step", "stepId": self.step_id, "status": "running", "label": s["label"],  # noqa: SLF001
                                            "detail": f"{self.label} · {int(time.monotonic() - t0)} s", "heartbeat": True})

    async def __aenter__(self) -> "_Heartbeat":
        self._task = asyncio.create_task(self._beat())
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._task:
            self._task.cancel()


# ---------------------------------------------------------------------------
# Bus, persistence
# ---------------------------------------------------------------------------

async def _publish(live: LiveRun, event: Rec) -> None:
    event = {**event, "seq": len(live.events), "at": iso_now()}
    live.events.append(event)
    live.last_event_at = time.monotonic()
    for q in list(live.subscribers):
        q.put_nowait(event)


async def _persist(live: LiveRun, force: bool = False) -> None:
    now = time.monotonic()
    if not force and now - live.last_persist < 0.25:
        return
    live.last_persist = now
    rec = copy.deepcopy(live.record)
    async with get_store().transaction(["workflow_runs"]) as tx:
        if tx.try_get("workflow_runs", rec["id"]):
            tx.replace("workflow_runs", rec["id"], rec)
        else:
            tx.insert("workflow_runs", rec)


def _evict() -> None:
    done = [rid for rid, lr in _LIVE.items() if lr.finished.is_set()]
    for rid in done[:-KEEP_LIVE] if len(done) > KEEP_LIVE else []:
        _LIVE.pop(rid, None)


# ---------------------------------------------------------------------------
# start / execute / retry
# ---------------------------------------------------------------------------

async def start(workflow_id: str, *, entity_type: str, entity_id: str, payload: Rec, user_id: str | None,
                idempotency_key: str | None = None, retry_of: str | None = None, retry_count: int = 0) -> Rec:
    definition = _registry().get(workflow_id)
    if definition is None:
        raise NotFound("WORKFLOW_UNKNOWN", f"No workflow '{workflow_id}'")
    store = get_store()

    if idempotency_key:
        cutoff = to_iso(utc_now() - IDEMPOTENCY_WINDOW)
        for r in await store.read("workflow_runs"):
            if (r.get("idempotencyKey") == idempotency_key and r["status"] in ("queued", "running", "completed")
                    and r["startedAt"] >= cutoff):
                return r

    ctx = get_context()
    now = iso_now()
    async with store.transaction(["workflow_runs", "counters"]) as tx:
        rid = next_ref(tx, "workflowRun")
        record: Rec = {
            "id": rid, "workflowId": definition.id, "workflowName": definition.name, "correlationId": ctx.correlation_id,
            "idempotencyKey": idempotency_key, "entityType": entity_type, "entityId": entity_id, "triggeredBy": user_id,
            "status": "queued", "startedAt": now, "finishedAt": None, "durationMs": None,
            "steps": [{"id": s["id"], "label": s["label"], "description": s.get("description"), "systems": s.get("systems", []),
                       "status": "pending", "startedAt": None, "durationMs": None, "detail": None} for s in definition.steps],
            "systemsTouched": [], "logs": [], "result": None, "error": None, "retryCount": retry_count,
            "retryOf": retry_of, "payload": payload,
        }
        tx.insert("workflow_runs", record)
    live = LiveRun(record=record)
    _LIVE[rid] = live
    live.task = asyncio.create_task(_execute(live, definition), name=f"workflow-{rid}")
    log.info("started %s %s for %s %s [correlation %s]", definition.id, rid, entity_type, entity_id, ctx.correlation_id)
    return copy.deepcopy(record)


async def _execute(live: LiveRun, definition: WorkflowDef) -> None:
    rec = live.record
    ctx = RunContext(live, definition)
    t0 = time.monotonic()
    rec["status"] = "running"
    await _persist(live, force=True)
    try:
        await definition.handler(ctx, rec["payload"])
        rec.update(status="completed", result=ctx.result, error=None)
        terminal: Rec = {"type": "complete", "result": ctx.result}
    except WorkflowStepFailed as e:
        _mark_failed(rec, e.step_id, e.code, e.message, e.recoverable)
        terminal = {"type": "error", "code": e.code, "message": e.message, "recoverable": e.recoverable, "stepId": e.step_id}
    except asyncio.CancelledError:
        # The watchdog marks a stalled run `failed` before cancelling it: don't overwrite that.
        if rec["status"] == "running":
            rec.update(status="cancelled")
        raise
    except Exception as e:  # noqa: BLE001 — never leave a run "running" forever
        running = next((s["id"] for s in rec["steps"] if s["status"] == "running"), None)
        log.exception("workflow %s failed [correlation %s]", rec["id"], rec["correlationId"])
        msg = f"Something went wrong inside this step ({type(e).__name__}). It can be retried."
        _mark_failed(rec, running, "INTERNAL_ERROR", msg, True)
        terminal = {"type": "error", "code": "INTERNAL_ERROR", "message": msg, "recoverable": True, "stepId": running}
    finally:
        rec["finishedAt"] = iso_now()
        rec["durationMs"] = int((time.monotonic() - t0) * 1000)

    if rec["status"] == "failed" and definition.on_failure:
        try:
            await definition.on_failure(rec, rec["payload"])
        except Exception:  # noqa: BLE001
            log.exception("on_failure hook for %s raised", rec["id"])
    await _persist(live, force=True)
    await _publish(live, terminal)
    live.finished.set()
    _evict()


def _mark_failed(rec: Rec, step_id: str | None, code: str, message: str, recoverable: bool) -> None:
    for s in rec["steps"]:
        if s["id"] == step_id and s["status"] != "done":
            s["status"] = "failed"
            s["detail"] = message
    rec.update(status="failed", error={"code": code, "message": message, "recoverable": recoverable, "stepId": step_id})
    rec["logs"].append({"at": iso_now(), "level": "error", "message": message})


async def retry(request_id: str, user_id: str | None) -> Rec:
    old = await get_run(request_id)
    if old["status"] not in ("failed", "cancelled"):
        raise ApiError("RUN_NOT_RETRYABLE", "Only a failed run can be retried.", 409)
    # A retry resumes: documents already read successfully are served from the per-document cache, so only
    # what failed is re-read. (`force` — "read everything again" — is an explicit choice, never inherited.)
    payload = {**old["payload"], "retry": True, "force": False}
    return await start(old["workflowId"], entity_type=old["entityType"], entity_id=old["entityId"], payload=payload,
                       user_id=user_id, retry_of=old["id"], retry_count=old.get("retryCount", 0) + 1)


async def get_run(request_id: str) -> Rec:
    live = _LIVE.get(request_id)
    if live:
        return copy.deepcopy(live.record)
    return await get_store().get("workflow_runs", request_id)


# ---------------------------------------------------------------------------
# Streaming (SSE) with replay
# ---------------------------------------------------------------------------

def _synthesize_events(rec: Rec) -> list[Rec]:
    """Rebuild a plausible event history from a persisted record (server restarted since)."""
    evs: list[Rec] = []
    for s in rec.get("steps", []):
        if s["status"] in ("running", "done", "failed"):
            evs.append({"type": "step", "stepId": s["id"], "status": "running", "progress": 0.0, "label": s["label"],
                        "detail": s.get("detail")})
        if s["status"] == "done":
            evs.append({"type": "step", "stepId": s["id"], "status": "done", "durationMs": s.get("durationMs"), "progress": 1.0,
                        "label": s["label"], "detail": s.get("detail")})
    for system in rec.get("systemsTouched", []):
        evs.append({"type": "system", "system": system, "state": "done"})
    evs += [{"type": "log", **lg} for lg in rec.get("logs", [])]
    if rec["status"] == "completed":
        evs.append({"type": "complete", "result": rec.get("result")})
    elif rec["status"] in ("failed", "cancelled"):
        e = rec.get("error") or {}
        evs.append({"type": "error", "code": e.get("code", "FAILED"), "message": e.get("message", "The run failed"),
                    "recoverable": e.get("recoverable", True), "stepId": e.get("stepId")})
    return [{**e, "seq": i} for i, e in enumerate(evs)]


async def subscribe(request_id: str):  # noqa: ANN201 — async generator of event dicts
    """Yield every recorded event, then live ones, until the run ends."""
    live = _LIVE.get(request_id)
    if live is None:
        rec = await get_store().get("workflow_runs", request_id)
        for ev in _synthesize_events(rec):
            yield ev
        return
    q: asyncio.Queue[Rec] = asyncio.Queue()
    live.subscribers.append(q)
    try:
        sent = 0
        for ev in list(live.events):
            sent = ev["seq"] + 1
            yield ev
            if ev["type"] in ("complete", "error"):
                return
        while True:
            ev = await q.get()
            if ev["seq"] < sent:
                continue
            yield ev
            if ev["type"] in ("complete", "error"):
                return
    finally:
        if q in live.subscribers:
            live.subscribers.remove(q)


# ---------------------------------------------------------------------------
# Watchdog
# ---------------------------------------------------------------------------

async def sweep_stalled(stall_seconds: float = STALL_SECONDS) -> int:
    """Fail any running run that has emitted nothing for `stall_seconds`. Returns how many."""
    now = time.monotonic()
    n = 0
    for rid, live in list(_LIVE.items()):
        if live.finished.is_set() or live.record["status"] != "running":
            continue
        if now - live.last_event_at > stall_seconds:
            log.error("workflow %s stalled for %ds, failing it", rid, stall_seconds)
            if live.task:
                live.task.cancel()
            running = next((s["id"] for s in live.record["steps"] if s["status"] == "running"), None)
            msg = "This step stopped responding and was ended automatically. It can be retried."
            _mark_failed(live.record, running, "WORKFLOW_STALLED", msg, True)
            live.record["finishedAt"] = iso_now()
            await _persist(live, force=True)
            await _publish(live, {"type": "error", "code": "WORKFLOW_STALLED", "message": msg, "recoverable": True,
                                  "stepId": running})
            live.finished.set()
            n += 1
    return n


async def watchdog_loop() -> None:
    """Nothing is left "running" forever."""
    while True:
        try:
            await asyncio.sleep(WATCHDOG_INTERVAL)
            await sweep_stalled()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("watchdog iteration failed")


async def recover_orphans() -> int:
    """At startup: any run recorded as queued/running belonged to a process that died."""
    n = 0
    async with get_store().transaction(["workflow_runs"]) as tx:
        for r in tx.read("workflow_runs"):
            if r["status"] in ("queued", "running"):
                _mark_failed(r, next((s["id"] for s in r["steps"] if s["status"] == "running"), None), "SERVER_RESTARTED",
                             "The server restarted while this ran. It can be retried.", True)
                r["finishedAt"] = r["finishedAt"] or iso_now()
                n += 1
        if n:
            tx.mark_dirty("workflow_runs")
    return n

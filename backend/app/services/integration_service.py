"""The system integration map (docs/05 §9 tab 4): per-system statistics from the workflow runs, the live activity, and test calls."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from app.ai.vertex_client import status as vertex_status
from app.store.json_store import get_store
from app.workflows import runner
from app.workflows.wf00_test import SYSTEMS

Rec = dict[str, Any]
LABEL = {"VERTEX_AI": "Vertex AI · Gemini", "APAG_CORE": "APAG Core", "DMS": "Document store", "PAYMENT_GATEWAY": "Payment gateway", "DMVIC": "DMVIC",
         "RATING_ENGINE": "Rating engine", "MAIL": "Mail", "SMS": "SMS"}
ROLE = {"VERTEX_AI": "Reads documents, drafts wording, checks the figures", "APAG_CORE": "The insurer's system of record",
        "DMS": "Stores every document and generated PDF", "PAYMENT_GATEWAY": "M-PESA, bank and card payments", "DMVIC": "Motor certificate register",
        "RATING_ENGINE": "Prices every quote from the rule book", "MAIL": "Email notifications", "SMS": "Text notifications"}


async def systems() -> Rec:
    store = get_store()
    today = date.today().isoformat()
    stats: dict[str, Rec] = {s: {"id": s, "label": LABEL[s], "role": ROLE[s], "calls": 0, "callsToday": 0, "ok": 0, "failed": 0, "latency": [],
                                 "lastCallAt": None, "lastWorkflow": None} for s in SYSTEMS}
    runs = await store.read("workflow_runs")
    for r in runs:
        for st in r.get("steps", []):
            for s in st.get("systems") or []:
                if s not in stats or st.get("status") not in ("done", "failed"):
                    continue
                e = stats[s]
                e["calls"] += 1
                at = st.get("startedAt") or r.get("startedAt")
                if (at or "")[:10] == today:
                    e["callsToday"] += 1
                e["ok" if st["status"] == "done" else "failed"] += 1
                if st.get("durationMs"):
                    e["latency"].append(int(st["durationMs"]))
                if at and (e["lastCallAt"] is None or at > e["lastCallAt"]):
                    e["lastCallAt"], e["lastWorkflow"] = at, f"{r['workflowId']} · {r['workflowName']}"
    for n in await store.read("notifications"):
        ch = {"email": "MAIL", "sms": "SMS"}.get(n.get("channel") or "")
        if not ch:
            continue
        e = stats[ch]
        e["calls"] += 1
        e["ok"] += 1
        if (n.get("createdAt") or "")[:10] == today:
            e["callsToday"] += 1
        if e["lastCallAt"] is None or n["createdAt"] > e["lastCallAt"]:
            e["lastCallAt"], e["lastWorkflow"] = n["createdAt"], "Notification"
    out = []
    for e in stats.values():
        lat = sorted(e.pop("latency"))
        total = e["ok"] + e["failed"]
        out.append({**e, "avgLatencyMs": int(sum(lat) / len(lat)) if lat else None, "p95LatencyMs": lat[int(len(lat) * 0.95) - 1] if len(lat) >= 5 else None,
                    "successRate": round(e["ok"] / total, 4) if total else None,
                    "mode": ("live" if vertex_status()["enabled"] else "fallback") if e["id"] == "VERTEX_AI" else "simulated"})
    return {"asOf": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "systems": out, "vertex": vertex_status()}


async def live() -> Rec:
    """What is running right now and which systems it is touching; the last few system events."""
    active = []
    calling: set[str] = set()
    feed = []
    for rid, lr in list(runner._LIVE.items()):  # noqa: SLF001 — the runner owns the live state; this is a read
        rec = lr.record
        for ev in lr.events[-12:]:
            if ev.get("type") == "system":
                feed.append({"at": ev["at"], "system": ev["system"], "state": ev["state"], "runId": rid, "workflow": rec["workflowId"]})
        if rec["status"] != "running":
            continue
        step = next((s for s in rec["steps"] if s["status"] == "running"), None)
        sys_now = {ev["system"] for ev in lr.events if ev.get("type") == "system"} - {ev["system"] for ev in lr.events if ev.get("type") == "system" and ev["state"] != "calling"}
        calling |= sys_now
        active.append({"id": rid, "workflowId": rec["workflowId"], "workflowName": rec["workflowName"], "entityId": rec["entityId"],
                       "step": step["label"] if step else None, "systems": sorted(sys_now), "startedAt": rec["startedAt"]})
    feed.sort(key=lambda f: f["at"], reverse=True)
    return {"active": active, "calling": sorted(calling), "feed": feed[:25]}


async def test(system: str, user_id: str) -> Rec:
    from app.core import ApiError

    if system not in SYSTEMS:
        raise ApiError("UNKNOWN_SYSTEM", f"Choose one of: {', '.join(SYSTEMS)}.", 422)
    run = await runner.start("WF-00", entity_type="system", entity_id=system, payload={"system": system}, user_id=user_id)
    return {"requestId": run["id"], "workflowId": "WF-00", "steps": [{k: s.get(k) for k in ("id", "label", "description", "systems")} for s in run["steps"]]}

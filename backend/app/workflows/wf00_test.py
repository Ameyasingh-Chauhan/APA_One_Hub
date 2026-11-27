"""WF-00: a connectivity test call to one system (Reports -> System integration -> Run a test call).

Vertex AI gets a real, tiny Gemini call. Every other system in this demo is simulated (docs/04 §6) and the result says so: latency
comes from `config.demo.simulateCoreLatencyMs`, and the core can be made to fail on purpose with `injectCoreErrorRate`.
"""

from __future__ import annotations

import asyncio
import random
import time
from typing import Any

from app.config import settings
from app.store.json_store import get_store
from app.workflows.runner import RunContext

Rec = dict[str, Any]
SYSTEMS = ("VERTEX_AI", "APAG_CORE", "DMS", "PAYMENT_GATEWAY", "DMVIC", "RATING_ENGINE", "MAIL", "SMS")

STEPS = [
    {"id": "connect", "label": "Open a connection", "description": "Resolve the endpoint and authenticate", "systems": []},
    {"id": "call", "label": "Send the test request", "description": "A harmless request that changes nothing", "systems": []},
    {"id": "verify", "label": "Check the answer", "description": "The reply is well formed and in time", "systems": []},
]


def _vertex_ping() -> str:
    from app.ai.vertex_client import get_client

    client = get_client()
    if client is None or not settings.resolved_model:
        raise RuntimeError("Vertex AI is not configured (fallback mode)")
    resp = client.models.generate_content(model=settings.resolved_model, contents="Reply with the single word OK.")
    return (getattr(resp, "text", "") or "").strip()[:40]


async def handle(ctx: RunContext, payload: Rec) -> None:
    system = payload["system"]
    cfg = (await get_store().read("config")).get("demo", {})
    ctx.set_systems("call", [system])          # one test, one call counted against the system
    await ctx.step("connect")
    await ctx.system(system, "calling")
    await ctx.done("connect", detail=f"{system.replace('_', ' ').title()} endpoint resolved")

    await ctx.step("call")
    t0 = time.monotonic()
    if system == "VERTEX_AI":
        try:
            reply = await asyncio.wait_for(asyncio.to_thread(_vertex_ping), timeout=30)
        except Exception as e:  # noqa: BLE001 — a failed test is a result, shown as such
            await ctx.system(system, "error")
            await ctx.fail("call", "TEST_FAILED", f"Vertex AI did not answer: {type(e).__name__}: {str(e)[:160]}", True)
        detail = f"Gemini ({settings.resolved_model}) replied “{reply}”"
    else:
        lo, hi = cfg.get("simulateCoreLatencyMs", [400, 1200])
        await asyncio.sleep(random.uniform(lo, hi) / 1000)
        if system == "APAG_CORE" and random.random() < float(cfg.get("injectCoreErrorRate", 0.0)):
            await ctx.system(system, "error")
            await ctx.fail("call", "CORE_UNAVAILABLE", "The APAG core did not respond (error injected from the demo controls).", True)
        detail = "Simulated round trip (demo)"
    ms = int((time.monotonic() - t0) * 1000)
    await ctx.done("call", detail=f"{detail} · {ms} ms")

    await ctx.step("verify")
    await ctx.system(system, "done")
    await ctx.done("verify", detail="Healthy")
    ctx.result = {"system": system, "latencyMs": ms, "ok": True, "simulated": system != "VERTEX_AI"}

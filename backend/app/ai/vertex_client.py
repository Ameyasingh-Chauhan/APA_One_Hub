"""Vertex AI (Gemini) client and model resolution (docs/04 §4, CLAUDE.md "Gemini model").

Resolution order, logged at startup:  GEMINI_MODEL → each fallback → stub extractor.

Never logs, returns or prints the key file contents — only its presence and project id.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any

from app.config import settings
from app.core import iso_now

log = logging.getLogger("apa.vertex")

_client: Any = None
PROBE_TIMEOUT_MS = 20000
RESOLVE_BUDGET_S = 60


def _project_from_key() -> str | None:
    try:
        with settings.credentials_path.open("r", encoding="utf-8") as f:
            return json.load(f).get("project_id")
    except (OSError, ValueError):
        return None


def get_client() -> Any:
    """The shared genai client, or None when Vertex is disabled."""
    return _client if settings.vertex_enabled else None


def _resolve_sync() -> dict[str, Any]:
    global _client
    report: dict[str, Any] = {"tried": [], "resolved": None, "error": None}
    key = settings.credentials_path
    if not key.exists():
        report["error"] = f"key file not found at {key.name}"
        return report
    project = settings.gcp_project_id or _project_from_key()
    if not project:
        report["error"] = "no project id in .env or key file"
        return report
    settings.resolved_project = project
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(key)
    try:
        from google import genai
        from google.genai import types
    except ImportError as e:  # pragma: no cover
        report["error"] = f"google-genai not installed ({e})"
        return report

    try:
        client = genai.Client(vertexai=True, project=project, location=settings.gcp_location,
                              http_options=types.HttpOptions(timeout=PROBE_TIMEOUT_MS))
    except Exception as e:  # noqa: BLE001 — any client construction failure means fallback
        report["error"] = f"client init failed: {type(e).__name__}"
        return report

    # Diagnostic model list, written once on first run.
    models_file = settings.data_path / "_vertex_models.json"
    if not models_file.exists():
        try:
            ids = []
            for i, m in enumerate(client.models.list(config={"query_base": True})):
                ids.append(str(getattr(m, "name", "")).split("/")[-1])
                if i > 400:
                    break
            gemini = sorted({i for i in ids if "gemini" in i})
            models_file.parent.mkdir(parents=True, exist_ok=True)
            models_file.write_text(json.dumps({"listedAt": iso_now(), "project": project,
                                               "location": settings.gcp_location, "gemini": gemini,
                                               "all": sorted(set(ids))}, indent=2), encoding="utf-8")
            log.info("vertex model list: %d models (%d gemini) written to _vertex_models.json", len(ids), len(gemini))
            if gemini:
                log.info("vertex gemini models available: %s", ", ".join(gemini))
        except Exception as e:  # noqa: BLE001
            log.warning("vertex model list unavailable (%s) — continuing with probe calls", type(e).__name__)

    clients: dict[str, Any] = {settings.gcp_location: client}
    for model in settings.model_chain:
        for loc in settings.location_chain:
            try:
                if loc not in clients:
                    clients[loc] = genai.Client(vertexai=True, project=project, location=loc,
                                                http_options=types.HttpOptions(timeout=PROBE_TIMEOUT_MS))
                clients[loc].models.generate_content(
                    model=model, contents="ping",
                    config=types.GenerateContentConfig(max_output_tokens=8, temperature=0.0),
                )
                report["tried"].append({"model": model, "location": loc, "ok": True})
                report["resolved"], report["location"] = model, loc
                _client = genai.Client(vertexai=True, project=project, location=loc,
                                       http_options=types.HttpOptions(timeout=settings.vertex_timeout_seconds * 1000))
                return report
            except Exception as e:  # noqa: BLE001
                raw = str(e).splitlines()[0] if str(e) else type(e).__name__
                msg = raw.split(".")[0][:80]  # e.g. "404 NOT_FOUND" — keep the log readable
                report["tried"].append({"model": model, "location": loc, "ok": False, "error": msg})
    report["error"] = "no model in the chain responded"
    return report


async def resolve() -> dict[str, Any]:
    """Resolve the model once. Sets settings.vertex_enabled / resolved_model / vertex_status."""
    try:
        report = await asyncio.wait_for(asyncio.to_thread(_resolve_sync), timeout=RESOLVE_BUDGET_S)
    except TimeoutError:
        report = {"tried": [], "resolved": None, "error": f"resolution exceeded {RESOLVE_BUDGET_S}s"}
    if report.get("resolved"):
        settings.vertex_enabled = True
        settings.resolved_model = report["resolved"]
        settings.resolved_location = report.get("location")
        settings.vertex_status = "enabled"
    else:
        settings.vertex_enabled = False
        settings.resolved_model = None
        settings.vertex_status = f"disabled — {report.get('error')}"
    return report


def status() -> dict[str, Any]:
    return {
        "enabled": settings.vertex_enabled,
        "status": settings.vertex_status,
        "model": settings.resolved_model,
        "requestedModel": settings.gemini_model,
        "project": settings.resolved_project,
        "location": settings.resolved_location or settings.gcp_location,
        "mode": "vertex" if settings.vertex_enabled else "fallback",
    }

"""ACMA One Hub — FastAPI entry point."""

from __future__ import annotations

import asyncio
import logging
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.ai import vertex_client
from app.config import PROJECT_ROOT, settings
from app.core import ApiError, RequestContext, new_correlation_id, ok, set_context
from app.routers import admin, auth, cases, claims, customers, me, reports, documents, gates, payments, policies, products, proposal, shell, underwriting
from app.routers import workflows as workflows_router
from app.store.json_store import get_store
from app.store.seed import build_seed, needs_seed
from app.workflows import runner

# The Windows console defaults to cp1252; force UTF-8 so the banner's dashes/arrows print.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except (AttributeError, ValueError):
        pass
for _noisy in ("httpx", "httpx2", "google_genai.models"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s  %(message)s",
                    datefmt="%H:%M:%S")
log = logging.getLogger("apa")
STARTED = time.time()


def _banner(counts: dict[str, int], report: dict[str, Any]) -> str:
    v = vertex_client.status()
    if v["enabled"]:
        vline = f"ENABLED  project {v['project']}  model {v['model']}  ({v['location']})"
        if v["model"] != settings.gemini_model:
            vline += f"  — requested {settings.gemini_model} unavailable, fell back"
    else:
        vline = f"DISABLED — fallback extractor in use  ({report.get('error')})"
    logo = "found" if (PROJECT_ROOT / "frontend" / "public" / "automationedge-logo.png").exists() else "MISSING"
    return "\n".join([
        "",
        "ACMA One Hub backend",
        f"  data dir .......... {settings.data_dir}  ({counts['cases']} cases, {counts['policies']} policies, "
        f"{counts['claims']} claims, {counts['debit_notes']} debit notes, {counts['payments']} payments, "
        f"{counts['tickets']} tickets loaded)",
        f"  vertex ............ {vline}",
        f"  model chain ....... {' → '.join(settings.model_chain)} → stub extractor",
        f"  automationedge logo {logo}",
        f"  demo mode ......... {'ON' if settings.demo_mode else 'OFF'}",
        "",
    ])


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    data = settings.data_path
    if needs_seed(data):
        log.info("data dir is empty — seeding demo data")
        build_seed(data)
    store = get_store()
    store.load_all()
    if not settings.credentials_path.exists():
        log.warning("vertex-key.json not found at %s — running in fallback mode", settings.credentials_path)
    report = await vertex_client.resolve()
    for t in report.get("tried", []):
        log.info("vertex probe %-18s @ %-12s %s", t["model"], t.get("location", ""),
                 "OK" if t["ok"] else f"unavailable ({t.get('error')})")
    log.info(_banner(store.counts(), report))
    orphans = await runner.recover_orphans()
    if orphans:
        log.warning("marked %d interrupted workflow run(s) as failed (server restarted)", orphans)
    watchdog = asyncio.create_task(runner.watchdog_loop(), name="workflow-watchdog")
    try:
        yield
    finally:
        watchdog.cancel()
        try:
            await watchdog
        except asyncio.CancelledError:
            pass


app = FastAPI(title="ACMA One Hub", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Correlation-Id"],
)


@app.middleware("http")
async def correlation(request: Request, call_next):  # noqa: ANN001, ANN201
    cid = request.headers.get("x-correlation-id") or new_correlation_id()
    set_context(RequestContext(correlation_id=cid, ip=request.client.host if request.client else None))
    response = await call_next(request)
    response.headers["X-Correlation-Id"] = cid
    return response


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"ok": False, "error": {"code": code, "message": message}})


@app.exception_handler(ApiError)
async def api_error(_: Request, exc: ApiError) -> JSONResponse:
    return _err(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(p) for p in first.get("loc", []) if p not in ("body", "query", "path"))
    msg = f"{where}: {first.get('msg', 'invalid value')}" if where else first.get("msg", "Invalid request")
    return _err(422, "VALIDATION_ERROR", msg)


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "HTTP_ERROR")
    return _err(exc.status_code, code, str(exc.detail))


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:
    cid = request.headers.get("x-correlation-id", "-")
    log.exception("unhandled error on %s %s [correlation %s]", request.method, request.url.path, cid)
    return _err(500, "INTERNAL_ERROR",
                f"Something went wrong on our side. Please retry. (reference {cid})")


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return ok({
        "status": "ok",
        "vertex": vertex_client.status(),
        "dataCounts": get_store().counts(),
        "uptime": round(time.time() - STARTED, 1),
        "demoMode": settings.demo_mode,
    })


app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(shell.router)
app.include_router(cases.router)
app.include_router(documents.router)
app.include_router(workflows_router.router)
app.include_router(customers.router)
app.include_router(products.router)
app.include_router(gates.router)
app.include_router(proposal.router)
app.include_router(underwriting.router)
app.include_router(policies.router)
app.include_router(payments.router)
app.include_router(claims.router)
app.include_router(me.router)
app.include_router(reports.router)

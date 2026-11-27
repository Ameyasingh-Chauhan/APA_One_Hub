"""`run_prompt` — the single door to Gemini.

Every AI call in the app goes through here, so every call:
  * is a named, versioned prompt from `app/ai/prompts/` (never inline text);
  * is schema-constrained (`response_schema`), so output is parsed JSON;
  * gets the shared system preamble and, when the prompt cites rules, a reference pack;
  * retries 429/5xx/timeouts with exponential backoff (never 400/403/404);
  * recovers once from a truncated response by doubling the output budget;
  * is validated (optional hook — the rationale contract) with one corrective retry;
  * writes one `ai_outputs` record (prompt id + version, model, rule-book version,
    latency, tokens, rationale status) — what the UI's "Why?" drawer reads.

Personal data: `ai_outputs` stores an input *summary* and, for extraction prompts, a compact
result summary; the raw model response goes to `data/_raw/` (gitignored, purged on reset).
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
from google.genai import errors, types

from app.ai import prompt_loader, schemas
from app.ai.context import CATEGORIES, build_reference_pack
from app.ai.validators import RationaleError
from app.ai.vertex_client import get_client
from app.config import settings
from app.core import get_context, iso_now
from app.store.counters import next_ref
from app.store.json_store import get_store

log = logging.getLogger("apa.ai")

RETRYABLE_HTTP = {408, 429, 500, 502, 503, 504}
NETWORK_ERROR_NAMES = {"ReadError", "WriteError", "ConnectError", "ConnectTimeout", "ReadTimeout", "WriteTimeout", "PoolTimeout",
                       "RemoteProtocolError", "LocalProtocolError", "NetworkError", "TransportError", "TimeoutException",
                       "SSLError", "ClosedResourceError", "BrokenResourceError", "IncompleteRead"}
BACKOFF_S = (1.0, 2.5, 5.0)
MAX_TOKENS_CEILING = 32768


class AiUnavailable(Exception):
    """Vertex is disabled or a call failed after retries. Callers decide: fall back or stop."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class AiResult:
    data: dict[str, Any]
    record_id: str
    prompt_id: str
    prompt_version: str
    model: str
    latency_ms: int
    tokens: dict[str, int]
    rationale_status: str = "n/a"
    rule_ids: list[str] = field(default_factory=list)


_sem: asyncio.Semaphore | None = None


def _semaphore(limit: int) -> asyncio.Semaphore:
    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(max(1, limit))
    return _sem


def thinking_config(model: str, level: str) -> types.ThinkingConfig | None:
    """Gemini 3.x takes a thinking *level*; 2.5 takes a token *budget*."""
    level = level.lower()
    if model.startswith("gemini-3"):
        return types.ThinkingConfig(thinking_level=types.ThinkingLevel[level.upper()])
    if model.startswith("gemini-2.5"):
        return types.ThinkingConfig(thinking_budget={"low": 512, "medium": 2048, "high": 8192}.get(level, 512))
    return None


def _classify_error(e: Exception) -> tuple[str, str, bool]:
    """→ (code, safe message, retryable). Never includes request content."""
    if isinstance(e, errors.APIError):
        code = int(getattr(e, "code", 0) or 0)
        status = str(getattr(e, "status", "") or "")
        if code in RETRYABLE_HTTP:
            return f"VERTEX_{code}", f"Vertex AI returned {code} {status}".strip(), True
        if code in (400, 403, 404):
            return f"VERTEX_{code}", f"Vertex AI rejected the request ({code} {status})".strip(), False
        return f"VERTEX_{code or 'ERROR'}", f"Vertex AI error {code} {status}".strip(), False
    if isinstance(e, (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException)):
        return "VERTEX_TIMEOUT", "The AI service did not respond in time", True
    # The SDK's HTTP stack can raise httpcore/anyio errors that are not httpx subclasses (a connection reset
    # mid-response is an httpcore.ReadError), so recognise network failures by class name as well.
    if any(c.__name__ in NETWORK_ERROR_NAMES for c in type(e).__mro__):
        return "VERTEX_NETWORK", "Could not reach the AI service (network error)", True
    if isinstance(e, (httpx.TransportError, OSError, ConnectionError)):
        return "VERTEX_NETWORK", "Could not reach the AI service (network error)", True
    return "VERTEX_ERROR", f"Unexpected AI error ({type(e).__name__})", False


async def _call_once(client: Any, model: str, contents: list[types.Content], cfg: types.GenerateContentConfig) -> Any:
    return await asyncio.wait_for(
        client.aio.models.generate_content(model=model, contents=contents, config=cfg),
        timeout=settings.vertex_timeout_seconds + 10,
    )


async def run_prompt(
    prompt_id: str,
    *,
    variables: dict[str, Any] | None = None,
    parts: list[types.Part] | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    case_facts: dict[str, Any] | None = None,
    absent_facts: list[str] | None = None,
    input_summary: dict[str, Any] | None = None,
    validator: Callable[[dict[str, Any], list[str]], None] | None = None,
    summarise_result: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    turn: int = 1,
    min_output_tokens: int | None = None,
) -> AiResult:
    """Run one prompt. Raises AiUnavailable when Vertex is off or the call fails after retries."""
    cfg_store = await get_store().read("config")
    demo = cfg_store.get("demo", {})
    ai_cfg = cfg_store.get("ai", {})
    if demo.get("injectVertexFailure"):
        raise AiUnavailable("VERTEX_INJECTED", "AI failure injected from the demo controls")
    client = get_client()
    model = settings.resolved_model
    if client is None or not model:
        raise AiUnavailable("VERTEX_DISABLED", "AI extraction is unavailable (Vertex AI is not configured)")

    prompt = prompt_loader.load(prompt_id)
    variables = dict(variables or {})
    rule_ids_in_pack: list[str] = []
    rule_book_version: str | None = None
    if prompt.uses_reference_pack:
        cats = prompt.rule_categories or CATEGORIES.get(prompt_id, [])
        pack, rule_ids_in_pack, rule_book_version = await build_reference_pack(
            cats, case_facts or {}, absent_facts, mask=not prompt.unmasked)
        variables["reference_pack"] = pack
    rendered = prompt.render(turn=turn, **variables)

    sem = _semaphore(int(ai_cfg.get("maxConcurrentCalls", 3)))
    # The prompt file sets a default thinking level; config.ai.thinking may override it per prompt (a latency tunable).
    thinking_level = str(ai_cfg.get("thinking", {}).get(prompt_id) or prompt.thinking)
    # A caller may raise (never lower) the budget the prompt file sets: e.g. the cross-check's answer grows with the fields.
    max_tokens = max(prompt.max_output_tokens, min_output_tokens or 0)
    user_text = rendered.user
    t0 = time.perf_counter()
    attempt = 0          # transient-error attempts
    corrections = 0      # truncation / validation retries

    while True:
        cfg = types.GenerateContentConfig(
            system_instruction=rendered.system,
            temperature=prompt.temperature,
            max_output_tokens=max_tokens,
            response_mime_type="application/json",
            response_schema=prompt.schema,
            thinking_config=thinking_config(model, thinking_level),
        )
        contents = [types.Content(role="user", parts=[*(parts or []), types.Part.from_text(text=user_text)])]
        try:
            async with sem:
                resp = await _call_once(client, model, contents, cfg)
        except Exception as e:  # noqa: BLE001 — classified below
            code, msg, retryable = _classify_error(e)
            if retryable and attempt < settings.vertex_max_retries:
                delay = BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)]
                attempt += 1
                log.warning("%s: %s — retry %d/%d in %.1fs", prompt_id, msg, attempt, settings.vertex_max_retries, delay)
                await asyncio.sleep(delay)
                continue
            await _record(prompt, model, rule_book_version, entity_type, entity_id, input_summary, rule_ids_in_pack,
                          int((time.perf_counter() - t0) * 1000), {}, error=(code, msg), result=None, raw=None,
                          status="error", thinking=thinking_level)
            raise AiUnavailable(code, msg) from e

        text = getattr(resp, "text", None) or ""
        cand = (getattr(resp, "candidates", None) or [None])[0]
        finish = str(getattr(cand, "finish_reason", "") or "")
        tokens = _tokens(resp)

        # Truncated → one retry with a doubled budget.
        if "MAX_TOKENS" in finish and corrections < 1 and max_tokens < MAX_TOKENS_CEILING:
            corrections += 1
            max_tokens = min(max_tokens * 2, MAX_TOKENS_CEILING)
            log.warning("%s: output truncated — retrying with max_output_tokens=%d", prompt_id, max_tokens)
            continue

        try:
            data = prompt.schema.model_validate(json.loads(text)).model_dump()
        except Exception as e:  # noqa: BLE001 — bad JSON or schema mismatch
            if corrections < 1:
                corrections += 1
                log.warning("%s: response did not parse (%s) — retrying once", prompt_id, type(e).__name__)
                continue
            await _record(prompt, model, rule_book_version, entity_type, entity_id, input_summary, rule_ids_in_pack,
                          int((time.perf_counter() - t0) * 1000), tokens,
                          error=("VERTEX_BAD_RESPONSE", "The AI returned an unreadable response"),
                          result=None, raw=text, status="error", thinking=thinking_level)
            raise AiUnavailable("VERTEX_BAD_RESPONSE", "The AI returned an unreadable response") from e

        if "rationale" in data:
            data["rationale"] = schemas.rationale_to_dicts(data["rationale"])

        status = "n/a"
        if validator is not None:
            try:
                validator(data, rule_ids_in_pack)
                status = "verified"
            except RationaleError as ve:
                if corrections < 2:
                    corrections += 1
                    user_text = (f"{rendered.user}\n\n## Validation error from your previous attempt\n{ve}\n"
                                 "Fix this and return the full JSON again.")
                    log.warning("%s: %s — retrying with the error appended", prompt_id, ve)
                    continue
                status = "unverified"
                log.warning("%s: rationale still invalid after retry — marked unverified", prompt_id)

        latency = int((time.perf_counter() - t0) * 1000)
        rid = await _record(prompt, model, rule_book_version, entity_type, entity_id, input_summary, rule_ids_in_pack,
                            latency, tokens, error=None, result=summarise_result(data) if summarise_result else data,
                            raw=text, status="ok", rationale=data.get("rationale"),
                            rationale_status=status, thinking=thinking_level)
        return AiResult(data=data, record_id=rid, prompt_id=prompt.id, prompt_version=prompt.version, model=model,
                        latency_ms=latency, tokens=tokens, rationale_status=status, rule_ids=rule_ids_in_pack)


def _tokens(resp: Any) -> dict[str, int]:
    um = getattr(resp, "usage_metadata", None)
    if um is None:
        return {}
    return {"input": int(getattr(um, "prompt_token_count", 0) or 0),
            "output": int(getattr(um, "candidates_token_count", 0) or 0),
            "thinking": int(getattr(um, "thoughts_token_count", 0) or 0)}


async def _record(prompt: prompt_loader.Prompt, model: str, rule_book_version: str | None, entity_type: str | None,
                  entity_id: str | None, input_summary: dict[str, Any] | None, rule_ids: list[str], latency_ms: int,
                  tokens: dict[str, int], *, error: tuple[str, str] | None, result: Any, raw: str | None, status: str,
                  rationale: list[dict[str, Any]] | None = None, rationale_status: str = "n/a",
                  thinking: str | None = None) -> str:
    ctx = get_context()
    store = get_store()
    async with store.transaction(["ai_outputs", "counters"]) as tx:
        rid = next_ref(tx, "aiOutput")
        raw_path = None
        rec = {
            "id": rid, "promptId": prompt.id, "promptVersion": prompt.version, "model": model,
            "ruleBookVersion": rule_book_version, "entityType": entity_type, "entityId": entity_id,
            "correlationId": ctx.correlation_id, "temperature": prompt.temperature, "thinking": thinking or prompt.thinking,
            "inputSummary": input_summary or {}, "referencePackRuleIds": rule_ids, "status": status,
            "result": result, "rationale": rationale, "rationaleStatus": rationale_status,
            "latencyMs": latency_ms, "tokens": tokens, "createdAt": iso_now(),
        }
        if error:
            rec["error"] = {"code": error[0], "message": error[1]}
        if raw is not None:
            raw_path = f"_raw/{rid}.json"
            rec["rawResponsePath"] = raw_path
        tx.insert("ai_outputs", rec)
    if raw_path:
        def _write() -> None:
            d = settings.data_path / "_raw"
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{rid}.json").write_text(raw or "", encoding="utf-8")
        await asyncio.to_thread(_write)
    return rid

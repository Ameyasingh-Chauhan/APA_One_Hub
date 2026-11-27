"""The rationale contract (docs/10 §5): every AI output that asserts something must cite rules
that exist, and every number it shows must come from somewhere real.

Applied to each response before it is accepted. A hard failure triggers one retry with the
error appended to the prompt; if that also fails the caller falls back to the engine/static
path and records `rationaleStatus: "unverified"` so the UI can say so honestly.
"""

from __future__ import annotations

import json
import re
from typing import Any

_NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?%?")

# Small integers are positions, counts and step numbers ("position 12", "three of four") —
# not figures that need to trace back to an input. Anything bigger must.
SMALL_INT_MAX = 20


class RationaleError(Exception):
    """A hard validation failure; the message is appended to the retry prompt."""


def _numbers_in(text: str) -> set[str]:
    out: set[str] = set()
    for m in _NUM.findall(text):
        t = m.rstrip("%").replace(",", "")
        out.add(t)
        if "." in t:
            out.add(t.rstrip("0").rstrip("."))
        if m.endswith("%"):
            try:
                out.add(str(float(t) / 100).rstrip("0").rstrip("."))
            except ValueError:
                pass
    return out


def collect_numbers(*sources: Any) -> set[str]:
    """Every number appearing anywhere in the given structures/strings."""
    blob = " ".join(s if isinstance(s, str) else json.dumps(s, default=str, ensure_ascii=False) for s in sources)
    return _numbers_in(blob)


def validate_rationale(
    rationale: list[dict[str, Any]],
    *,
    valid_rule_ids: set[str],
    allowed_numbers: set[str],
    rules_required: bool = True,
    allow_cited_rule_numbers: bool = True,
    allow_derived: bool = False,
) -> None:
    """Raise RationaleError on any hard failure.

    1. `ruleIds` non-empty where required, and every id must exist in the rule book.
    2. Every number in `working` must be derivable from the step's `inputs`, appear in the
       reference pack / supplied material (`allowed_numbers`), or be a small integer.
    """
    if not rationale:
        raise RationaleError("The rationale is empty: at least one step is required.")
    problems: list[str] = []
    pool = _derivation_pool(allowed_numbers) if allow_derived else []
    for s in rationale:
        step = s.get("step", "?")
        ids = s.get("ruleIds") or []
        if rules_required and not ids:
            problems.append(f"step {step} cites no rule id (every assertion must cite one)")
        unknown = [i for i in ids if i not in valid_rule_ids]
        if unknown:
            problems.append(f"step {step} cites unknown rule id(s) {unknown} — only ids in the reference pack exist")
        allowed = allowed_numbers | collect_numbers(s.get("inputs", {}))
        for n in _numbers_in(s.get("working", "")):
            try:
                small = float(n) <= SMALL_INT_MAX
            except ValueError:
                small = False
            if n in allowed or small:
                continue
            if allow_derived and _derivable(n, pool, allowed):
                continue
            problems.append(f"step {step} uses the number {n}, which is not in its inputs or the reference pack")
    if problems:
        raise RationaleError("Validation failed: " + "; ".join(problems) + ".")


def _floats(nums: set[str]) -> list[float]:
    out: set[float] = set()
    for n in nums:
        try:
            out.add(float(n))
        except ValueError:
            continue
    return sorted(out)


def _derivation_pool(allowed: set[str], cap: int = 260) -> list[float]:
    """The numbers a working may legitimately be built from: those in the inputs and the rules. Capped so the pairwise check
    stays fast; the smallest and largest are kept because ratios and rates sit at the extremes."""
    vals = _floats(allowed)
    return vals if len(vals) <= cap else vals[: cap // 2] + vals[-cap // 2:]


def _derivable(n: str, pool: list[float], allowed: set[str]) -> bool:
    """Is `n` a sum, difference, product or quotient of two supplied numbers (a rate times an amount, a ratio of two amounts)?
    Within rounding. This is what 'derivable from the inputs' means: a number computed from the case is not a number from nowhere."""
    try:
        x = float(n)
    except ValueError:
        return False
    tol = max(0.51, abs(x) * 0.002)
    for i, a in enumerate(pool):
        for b in pool[i:]:
            for v in (a + b, abs(a - b), a * b, a * b / 100.0, (a / b) if b else None, (b / a) if a else None, (a / b * 100) if b else None, (b / a * 100) if a else None):
                if v is not None and abs(v - x) <= tol:
                    return True
    return False


def reconcile(engine_total: int, model_total: int) -> dict[str, Any]:
    """Verifier prompts: the model's independent figure must match the engine's to the shilling."""
    return {"engineTotal": engine_total, "modelTotal": model_total, "difference": model_total - engine_total,
            "matches": engine_total == model_total}

"""Sequential human references, generated from `data/counters.json`.

Use `next_ref(tx, kind)` inside a transaction that opened "counters" (so the
reference and the record it names are written together), or `await allocate(kind)`
on its own.
"""

from __future__ import annotations

from collections.abc import Callable

from app.core import utc_now
from app.store.json_store import Tx, get_store

INITIAL_COUNTERS: dict[str, int] = {
    "case": 4127, "policy": 418, "claim": 871, "debitNote": 10932,
    "receipt": 77120, "payment": 5100, "ticket": 320, "quote": 2210,
    "workflowRun": 558120, "aiOutput": 1, "lifePolicy": 41,
}


def _yyyy() -> str:
    return utc_now().strftime("%Y")


def _yy() -> str:
    return utc_now().strftime("%y")


FORMATS: dict[str, Callable[[int], str]] = {
    "case": lambda n: f"SUB-{_yyyy()}-{n:06d}",
    "policy": lambda n: f"P/MP/{_yy()}/{n:05d}",
    "lifePolicy": lambda n: f"P/LF/{_yy()}/{n:05d}",
    "claim": lambda n: f"CLM-{_yy()}-{n:05d}",
    "debitNote": lambda n: f"DN-{_yy()}-{n:05d}",
    "receipt": lambda n: f"RCP-{n:05d}",
    "payment": lambda n: f"PAY-{n:05d}",
    "ticket": lambda n: f"SR-{n:05d}",
    "quote": lambda n: f"QT-{_yy()}-{n:05d}",
    "workflowRun": lambda n: f"AE-{n:06d}",
    "aiOutput": lambda n: f"AIO-{n:05d}",
}


def format_ref(kind: str, n: int) -> str:
    return FORMATS[kind](n)


def next_ref(tx: Tx, kind: str) -> str:
    """Counters hold the *next* number to issue, so the first live case is SUB-YYYY-004127
    (matching the spec's examples); seeded history uses the numbers below each start."""
    if kind not in FORMATS:
        raise KeyError(f"unknown counter '{kind}'")
    counters = dict(tx.read("counters"))
    n = int(counters.get(kind, INITIAL_COUNTERS.get(kind, 1)))
    counters[kind] = n + 1
    tx.set_singleton("counters", counters)
    return format_ref(kind, n)


async def allocate(kind: str) -> str:
    async with get_store().transaction(["counters"]) as tx:
        return next_ref(tx, kind)

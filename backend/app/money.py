"""Money in Indian rupees, everywhere (CLAUDE.md §6): whole rupees, Indian digit grouping (lakh and crore).

    inr(185000)   -> "₹1,85,000"       for screens, notifications, AI prompts and the audit trail
    rs(185000)    -> "Rs. 1,85,000"    for PDFs (the built-in PDF fonts have no ₹ glyph)
    group(185000) -> "1,85,000"
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

CURRENCY = "INR"


def rupees(x: float | Decimal | int) -> int:
    """Round to the nearest rupee, half-up (never banker's rounding on money)."""
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def group(n: Any) -> str:
    """Indian grouping: the last three digits, then pairs. 12345678 -> 1,23,45,678."""
    v = rupees(float(n or 0))
    sign, s = ("-" if v < 0 else ""), str(abs(v))
    if len(s) <= 3:
        return sign + s
    head, tail = s[:-3], s[-3:]
    pairs = []
    while len(head) > 2:
        pairs.insert(0, head[-2:])
        head = head[:-2]
    if head:
        pairs.insert(0, head)
    return sign + ",".join([*pairs, tail])


def inr(n: Any) -> str:
    return f"₹{group(n)}"


def rs(n: Any) -> str:
    return f"Rs. {group(n)}"

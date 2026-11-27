"""Reference-pack assembly and masking (docs/10 §3, `_reference_pack.md`).

The pack is the only source of truth a rule-citing prompt is given: just the rule categories
that call needs, plus the case facts, plus an explicit list of what is *absent*. The rule
book is read from `data/rules.json` on every call, so editing a rule changes what the model
is told at once — the same file the rating engine reads.
"""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

from app.store.json_store import get_store

# Rule categories each prompt needs (from `_reference_pack.md`). Extraction prompts: none.
CATEGORIES: dict[str, list[str]] = {
    "premium_rationale": ["rating", "loading", "discount", "extension", "statutory", "commission"],
    "quote_explainer": ["rating", "extension", "limit", "excess"],
    "risk_assessment": ["underwriting", "loading", "documentation", "limit", "excess"],
    "duplicate_fraud_signals": ["underwriting", "claims"],
    "policy_wording": ["limit", "excess", "extension", "statutory"],
    "certificate_wording": ["limit", "compliance"],
    "claim_validity": ["claims", "excess", "limit", "extension"],
    "claim_settlement_rationale": ["claims", "excess"],
    "claim_document_sufficiency": ["claims", "documentation"],
    "cross_check_fields": ["documentation"],
}


# ---- masking (IN-DPDP-01 data minimisation) ---------------------------------

def mask_pin(v: str) -> str:
    return f"{v[:3]}•••••{v[-3:]}" if len(v) >= 8 else "•••"


def mask_id(v: str) -> str:
    return f"•••{v[-4:]}" if len(v) > 4 else "•••"


def mask_phone(v: str) -> str:
    digits = re.sub(r"\D", "", v)
    return f"+91 ••••• ••{digits[-3:]}" if len(digits) >= 3 else "•••"


def mask_email(v: str) -> str:
    name, _, dom = v.partition("@")
    return f"{name[:1]}•••••@{dom}" if dom else "•••"


_MASKERS = {"kraPin": mask_pin, "nationalId": mask_id, "phone": mask_phone, "email": mask_email,
            "telephone": mask_phone, "registeredOwnerPin": mask_pin}


def mask_facts(obj: Any) -> Any:
    """Recursively mask personal identifiers in case facts."""
    if isinstance(obj, dict):
        return {k: (_MASKERS[k](v) if k in _MASKERS and isinstance(v, str) and v else mask_facts(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [mask_facts(x) for x in obj]
    return obj


# ---- pack ------------------------------------------------------------------

async def load_rules(categories: list[str] | None, product: str = "MOTOR_PRIVATE") -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The rules for one product. A rule with no `product` tag is a Motor rule; `ALL` applies to every product."""
    book = await get_store().read("rules")
    rules = [r for r in book.get("rules", []) if r.get("product", "MOTOR_PRIVATE") in (product, "ALL")]
    if categories:
        rules = [r for r in rules if r.get("category") in categories]
    return book, rules


async def rule_ids() -> set[str]:
    book = await get_store().read("rules")
    return {r["id"] for r in book.get("rules", [])}


async def build_reference_pack(
    categories: list[str],
    case_facts: dict[str, Any],
    absent_facts: list[str] | None = None,
    *,
    mask: bool = True,
    effective_date: date | None = None,
) -> tuple[str, list[str], str]:
    """Return (rendered pack, rule ids included, rule-book version)."""
    product = str(case_facts.get("product") or "MOTOR_PRIVATE")
    book, rules = await load_rules(categories, product)
    version = str(book.get("version", "unknown"))
    facts = mask_facts(case_facts) if mask else case_facts
    product_line = "Life" if product == "LIFE" else "Motor Private"
    lines = [
        "=== REFERENCE PACK ===",
        f"Rule book version: {version}",
        f"Product: {product_line} · Insurer: ACMA Insurance General (APAG) · Jurisdiction: India · Currency: INR (₹)",
        f"Effective date for this assessment: {(effective_date or date.today()).isoformat()}",
        "",
        "--- RULES YOU MAY CITE ---",
    ]
    for r in rules:
        lines += [f"[{r['id']}] ({r['category']})", f"  {r['statement']}",
                  f"  basis:  {json.dumps(r.get('basis', {}), separators=(',', ':'), ensure_ascii=False)}",
                  f"  source: {r.get('source', '')}"]
    lines += [
        "",
        "These are the only rules that exist for this task. If something is not covered by a",
        "rule above, you must say that no rule covers it rather than applying knowledge from",
        "elsewhere. Do not apply rates, limits or excesses you have seen in other insurance",
        f"markets — APA's Indian {product_line.lower()} terms (IRDAI tariff structure, GST) differ and the figures above are authoritative.",
        "",
        "--- CASE FACTS ---",
        json.dumps(facts, indent=2, ensure_ascii=False, default=str),
        "",
        "--- WHAT IS ABSENT ---",
        "The following were requested but are not available for this task:",
    ]
    lines += [f"  - {a}" for a in (absent_facts or [])] or ["  - (nothing)"]
    lines += ["Treat anything in this list as unknown. Do not assume a default value for it.", "=== END REFERENCE PACK ==="]
    return "\n".join(lines), [r["id"] for r in rules], version

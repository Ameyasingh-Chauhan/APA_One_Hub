"""Loads the versioned prompt library from `app/ai/prompts/*.md` (docs/10 §1).

Prompts are never written inline in Python. Each file has YAML front matter (id, version,
temperature, thinking, response_schema …) and `# System` / `# User` sections. `{{TOKENS}}`
are substituted at render time; an unknown or missing token is a hard error so a typo can
never silently reach the model.

The shipped prompt files are read as-is and never modified. Two things are added at render
time and live in code, not in the files:
  * the shared system preamble replaces `{{SYSTEM_PREAMBLE}}`;
  * a short, generated "response delivery" note after the user section, explaining the flat
    `fields` array convention used by `ai/schemas.py` (see that module's docstring).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from app.ai import schemas

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"
_TOKEN = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


class PromptError(Exception):
    pass


@dataclass(frozen=True)
class Prompt:
    id: str
    version: str
    meta: dict[str, Any]
    system_tpl: str
    user_tpl: str                       # the first (or only) user turn
    file: Path = field(compare=False, default=PROMPT_DIR)
    # Verifier prompts (premium_rationale, claim_settlement_rationale) have two user turns:
    # "turn 1 (derive)" then "turn 2 (reconcile)". Single-turn prompts have one entry.
    turns: tuple[str, ...] = field(compare=False, default=())

    @property
    def temperature(self) -> float:
        return float(self.meta.get("temperature", 0.0))

    @property
    def thinking(self) -> str:
        return str(self.meta.get("thinking", "low"))

    @property
    def max_output_tokens(self) -> int:
        return int(self.meta.get("max_output_tokens", 4096))

    @property
    def rules_required(self) -> bool:
        return bool(self.meta.get("rules_required", False))

    @property
    def rule_categories(self) -> list[str]:
        return list(self.meta.get("rule_categories", []))

    @property
    def unmasked(self) -> bool:
        return bool(self.meta.get("unmasked", False))

    @property
    def schema_name(self) -> str:
        return str(self.meta["response_schema"])

    @property
    def schema(self) -> type:
        cls = getattr(schemas, self.schema_name, None)
        if cls is None:
            raise PromptError(f"prompt '{self.id}' names schema '{self.schema_name}' which is not defined in ai/schemas.py")
        return cls

    @property
    def uses_reference_pack(self) -> bool:
        return "REFERENCE_PACK" in self.user_tpl or "REFERENCE_PACK" in self.system_tpl

    def render(self, turn: int = 1, **variables: Any) -> Rendered:
        """Render user turn `turn` (1-based). Single-turn prompts only have turn 1."""
        if not 1 <= turn <= max(1, len(self.turns)):
            raise PromptError(f"prompt '{self.id}' has {max(1, len(self.turns))} user turn(s), not {turn}")
        user_tpl = self.turns[turn - 1] if self.turns else self.user_tpl

        def sub(tpl: str) -> str:
            def repl(m: re.Match[str]) -> str:
                name = m.group(1)
                if name == "SYSTEM_PREAMBLE":
                    return preamble(str(self.meta.get("product", "")))
                key = "reference_pack" if name == "REFERENCE_PACK" else name
                if key not in variables:
                    raise PromptError(f"prompt '{self.id}' needs variable '{name}' but it was not supplied")
                v = variables[key]
                return v if isinstance(v, str) else json.dumps(v, indent=2, ensure_ascii=False, default=str)

            return _TOKEN.sub(repl, tpl)

        system = sub(self.system_tpl).strip()
        user = sub(user_tpl).strip()
        note = delivery_note(self.schema_name) if turn == 1 else ""
        if note:
            user = f"{user}\n\n{note}"
        return Rendered(self, system, user)


@dataclass(frozen=True)
class Rendered:
    prompt: Prompt
    system: str
    user: str


_cache: dict[str, Prompt] = {}
_preamble: str | None = None


def _split_front_matter(text: str, source: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        raise PromptError(f"{source}: missing YAML front matter")
    _, fm, body = text.split("---", 2)
    meta = yaml.safe_load(fm) or {}
    return meta, body.strip()


_VEHICLE_BULLETS = re.compile(
    r"^- (?:Vehicle registration marks|The logbook|Statutory charges|DMVIC)[^\n]*(?:\n  [^\n]*)*\n", re.M)


def preamble(product: str = "") -> str:
    """The shared system preamble. It is written for Motor Private; a prompt that declares `product: LIFE`
    in its front matter gets the same text with the product line and the motor-specific examples swapped."""
    global _preamble
    if _preamble is None:
        _, body = _split_front_matter((PROMPT_DIR / "_system_preamble.md").read_text(encoding="utf-8"), "_system_preamble.md")
        _preamble = body
    if product.upper() == "LIFE":
        life = (_preamble
                .replace("**Motor Private** insurance placed through a licensed broker", "**Life** insurance placed through a licensed broker")
                .replace("the wrong chassis number on a motor certificate, under-insure a vehicle, or pay the wrong\nsettlement",
                         "the wrong date of birth on a policy, under-insure a life, or pay the wrong benefit")
                .replace("every motor policy", "every policy"))
        # Drop the vehicle-only reference bullets (registration marks, logbook, motor levies, DMVIC).
        return _VEHICLE_BULLETS.sub("", life)
    return _preamble


def load(prompt_id: str) -> Prompt:
    if prompt_id in _cache:
        return _cache[prompt_id]
    path = PROMPT_DIR / f"{prompt_id}.md"
    if prompt_id.startswith("_") or not path.exists():
        raise PromptError(f"no prompt '{prompt_id}' in {PROMPT_DIR.name}/")
    meta, body = _split_front_matter(path.read_text(encoding="utf-8"), path.name)
    # Sections: "# System", then "# User" (single turn) or "# User — turn N (name)" (verifiers).
    parts = re.split(r"^#\s+(System|User[^\n]*?)\s*$", body, flags=re.M)
    # parts = [preamble-before-first-heading, name1, text1, name2, text2, ...]
    sections = {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}
    system = sections.get("System")
    user_turns = [text for name, text in sections.items() if name.startswith("User")]
    if system is None or not user_turns:
        raise PromptError(f"{path.name}: expected '# System' and '# User' sections")
    p = Prompt(id=meta.get("id", prompt_id), version=str(meta.get("version", "0.0.0")), meta=meta,
               system_tpl=system, user_tpl=user_turns[0], file=path,
               turns=tuple(user_turns) if len(user_turns) > 1 else ())
    if p.id != prompt_id:
        raise PromptError(f"{path.name}: front-matter id '{p.id}' does not match the filename")
    _cache[prompt_id] = p
    return p


def all_prompt_ids() -> list[str]:
    return sorted(f.stem for f in PROMPT_DIR.glob("*.md") if not f.stem.startswith("_"))


# ---------------------------------------------------------------------------
# Response-delivery note (generated, appended to the user section)
# ---------------------------------------------------------------------------

_FIELDS_NOTE = """## Response delivery format (technical)

The field lists above describe *what* to extract. Return them in the `fields` array of the
response schema, one item per field you were asked for:

- `path` — the field's dotted name exactly as listed above: {path_rule}
- `value` — the normalised value as a string: numbers as plain digits (`1250000`), booleans as
  `"true"` / `"false"`, dates as `YYYY-MM-DD`. Use `null` when the field is absent. When a
  value is structured (for example an excess expressed as a percentage and a minimum), return
  it as a compact JSON string.
- `confidence`, `sourcePage`, `verbatim` — exactly as described above.
- `box` — best effort: the tight bounding box of the text you read, as
  `[ymin, xmin, ymax, xmax]` on a 0–1000 scale of the page image. Use `null` if you are not
  sure where it is. Never guess a box.

Include every field in the lists above, with `value: null` and `confidence: 0` for those that
are absent. The remaining keys in the schema (legibility, notes, issues, and so on) are
returned as described above."""

_RATIONALE_NOTE = """## Response delivery format (technical)

In each `rationale` step, return `inputs` as an array of `{ "name": ..., "value": ... }` pairs
(value as a string) rather than a free-form object."""


def delivery_note(schema_name: str) -> str:
    if schema_name == "ProposalFormExtraction":
        return _FIELDS_NOTE.format(path_rule="`group.field`, with a zero-based index for arrays — "
                                   "`proposer.fullName`, `vehicle.0.chassisNumber`, `drivers.1.name`, "
                                   "`extraBenefits.windscreen`, `declaration.signaturePresent`. For a benefit with a "
                                   "written limit also return `extraBenefits.windscreen.limit`.")
    if schema_name == "LifeProposalExtraction":
        return _FIELDS_NOTE.format(path_rule="`group.field`, with a zero-based index for arrays: "
                                   "`proposer.fullName`, `plan.sumAssured`, `lifestyle.heightCm`, `health.smoker`, "
                                   "`beneficiaries.0.fullName`, `beneficiaries.1.share`, `declaration.signaturePresent`")
    if schema_name == "MedicalReportExtraction":
        return _FIELDS_NOTE.format(path_rule="`group.field`: `patient.fullName`, `exam.heightCm`, `exam.bloodPressure`")
    if schema_name == "RiskNoteExtraction":
        return _FIELDS_NOTE.format(path_rule="`group.field`, with a zero-based index for arrays — "
                                   "`customer.insuredName`, `vehicles.0.registrationNumber`, `schedule.periodFrom`, "
                                   "`limitsOfLiability.thirdPartyProperty`, `excesses.ownDamage`, `totals.totalDue`")
    if schema_name in ("LogbookExtraction", "ValuationExtraction"):
        return _FIELDS_NOTE.format(path_rule="the bare field name — `registrationNumber`, `chassisNumber`, `marketValue`")
    if schema_name == "SupportingDocumentExtraction":
        return _FIELDS_NOTE.format(path_rule="the bare field name — `licenceNumber`, `address`, `purchasePrice`, `permitNumber`, "
                                   "`dateOfBirth`, `monthlyGross`")
    if schema_name == "IdentityExtraction":
        return _FIELDS_NOTE.format(path_rule="the bare field name — `pin`, `taxpayerName`, `idNumber`, `fullName`, "
                                   "`dateOfBirth`, `companyName`. For `obligations` return a single item whose value is "
                                   "a JSON array string.")
    if schema_name == "ClaimDocumentExtraction":
        return _FIELDS_NOTE.format(path_rule="the bare field name — `obNumber`, `policeStation`; arrays use an index "
                                   "(`lineItems.0.description`, `visibleDamage.1.panel`)")
    if schema_name == "RiskAssessment":
        return (_RATIONALE_NOTE + "\n\nIn each `suggestedAmendments` item, return the current value as `currentValue` and the suggested "
                "value as `suggestedValue` (strings), in place of `from` and `to`. Return `scoring.dimensions[].score` and "
                "`weight` as numbers; the weights must add up to 1.")
    if schema_name == "PremiumRationale":
        return (_RATIONALE_NOTE + "\n\nReturn only the derivation (turn 1): `derivation`, `rationale`, `rulesNotCovered`, `assumptions` "
                "and `warnings`. Do not return a reconciliation: the portal compares your figures with the engine's itself, line by "
                "line, to the shilling. Give every amount as a plain number (decimals allowed, e.g. 144.38).")
    if schema_name in ("CrossCheckResult", "ClaimValidity", "SettlementRationale",
                       "QuoteExplanation", "PolicyWording", "DocumentSufficiency", "DuplicateFraudSignals"):
        return _RATIONALE_NOTE
    return ""

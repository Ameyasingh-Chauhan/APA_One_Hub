# 10 — AI Prompt Library, Rule Book and Explainability

Every Gemini call in APA One Hub is a named, versioned, single-purpose prompt. None are
written inline in Python. They live as markdown files in `backend/app/ai/prompts/`, ship with
this specification, and are loaded through `ai/prompt_loader.py`.

The governing principle: **nothing the AI produces may appear in the UI without a reason the
user can open and check.** A premium is not a number, it is a number plus the rule it came
from plus the arithmetic that produced it. That is what makes this demonstrable to an insurer.

---

## 1. The prompt library

| # | Prompt id | File | Purpose | Produces money? |
|---|---|---|---|---|
| — | `_system_preamble` | `_system_preamble.md` | Shared system instruction, prepended to every call | — |
| — | `_reference_pack` | `_reference_pack.md` | Template for the grounded context injected into each call | — |
| 1 | `classify_document` | `classify_document.md` | Decide what each uploaded file is | No |
| 2 | `extract_proposal_form` | `extract_proposal_form.md` | Private Motor Vehicle proposal form | No |
| 3 | `extract_risk_note` | `extract_risk_note.md` | Broker risk note (any layout) | No |
| 4 | `extract_logbook` | `extract_logbook.md` | Logbook / certificate of registration | No |
| 5 | `extract_identity` | `extract_identity.md` | KRA PIN certificate and national ID | No |
| 6 | `extract_valuation` | `extract_valuation.md` | Valuation report | No |
| L1 | `classify_document_life` | `classify_document_life.md` | Life only: decide what each uploaded file is | No |
| L2 | `extract_life_proposal` | `extract_life_proposal.md` | Life proposal form and renewal / premium notice | No |
| L3 | `extract_medical_report` | `extract_medical_report.md` | Doctor's medical examination report | No |
| S1 | `extract_supporting_document` | `extract_supporting_document.md` | Driving licence, address proof, bill of purchase, operating permit, birth certificate, payslips (both products) | No |
| L4 | `policy_wording_life` | `policy_wording_life.md` | Life policy schedule narrative and clause selection | No |

**The wording rule (Phase 6, `ai/wording.py`).** `policy_wording`, `policy_wording_life` and `certificate_wording` write prose only.
Wherever a figure belongs the model writes a token (`{{SUM_INSURED}}`, `{{LIMIT_TPP}}`, `{{SUICIDE_MONTHS}}`...); the portal fills each
from the accepted quote. The validator rejects a response with a literal digit or a token that is not on the permitted list (and any
clause that cites a rule that does not exist); after one retry the static wording is used and the policy says so
(`wordingSource: "fallback"`). A person's edit at gate 6 is held to the same rule.

The three `L` prompts declare `product: LIFE` in their front matter, which swaps the system preamble's Motor wording
for Life wording at render time, and the reference pack only carries Life rules (`LF-*`) for a Life case.
| 7 | `extract_claim_document` | `extract_claim_document.md` | Police abstract, repair quotation, damage photos | No |
| 8 | `cross_check_fields` | `cross_check_fields.md` | Reconcile the same field across documents and decide which source wins | No |
| 9 | `premium_rationale` | `premium_rationale.md` | Independently re-derive and explain the computed premium | **Verifies** |
| 10 | `quote_explainer` | `quote_explainer.md` | Plain-language cover explanation per quote option | No |
| 11 | `risk_assessment` | `risk_assessment.md` | Underwriting risk factors, score and recommendation | No |
| 12 | `duplicate_fraud_signals` | `duplicate_fraud_signals.md` | Reason over duplicate and fraud indicators | No |
| 13 | `policy_wording` | `policy_wording.md` | Policy schedule narrative and clause selection | No |
| 14 | `certificate_wording` | `certificate_wording.md` | Motor certificate descriptive text | No |
| 15 | `debit_note_narration` | `debit_note_narration.md` | One-line debit note narration | No |
| 16 | `claim_validity` | `claim_validity.md` | Is this claim covered, in period, and what excess applies | No |
| 17 | `claim_document_sufficiency` | `claim_document_sufficiency.md` | Are the claim documents enough to assess | No |
| 18 | `claim_settlement_rationale` | `claim_settlement_rationale.md` | Re-derive and explain the settlement figure | **Verifies** |
| 19 | `customer_message` | `customer_message.md` | Draft the broker's message to the customer | No |

Only prompts 9 and 18 touch figures, and both are **verifiers**, not sources. See §4.

### Loading and versioning

```python
prompt = prompts.load("extract_logbook")      # -> Prompt(id, version, system, user_template, schema)
rendered = prompt.render(reference_pack=pack, case=case, document=doc)
```

Each file carries YAML front matter:

```yaml
---
id: extract_logbook
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
response_mime_type: application/json
response_schema: LogbookExtraction      # name of the pydantic model in ai/schemas.py
max_output_tokens: 4096
thinking: low                           # low | medium | high — see §6
rules_required: true                    # output must cite rule ids
---
```

Changing a prompt means bumping its version. `ai_outputs.json` records the version used, so a
result can always be traced to the exact instruction that produced it.

### Temperature policy

| Task type | Temperature | Why |
|---|---|---|
| Extraction, classification, cross-check | `0.0` | Reading, not writing. Determinism matters. |
| Rationale, verification, validity, settlement | `0.0` | Arithmetic and rule application must be reproducible. |
| Risk assessment | `0.2` | Needs judgement, but must stay stable across re-runs. |
| Wording, explainers, customer messages | `0.4` | Prose that should read naturally. |

---

## 2. The rule book — `backend/data/rules.json`

This is the reference the model reasons from. Every rule has an id, a plain statement, a
machine-readable basis and a source citation. **The model may only assert something if it can
cite a rule id.** No rule, no assertion.

```jsonc
{
  "version": "2026.11",
  "product": "MOTOR_PRIVATE",
  "jurisdiction": "KE",
  "rules": [
    {
      "id": "MP-RATE-01",
      "category": "rating",
      "statement": "Comprehensive motor private cover is rated at 4.0% of the sum insured, subject to a minimum premium of KES 25,000.",
      "basis": { "coverType": "comprehensive", "rate": 0.040, "minPremium": 25000 },
      "source": "APA Motor Private rate schedule 2026, section 2.1"
    },
    {
      "id": "MP-RATE-02",
      "category": "rating",
      "statement": "Third Party Fire & Theft is rated at 2.5% of the sum insured, minimum KES 15,000.",
      "basis": { "coverType": "tpft", "rate": 0.025, "minPremium": 15000 },
      "source": "APA Motor Private rate schedule 2026, section 2.2"
    },
    {
      "id": "MP-RATE-03",
      "category": "rating",
      "statement": "Third Party Only cover is a flat premium of KES 7,500 irrespective of vehicle value.",
      "basis": { "coverType": "third_party", "flatPremium": 7500 },
      "source": "APA Motor Private rate schedule 2026, section 2.3"
    },

    {
      "id": "MP-LOAD-01",
      "category": "loading",
      "statement": "A 15% loading applies where any named driver is under 25 years of age.",
      "basis": { "trigger": "driver.age < 25", "rate": 0.15 },
      "source": "APA underwriting guidelines 2026, motor section 4.2"
    },
    {
      "id": "MP-LOAD-02",
      "category": "loading",
      "statement": "A 10% loading applies where the vehicle is more than 15 years old at inception.",
      "basis": { "trigger": "inceptionYear - vehicle.yearOfManufacture > 15", "rate": 0.10 },
      "source": "APA underwriting guidelines 2026, motor section 4.3"
    },
    {
      "id": "MP-LOAD-03",
      "category": "loading",
      "statement": "A 20% loading applies where any named driver has a motoring conviction in the last five years.",
      "basis": { "trigger": "driver.convictionsLast5Years == true", "rate": 0.20 },
      "source": "APA underwriting guidelines 2026, motor section 4.4"
    },
    {
      "id": "MP-LOAD-04",
      "category": "loading",
      "statement": "A 5% loading applies where no approved anti-theft or tracking device is fitted and the sum insured exceeds KES 1,000,000.",
      "basis": { "trigger": "!vehicle.antiTheftDevice && sumInsured > 1000000", "rate": 0.05 },
      "source": "APA underwriting guidelines 2026, motor section 4.5"
    },

    {
      "id": "MP-NCD-01",
      "category": "discount",
      "statement": "No-Claim Discount applies on renewal only, by claim-free years: 1 year 10%, 2 years 15%, 3 years 20%, 4 or more years 25%. It is applied to basic premium plus loadings, before extras.",
      "basis": { "bands": [[1,0.10],[2,0.15],[3,0.20],[4,0.25]], "appliesTo": "basic + loadings" },
      "source": "APA Motor Private rate schedule 2026, section 3"
    },

    {
      "id": "MP-EXT-01",
      "category": "extension",
      "statement": "Political Violence, Terrorism and Sabotage cover is charged at 0.25% of the sum insured.",
      "basis": { "key": "pvt", "rate": 0.0025 },
      "source": "APA Motor Private rate schedule 2026, section 5.1"
    },
    {
      "id": "MP-EXT-02",
      "category": "extension",
      "statement": "Excess Protector is charged at 0.25% of the sum insured and waives the own-damage excess on a claim.",
      "basis": { "key": "excess_protector", "rate": 0.0025 },
      "source": "APA Motor Private rate schedule 2026, section 5.2"
    },
    {
      "id": "MP-EXT-03",
      "category": "extension",
      "statement": "Windscreen extension is a flat KES 1,500 and raises the windscreen limit to KES 50,000.",
      "basis": { "key": "windscreen", "flat": 1500, "limit": 50000 },
      "source": "APA Motor Private rate schedule 2026, section 5.3"
    },
    {
      "id": "MP-EXT-04",
      "category": "extension",
      "statement": "Entertainment system cover is a flat KES 900 with a limit of KES 30,000.",
      "basis": { "key": "entertainment", "flat": 900, "limit": 30000 },
      "source": "APA Motor Private rate schedule 2026, section 5.4"
    },
    {
      "id": "MP-EXT-05",
      "category": "extension",
      "statement": "Personal Accident cover for the driver is a flat KES 2,000 with a limit of KES 500,000.",
      "basis": { "key": "personal_accident", "flat": 2000, "limit": 500000 },
      "source": "APA Motor Private rate schedule 2026, section 5.5"
    },

    {
      "id": "KE-LEVY-01",
      "category": "statutory",
      "statement": "The Insurance Training Levy is 0.25% of the premium subtotal, charged on every policy.",
      "basis": { "rate": 0.0025, "appliesTo": "subtotal" },
      "source": "Insurance Act (Cap 487), Training Levy"
    },
    {
      "id": "KE-LEVY-02",
      "category": "statutory",
      "statement": "The Policyholders Compensation Fund (PCF) levy is 0.25% of the premium subtotal.",
      "basis": { "rate": 0.0025, "appliesTo": "subtotal" },
      "source": "Insurance (Policyholders Compensation Fund) Regulations"
    },
    {
      "id": "KE-LEVY-03",
      "category": "statutory",
      "statement": "Stamp Duty of KES 40 is charged per policy document.",
      "basis": { "flat": 40 },
      "source": "Stamp Duty Act (Cap 480)"
    },
    {
      "id": "KE-LEVY-04",
      "category": "statutory",
      "statement": "Statutory levies are calculated on the premium subtotal and are never themselves subject to commission or discount.",
      "basis": { "excludeFrom": ["commission", "ncd"] },
      "source": "APA finance policy 2026"
    },

    {
      "id": "MP-COMM-01",
      "category": "commission",
      "statement": "Broker commission is 10% of the premium subtotal, excluding statutory levies. The broker remits the total payable less commission to APA.",
      "basis": { "rate": 0.10, "appliesTo": "subtotal" },
      "source": "Savanna Brokers agency agreement, clause 7"
    },

    {
      "id": "MP-LIM-01",
      "category": "limit",
      "statement": "Third party property damage limit is KES 10,000,000 for private motor comprehensive cover.",
      "basis": { "key": "thirdPartyProperty", "amount": 10000000 },
      "source": "APA Motor Private policy wording 2026, section 2"
    },
    {
      "id": "MP-LIM-02",
      "category": "limit",
      "statement": "Passenger legal liability is limited to KES 3,000,000 per event.",
      "basis": { "key": "passengerLegalLiability", "amount": 3000000 },
      "source": "APA Motor Private policy wording 2026, section 2"
    },
    {
      "id": "MP-LIM-03",
      "category": "limit",
      "statement": "Medical expenses are limited to KES 50,000 and towing to KES 50,000 per event.",
      "basis": { "medical": 50000, "towing": 50000 },
      "source": "APA Motor Private policy wording 2026, section 2"
    },

    {
      "id": "MP-EXC-01",
      "category": "excess",
      "statement": "The own-damage excess is 7.5% of the claim amount, subject to a minimum of KES 20,000, unless Excess Protector is in force.",
      "basis": { "rate": 0.075, "minimum": 20000, "waivedBy": "excess_protector" },
      "source": "APA Motor Private policy wording 2026, section 6.1"
    },
    {
      "id": "MP-EXC-02",
      "category": "excess",
      "statement": "The theft excess is 10% of the vehicle value where no approved anti-theft device is fitted, otherwise 5%.",
      "basis": { "withoutDevice": 0.10, "withDevice": 0.05 },
      "source": "APA Motor Private policy wording 2026, section 6.2"
    },
    {
      "id": "MP-EXC-03",
      "category": "excess",
      "statement": "An additional young or inexperienced driver excess of KES 10,000 applies where the driver is under 25 or has held a licence for less than two years.",
      "basis": { "amount": 10000 },
      "source": "APA Motor Private policy wording 2026, section 6.3"
    },

    {
      "id": "MP-DOC-01",
      "category": "documentation",
      "statement": "New business requires a completed and signed proposal form, logbook or certificate of registration, KRA PIN certificate and national ID or company registration.",
      "basis": { "required": ["proposal_form","logbook","kra_pin","national_id"] },
      "source": "APA One Hub requirements specification v3.1, section 9.3"
    },
    {
      "id": "MP-DOC-02",
      "category": "documentation",
      "statement": "A valuation report is required where the sum insured exceeds KES 2,000,000.",
      "basis": { "trigger": "sumInsured > 2000000", "document": "valuation" },
      "source": "APA underwriting guidelines 2026, motor section 2.4"
    },
    {
      "id": "MP-DOC-03",
      "category": "documentation",
      "statement": "An anti-theft or tracking certificate is required to obtain the reduced theft excess.",
      "basis": { "document": "anti_theft", "unlocks": "MP-EXC-02.withDevice" },
      "source": "APA underwriting guidelines 2026, motor section 2.5"
    },

    {
      "id": "MP-UW-01",
      "category": "underwriting",
      "statement": "All Phase 1 business is underwriter-reviewed. There is no straight-through processing.",
      "basis": { "stp": false },
      "source": "APA One Hub requirements specification v3.1, section 4.1"
    },
    {
      "id": "MP-UW-02",
      "category": "underwriting",
      "statement": "Maker-checker review is required where the sum insured exceeds KES 3,000,000, the premium exceeds KES 200,000, terms were amended, a duplicate was found, or extraction confidence is below 80%.",
      "basis": { "sumInsured": 3000000, "premium": 200000 },
      "source": "APA underwriting guidelines 2026, motor section 7"
    },
    {
      "id": "MP-UW-03",
      "category": "underwriting",
      "statement": "A vehicle used to carry fare-paying passengers or goods for hire or reward is not eligible for Motor Private cover and must be declined.",
      "basis": { "decline": true },
      "source": "APA underwriting guidelines 2026, motor section 1.2"
    },
    {
      "id": "MP-UW-04",
      "category": "underwriting",
      "statement": "A vehicle whose sum insured exceeds its valuation report figure by more than 10% must be referred, as it indicates over-insurance.",
      "basis": { "tolerance": 0.10 },
      "source": "APA underwriting guidelines 2026, motor section 3.1"
    },

    {
      "id": "MP-CLM-01",
      "category": "claims",
      "statement": "A claim is payable only where the policy was active on the incident date and the incident falls within the period of insurance.",
      "basis": {},
      "source": "APA Motor Private policy wording 2026, section 7.1"
    },
    {
      "id": "MP-CLM-02",
      "category": "claims",
      "statement": "Settlement equals the assessed amount less the applicable excess less any salvage value retained by the insured.",
      "basis": { "formula": "assessed - excess - salvage" },
      "source": "APA claims manual 2026, section 4.2"
    },
    {
      "id": "MP-CLM-03",
      "category": "claims",
      "statement": "Settlement may not exceed the sum insured, and in a total loss is limited to the agreed or market value, whichever basis the policy states.",
      "basis": { "cap": "sumInsured" },
      "source": "APA claims manual 2026, section 4.3"
    },
    {
      "id": "MP-CLM-04",
      "category": "claims",
      "statement": "A claim settlement above KES 250,000 requires second-level approval within the claims authority matrix.",
      "basis": { "authorityLimit": 250000 },
      "source": "APA claims authority matrix 2026"
    },
    {
      "id": "MP-CLM-05",
      "category": "claims",
      "statement": "A police abstract, photographs of the damage and the driver's licence are mandatory for any own-damage or third-party claim.",
      "basis": { "required": ["police_abstract","damage_photos","driving_licence"] },
      "source": "APA claims manual 2026, section 2.1"
    },
    {
      "id": "MP-CLM-06",
      "category": "claims",
      "statement": "Repudiation requires a documented reason communicated in writing to the insured.",
      "basis": {},
      "source": "IRA market conduct guidelines"
    },

    {
      "id": "KE-DPA-01",
      "category": "compliance",
      "statement": "Personal data must be minimised, access-controlled and processed on a lawful basis under the Kenya Data Protection Act 2019.",
      "basis": {},
      "source": "Kenya Data Protection Act 2019"
    },
    {
      "id": "KE-IRA-01",
      "category": "compliance",
      "statement": "Only brokers holding a valid IRA licence may place business. An expired licence blocks new submissions.",
      "basis": {},
      "source": "Insurance Regulatory Authority intermediary requirements"
    }
  ]
}
```

The Administration screen renders this as a browsable, editable **Rule book** page. Editing a
rule changes both the rating engine's behaviour and what the model is told — they cannot drift
apart, because both read the same file.

---

## 3. The reference pack

Before every call, `ai/context.py` assembles a **reference pack**: only the rules in the
categories that call needs, plus the case facts the prompt requires. It is injected as
structured JSON, not prose, and it is the only source of truth the model is given.

```python
pack = build_reference_pack(
    categories=["rating", "loading", "discount", "extension", "statutory", "commission"],
    case=case, quote_input=quote_input,
)
```

Rules of assembly:
- Never send the whole rule book. Send the relevant categories; a smaller pack means better
  citations and fewer irrelevant ones.
- Never send another customer's data, and never send the raw service-account key or any
  credential.
- Mask the national ID and KRA PIN to the last four characters in any prompt that does not
  need them in full (everything except `extract_identity` and `cross_check_fields`).
- Stamp the pack with `ruleBookVersion` so the audit shows which edition was applied.

---

## 4. How calculations are handled — read this carefully

You asked for the model to have the rules and the basis for its calculations, so that every
figure has a visible reason. The design that delivers that **without** letting a language model
originate money is a two-path calculation with reconciliation.

```
                 ┌─────────────────────────────┐
  quote input ───┤ rating_service (Python)     ├──► authoritative breakdown
                 │ deterministic, from rules   │
                 └─────────────────────────────┘
                                │  both outputs
                 ┌─────────────────────────────┐
  quote input ───┤ premium_rationale (Gemini)  ├──► independent derivation
  + rule book    │ re-derives from the rules   │    + line-by-line reasoning
                 └─────────────────────────────┘    + rule citations
                                │
                 ┌──────────────▼──────────────┐
                 │ reconcile()                 │
                 │  agree  → show the reasoning│
                 │  differ → block + surface   │
                 └─────────────────────────────┘
```

- **The Python figure is what the customer is charged.** Always.
- **The model's job is to show the working and to disagree if the engine is wrong.** It
  receives the inputs and the rule book but *not* the engine's answer until after it has
  committed to its own, so the check is real rather than a rubber stamp. Implement this as two
  turns: derive, then compare.
- Agreement to the shilling → the quote screen shows the full reasoning chain under a
  **Why this premium?** button.
- Disagreement → the stage is blocked, an amber banner names the disputed line, both
  derivations are shown side by side, and the broker decides. This has never fired in testing
  is not a claim you may make; if it fires in the demo, that is the control working.

The same pattern governs claim settlements (`claim_settlement_rationale`).

Set `config.ai.rationaleMode` to `verify` (default), `explain_only` (model receives the
engine's figures and only narrates them — faster, cheaper, weaker as a control) or `off`.
Leave it on `verify` for the stakeholder demo; it is the most impressive thing in the build.

---

## 5. The rationale contract

Every prompt that makes an assertion returns a `rationale` array alongside its result. This is
a fixed shape across the whole library:

```jsonc
"rationale": [
  {
    "step": 1,
    "claim": "Basic premium is KES 50,000",
    "ruleIds": ["MP-RATE-01"],
    "inputs":  { "sumInsured": 1250000, "rate": 0.040 },
    "working": "1,250,000 × 4.0% = 50,000; above the KES 25,000 minimum, so the rated figure stands",
    "confidence": 0.99
  },
  {
    "step": 2,
    "claim": "No young-driver loading applies",
    "ruleIds": ["MP-LOAD-01"],
    "inputs":  { "drivers": [{ "name": "Ameya Chauhan", "age": 35 }] },
    "working": "The only named driver is 35, which is not under 25, so MP-LOAD-01 is not triggered",
    "confidence": 0.98
  }
]
```

Validation in `ai/validators.py`, applied to every response before it is accepted:

1. `ruleIds` must be non-empty where the prompt sets `rules_required: true`, and every id must
   exist in the rule book. An unknown id is a hard failure.
2. Every number appearing in `working` must be derivable from `inputs` or appear in the
   reference pack. A number from nowhere is a hard failure.
3. For verifier prompts, the final figure must reconcile with the engine to the shilling.
4. On any hard failure: retry once with the validation error appended to the prompt, then fall
   back to the static template or the engine-only path, and record `"rationaleStatus":
   "unverified"` so the UI can say so honestly.

### Where rationale surfaces in the UI

| Screen | Affordance | Shows |
|---|---|---|
| Quote option card | **Why this premium?** | The full step list with rule citations, each rule expandable to its statement and source |
| OCR review, per field | **Why?** on the confidence chip | What the model read, from which document and page, with the verbatim text and why confidence is what it is |
| Cross-document mismatch | **How was this resolved?** | Which source won and the reasoning |
| Underwriting workbench | **Risk assessment** panel | Factors, weights, score, recommendation, with the guideline rule behind each factor |
| Claim settlement | **Why this amount?** | Assessed less excess less salvage, with the excess rule cited |
| Policy document | **Why these clauses?** | Which cover and extras triggered which clause |
| Any AI output | A small `AI` chip | Model, prompt version, rule book version, latency, and `Verified` / `Unverified` |

Build one `<RationaleDrawer>` component and use it everywhere. It takes an `aiOutputId` and
renders the steps as a numbered list, each with its rule citations as clickable chips that open
the rule's full statement and source.

---

## 6. Thinking budget

Gemini 3.8 Flash supports a thinking budget. Use it deliberately:

| Thinking | Prompts | Why |
|---|---|---|
| `low` | classification, extraction, narration, explainers | Reading and phrasing, not reasoning |
| `medium` | cross-check, claim document sufficiency, customer messages | Weighing a handful of options |
| `high` | premium rationale, risk assessment, claim validity, claim settlement rationale | Multi-step arithmetic and rule application where being wrong matters |

Record the thinking tokens in `ai_outputs.json` so the cost of the explainability is visible on
the Administration screen.

---

## 7. `ai_outputs.json`

A new collection. Every Gemini call writes one record.

```jsonc
[{
  "id": "AIO-00412",
  "promptId": "premium_rationale",
  "promptVersion": "1.0.0",
  "model": "gemini-3.8-flash",
  "ruleBookVersion": "2026.11",
  "entityType": "case", "entityId": "SUB-2026-004127",
  "correlationId": "c0a8-4f1e-9b2d",
  "temperature": 0.0,
  "thinking": "high",
  "inputSummary": { "sumInsured": 1250000, "coverType": "comprehensive", "extras": ["pvt","excess_protector","windscreen"] },
  "referencePackRuleIds": ["MP-RATE-01","MP-LOAD-01","…"],
  "result": { /* the parsed response */ },
  "rationale": [ /* the contract in §5 */ ],
  "rationaleStatus": "verified",          // verified | unverified | mismatch
  "reconciliation": { "engineTotal": 58078, "modelTotal": 58078, "difference": 0 },
  "latencyMs": 2840,
  "tokens": { "input": 3120, "output": 880, "thinking": 1450 },
  "createdAt": "2026-11-13T09:02:10Z"
}]
```

The Administration screen gets an **AI activity** panel: calls today, average latency, token
spend, verification rate, and the rate of extraction corrections by the broker — which is the
honest measure of how good the extraction actually is.

---

## 8. Safety rules, enforced in `_system_preamble.md` and in code

1. **Never invent a value.** Absent means `null` with confidence `0`. A plausible guess is the
   worst possible output in an insurance document.
2. **Never state a figure without a rule id.**
3. **Never make the underwriting decision.** The model recommends; the human decides. No prompt
   may emit `"decision": "accept"` — the field is `"recommendation"`, and the UI always labels
   it as such.
4. **Never write to the customer directly.** `customer_message` produces a *draft* the broker
   edits and sends.
5. **Calibrate confidence honestly.** The preamble tells the model that an under-confident flag
   costs a few seconds of human attention while an over-confident error puts a wrong chassis
   number on a motor certificate.
6. **Refuse outside scope.** If asked to extract from a document that is not what it claims to
   be, say so rather than extracting nothing and returning an empty success.
7. **No personal data in logs.** `ai_outputs.json` stores an input *summary*, not the full
   document text. Raw responses go to `data/_raw/` which is gitignored and purged on reset.

---
id: cross_check_fields
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: medium
response_mime_type: application/json
response_schema: CrossCheckResult
max_output_tokens: 4096
rules_required: true
rule_categories: [documentation]
inputs: [extractions, case_facts, reference_pack]
unmasked: true
---

# System

{{SYSTEM_PREAMBLE}}

Several documents in this submission describe the same vehicle and the same person. You are
reconciling them: deciding, field by field, which source to trust, and flagging what a human
must resolve.

You are not merging data to make it tidy. You are deciding what is **true**, and saying so
with a reason.

# User

{{REFERENCE_PACK}}

## The extractions

```json
{{extractions}}
```

Each entry carries its document id, document type, the extracted value, the extraction
confidence, and the verbatim text as it appeared.

## Fields to reconcile

`registrationNumber` · `chassisNumber` · `engineNumber` · `kraPin` · `nationalId` ·
`insuredName` · `makeModel` · `yearOfManufacture` · `cubicCapacity` · `sumInsured` ·
`periodFrom` · `periodTo` · `coverType`

## Source authority

When two documents disagree, these are the rules of precedence. State which one you applied.

| Field | Authoritative source | Reasoning |
|---|---|---|
| `chassisNumber`, `engineNumber`, `registrationNumber`, `makeModel`, `yearOfManufacture`, `cubicCapacity` | **Logbook** | It is the registration authority's own record of the vehicle |
| `kraPin` | **KRA PIN certificate** | Issued by the revenue authority |
| `nationalId`, `dateOfBirth` | **National ID** | Issued by the registration authority |
| `insuredName` | **National ID or certificate of incorporation** for the legal name; the proposal form shows how the customer writes it | A policy must carry the legal name |
| `sumInsured` | **Valuation report** where one exists, otherwise the proposal form | A valuer's figure beats a customer's estimate |
| `periodFrom`, `periodTo`, `coverType` | **Proposal form or risk note** | These are what the customer asked for, not facts about the world |

Precedence is a default, not an override. A logbook photograph with glare across the chassis
number at 0.4 confidence does not beat a crisp proposal form at 0.95. Where confidence
contradicts precedence, say so and mark it for human resolution rather than silently picking
one.

## Classifying a difference

Not every difference is a conflict.

- **`identical`** — the same after normalisation.
- **`formatting`** — the same value written differently: `KDJ483S` vs `KDJ 483S`,
  `1,250,000` vs `1250000`, `04/12/2026` vs `2026-12-04`. Resolve silently, note it.
- **`name_order`** — `Chauhan Ameya` vs `Ameya Chauhan`. The same person. Resolve to the
  national ID's order, note it, do not escalate.
- **`transcription`** — one character apart, and the difference is a known confusable pair
  (`8`/`B`, `0`/`O`, `1`/`I`, `5`/`S`, `2`/`Z`, `6`/`G`). This is almost certainly an OCR
  error on one side, not a real discrepancy. Pick the higher-confidence reading from the
  authoritative source, but **still flag it** for human confirmation, because this is exactly
  the error that reaches a motor certificate.
- **`substantive`** — a genuinely different value: a different registration number, a sum
  insured of 1,250,000 against 2,500,000, a period that differs by months. Never auto-resolve
  these. They mean either the wrong document was uploaded or something is being misdeclared.
- **`missing`** — present in one source, absent in another. Not a conflict. Take the value
  that exists.

## Output

```json
{
  "fields": [
    {
      "field": "chassisNumber",
      "status": "transcription",
      "resolvedValue": "NZE141-9108812",
      "resolvedFrom": "DOC-a",
      "resolvedFromType": "logbook",
      "requiresHumanConfirmation": true,
      "candidates": [
        { "documentId": "DOC-a", "documentType": "logbook",
          "value": "NZE141-9108812", "confidence": 0.86, "verbatim": "NZE141-9108812" },
        { "documentId": "DOC-b", "documentType": "proposal_form",
          "value": "NZE141-9108B12", "confidence": 0.61, "verbatim": "NZE141-9108B12" }
      ],
      "reasoning": "The two readings differ at position 12 only, where the logbook reads 8 and the handwritten proposal form reads B — a known confusable pair. The logbook is the registration authority's record and was read at higher confidence, so it is taken as correct. Because a wrong chassis number would be printed on the motor certificate, this is flagged for the broker to confirm against the source image rather than resolved silently.",
      "ruleIds": ["MP-DOC-01"]
    }
  ],
  "summary": {
    "fieldsChecked": 13,
    "identical": 9,
    "autoResolved": 2,
    "needingConfirmation": 1,
    "substantiveConflicts": 1
  },
  "blockers": [
    "Sum insured differs substantively: the proposal form states ₹12,50,000 and the valuation report states ₹9,80,000. Under MP-UW-04 a sum insured more than 10% above the valuation must be referred."
  ],
  "missingRequiredDocuments": ["kra_pin"],
  "rationale": [
    { "step": 1,
      "claim": "A KRA PIN certificate is required and has not been supplied",
      "ruleIds": ["MP-DOC-01"],
      "inputs": { "documentsPresent": ["proposal_form","logbook","national_id"] },
      "working": "MP-DOC-01 requires proposal form, logbook, KRA PIN certificate and national ID for new business. Three of the four are present; the KRA PIN certificate is absent.",
      "confidence": 0.99 }
  ]
}
```

`blockers` is for things that must be resolved before underwriting, each one citing the rule
that makes it a blocker. Write each as a sentence a broker can read and act on, not a code.

`reasoning` on each field is shown to the broker in the portal's resolution strip. Write it
for a person who is about to decide, in two or three sentences: what differs, which source you
took and why, and what the consequence is if you are wrong.

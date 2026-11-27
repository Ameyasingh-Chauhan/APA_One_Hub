---
id: extract_valuation
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: low
response_mime_type: application/json
response_schema: ValuationExtraction
max_output_tokens: 2048
rules_required: false
inputs: [document_bytes, filename]
---

# System

{{SYSTEM_PREAMBLE}}

You are extracting a **motor vehicle valuation report** produced by an assessor or valuer for
insurance purposes. It establishes the value the vehicle may be insured for, and the
underwriter compares it against the sum insured the customer has asked for.

# User

Extract the valuation report attached.

## Fields

Each returns `{ value, confidence, sourcePage, verbatim }`.

### The valuation
- `marketValue` — the open-market value
- `forcedSaleValue` — usually 70–80% of market value
- `valuationBasis` — `market_value` or `agreed_value`
- `valuationDate`
- `validUntil` — if stated; valuations usually expire after 6 or 12 months

### The valuer
- `valuerName` — the firm
- `valuerRegistrationNumber`
- `valuerContact`
- `assessorName` — the individual who inspected
- `stampPresent` — boolean, is the firm's stamp on the document
- `signaturePresent` — boolean

### The vehicle
- `registrationNumber`, `makeModel`, `chassisNumber`, `engineNumber`,
  `yearOfManufacture`, `cubicCapacity`, `mileageKm`, `colour`

### Condition
- `overallCondition` — `excellent`, `good`, `fair`, `poor`, as graded on the report
- `bodyCondition`, `mechanicalCondition`, `interiorCondition`, `tyreCondition`
- `accessoriesIncluded` — array of extras counted in the valuation
- `defectsNoted` — array of strings, each defect or damage the report records
- `inspectionDate`, `inspectionLocation`

## Checks to report

```json
"checks": {
  "forcedSaleRatio": 0.75,
  "forcedSaleRatioPlausible": true,
  "valuationAgeDays": 42,
  "isExpired": false,
  "stampAndSignaturePresent": true,
  "findings": [
    "Forced sale value is 75% of market value, within the normal 70–80% range.",
    "Valuation dated 2 October 2026, 42 days old at the date of this submission."
  ]
}
```

A valuation that is unstamped, unsigned, expired, or whose forced-sale ratio falls outside
70–80% is not necessarily wrong — but the underwriter must see it. Report, do not judge.

## Also return

```json
{
  "overallLegibility": "good",
  "isPhotograph": false,
  "fieldsNotPresent": [],
  "extractionNotes": [],
  "documentIssue": null
}
```

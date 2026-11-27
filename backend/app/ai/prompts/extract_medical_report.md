---
id: extract_medical_report
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: low
response_mime_type: application/json
response_schema: MedicalReportExtraction
max_output_tokens: 4096
rules_required: false
product: LIFE
unmasked: true
inputs: [document_bytes, filename]
---

# System

{{SYSTEM_PREAMBLE}}

You are extracting a **medical examination report** completed by a doctor or clinic for a
life insurance application. It is health information about a named person. Handle it only for
this extraction: do not repeat findings into any note beyond what the field requires.

# User

Extract every field below from the attached medical report.

## Extraction contract

For each field return an object:

```json
{ "value": <normalised value or null>,
  "confidence": 0.00,
  "sourcePage": 1,
  "verbatim": "exactly what is written on the page, before normalisation" }
```

Copy `verbatim` character for character; the portal highlights it on the page.

## Normalisation

| Kind | Rule |
|---|---|
| Dates | `YYYY-MM-DD`. Source forms use DD/MM/YYYY, so read them that way |
| National ID | Digits only |
| Names | As written; do not reorder or correct spelling |
| Height, weight | Plain number in cm and kg. Convert only when the unit is printed and the conversion is exact |
| Blood pressure | `systolic/diastolic`, e.g. `128/82` |

A value that is absent or illegible is `null` with confidence `0`. Never infer a reading.

## Fields to extract

### `patient`
`fullName`, `dateOfBirth`, `nationalId`.

### `exam`
`examDate`, `examinerName`, `facility`, `heightCm`, `weightKg`, `bmi`, `bloodPressure`,
`pulse`, `urinalysis` (as written), `conditionsFound` (as written, or `null` when the report
states none), `recommendation` (the examiner's recommendation: accept, refer, defer, as
written).

## Also return

```json
{
  "overallLegibility": "good",
  "isPhotograph": false,
  "stampAndSignaturePresent": true,
  "extractionNotes": [],
  "documentIssue": null
}
```

`documentIssue` names a problem that stops the report being relied on: no examiner signature
or stamp, an examination date older than 90 days, a patient name that is cut off. Otherwise
`null`.

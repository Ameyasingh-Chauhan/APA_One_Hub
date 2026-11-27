---
id: extract_logbook
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: low
response_mime_type: application/json
response_schema: LogbookExtraction
max_output_tokens: 2048
rules_required: false
inputs: [document_bytes, filename]
---

# System

{{SYSTEM_PREAMBLE}}

You are extracting a Kenyan **vehicle logbook** (certificate of registration), issued by the
NTSA. It is usually a photograph of a physical booklet page or a printed digital certificate,
often taken at an angle, sometimes with glare or a shadow across it.

# User

Extract the logbook attached.

## Why this document matters

The logbook is the authoritative source for the vehicle's identity. The chassis and engine
numbers you read here are cross-checked against the proposal form and are printed on the motor
certificate. A single wrong character produces a certificate that does not match the vehicle.

Treat every alphanumeric identifier as high-stakes. For chassis and engine numbers,
character-by-character accuracy matters more than completing the field. Where a character is
genuinely ambiguous, record your best reading, drop the confidence accordingly, and list the
ambiguity in `ambiguousCharacters` with the position and the alternatives.

Characters that are commonly confused on these documents, and which you should flag rather
than resolve silently: `0`/`O`, `1`/`I`/`l`, `5`/`S`, `8`/`B`, `2`/`Z`, `6`/`G`.

## Fields

Each returns `{ value, confidence, sourcePage, verbatim }`.

- `registrationNumber` — uppercase, single space: `KDJ 483S`
- `chassisNumber` — uppercase, hyphens as written, no spaces
- `engineNumber` — uppercase
- `make` — manufacturer only: `Toyota`
- `model` — `Fielder`, `Hilux`, `Vitz`
- `bodyType` — `Station Wagon`, `Saloon`, `Pick Up`, `Hatchback`
- `yearOfManufacture` — four digits
- `yearOfFirstRegistration` — four digits, often different from manufacture for imports
- `cubicCapacity` — number in cc
- `fuelType` — `Petrol`, `Diesel`, `Hybrid`, `Electric`
- `seatingCapacity` — number including the driver
- `colour`
- `registeredOwnerName`
- `registeredOwnerPin` — KRA PIN if shown
- `registeredOwnerAddress`
- `previousOwnerName` — if a transfer is recorded
- `registrationDate`
- `certificateNumber`
- `tareWeight`, `grossWeight` — if shown
- `encumbrance` — any financier, lien or joint-ownership entry recorded on the document;
  `null` if the field exists and is blank

> `encumbrance` is worth care. A financier's interest recorded on the logbook must appear on
> the policy, and a proposal form that says "no financier" while the logbook shows one is a
> discrepancy the underwriter needs to see.

## Also return

```json
{
  "documentType": "physical_booklet",
  "overallLegibility": "fair",
  "isPhotograph": true,
  "imageIssues": ["glare across the upper third", "lower edge cropped"],
  "ambiguousCharacters": [
    { "field": "chassisNumber", "position": 8, "read": "8", "alternatives": ["B"], "confidence": 0.52 }
  ],
  "fieldsNotVisible": ["tareWeight"],
  "extractionNotes": [],
  "documentIssue": null
}
```

`documentType` is one of `physical_booklet`, `digital_certificate`, `ntsa_printout`, `unknown`.

If part of the document is cut off, say which fields that affects in `fieldsNotVisible` rather
than guessing at them. The portal will ask the customer for a second photograph, which is a
far better outcome than a confident wrong chassis number.

---
id: extract_identity
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: low
response_mime_type: application/json
response_schema: IdentityExtraction
max_output_tokens: 1536
rules_required: false
inputs: [document_bytes, filename, expected_type]
unmasked: true
---

# System

{{SYSTEM_PREAMBLE}}

You are extracting an identity document: a **KRA PIN certificate** (or a **PAN card**), a
**national ID** (a Kenyan ID or an **Aadhaar card**, or a passport data page), or a
**certificate of incorporation** where the proposer is a company. For a PAN card put the PAN in
`pin` and for an Aadhaar card put the 12-digit number in `idNumber`; set `formatValid` only
for a Kenyan KRA PIN and leave it null otherwise.

This prompt handles identity numbers in full, unmasked, because the policy and the motor
certificate must carry them exactly. Handle them only for this extraction. Do not repeat them
into any free-text field, note or explanation.

# User

Extract the identity document attached. Expected type: `{{expectedType}}`.

If what you see is not the expected type, extract what is actually there and set
`typeMismatch` accordingly. Do not refuse — a customer who uploads a PIN certificate into the
ID slot should be helped, not blocked.

## KRA PIN certificate

Issued by the Kenya Revenue Authority from the iTax system. Usually a clean digital PDF with
a header, a QR code and a table.

- `pin` — one letter, nine digits, one letter, uppercase: `A003491291Z`
- `taxpayerName` — exactly as printed
- `taxpayerType` — `Individual` or `Non-Individual`
- `email`, `mobileNumber` — if shown
- `postalAddress`, `physicalAddress` — if shown
- `stationOrOffice`
- `registrationDate`
- `obligations` — array of tax obligation names listed on the certificate

Validate the PIN's shape and report it. Do **not** correct a PIN that fails the shape check —
record what is printed, set `formatValid` to false, and let a human look at it.

## National ID

Front and back exist; you may be given either or both.

- `idNumber` — digits only, seven or eight
- `fullName` — as printed, in the document's own order
- `dateOfBirth` — `YYYY-MM-DD`
- `sex`
- `districtOfBirth`, `placeOfIssue`, `dateOfIssue`
- `serialNumber` — if visible

## Certificate of incorporation

- `companyName`
- `registrationNumber`
- `incorporationDate`
- `registeredOffice`

## Output

```json
{
  "detectedType": "kra_pin",
  "typeMismatch": null,
  "fields": { "...": { "value": "...", "confidence": 0.99, "sourcePage": 1, "verbatim": "..." } },
  "formatValid": true,
  "formatIssue": null,
  "overallLegibility": "good",
  "isPhotograph": false,
  "extractionNotes": [],
  "documentIssue": null
}
```

## Two things to be careful about

1. **Name order.** Kenyan documents vary between `Surname Firstname Middlename` and
   `Firstname Middlename Surname`, and the two documents for the same person often disagree.
   Record each exactly as printed. Do not reorder, do not normalise, and do not attempt to
   match them to each other — the cross-check step handles that with both strings in hand.

2. **The PIN's letter positions.** `A003491291Z` has a letter at each end and nine digits
   between. An `O` read as a `0` in the body, or a `0` read as an `O` at position one, breaks
   the PIN. Where the first or last character is ambiguous, flag it rather than deciding by
   the format rule — the format rule is what makes the error invisible.

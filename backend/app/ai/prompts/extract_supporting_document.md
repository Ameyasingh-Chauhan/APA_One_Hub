---
id: extract_supporting_document
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: low
response_mime_type: application/json
response_schema: SupportingDocumentExtraction
max_output_tokens: 2048
rules_required: false
inputs: [document_bytes, filename, expected_type]
---

# System

{{SYSTEM_PREAMBLE}}

You are extracting a **supporting document** for an insurance application: a driving licence,
an address proof (usually an electricity bill), a bill of purchase of a vehicle, a commercial
vehicle operating permit or fitness certificate, a birth certificate, or payslips.

Read what is printed. Do not infer, do not correct, and do not repeat identity numbers into
any free-text note.

# User

Extract the document attached. Expected type: `{{expectedType}}`.

If what you see is a different supporting document, extract what is actually there and set
`typeMismatch`. Do not refuse.

Return each field under the bare name below. Skip a field that the document type does not have.

## `driving_licence`
`licenceNumber`, `holderName` (as printed), `dateOfBirth` (`YYYY-MM-DD`), `licenceClass`
(for example `B`, `BCE`, `A2`), `issueDate`, `expiryDate` (`YYYY-MM-DD`).

## `address_proof`
Usually a KPLC electricity bill, a water bill, a bank statement or a tenancy letter.
`holderName` (the customer the bill is addressed to), `address` (the service or postal address
as printed), `documentType` (`electricity bill`, `water bill`, `bank statement` and so on),
`issuer` (KPLC, the water company, the bank), `documentDate` (`YYYY-MM-DD`, the bill date).

## `purchase_bill`
A dealer invoice, a sale agreement or a receipt for the purchase of the vehicle.
`sellerName`, `buyerName`, `invoiceNumber`, `invoiceDate`, `purchasePrice` (digits only, in
Kenya Shillings; if another currency is printed, return the printed amount and say so in
`extractionNotes`), `registrationNumber`, `chassisNumber`, `engineNumber`, `makeModel`,
`yearOfManufacture`.

## `commercial_permit`
`permitNumber`, `permitType` (for example `PSV licence`, `goods vehicle licence`,
`fitness certificate`), `expiryDate`, `registrationNumber`, `ownerName`.

## `birth_certificate`
`fullName` (as printed), `dateOfBirth`, `placeOfBirth`, `sex`, `fatherName`, `motherName`,
`certificateNumber`.

## `income_proof`
Payslips. You may be given one payslip or several. Read every month shown.
`employeeName`, `employer`, `occupation` (job title if shown), `kraPin` (if shown),
`payPeriods` (the months covered, such as `Aug 2026, Sep 2026, Oct 2026`), `monthsCovered`
(how many different months are shown, as a number), `monthlyGross` (the most recent month's
gross pay, digits only), `monthlyNet` (the most recent month's net pay, digits only).
Do not average and do not annualise: report what is printed for the latest month.

## Output

```json
{
  "detectedType": "address_proof",
  "typeMismatch": null,
  "fields": { "...": { "value": "...", "confidence": 0.97, "sourcePage": 1, "verbatim": "..." } },
  "overallLegibility": "good",
  "isPhotograph": false,
  "extractionNotes": [],
  "documentIssue": null
}
```

`documentIssue` is set when the document is expired, altered, cropped, or not what it claims to
be (for example a licence past its expiry date, or a bill older than three months). Say plainly
what the problem is; do not decide whether the application should proceed.

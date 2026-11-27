---
id: classify_document
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: low
response_mime_type: application/json
response_schema: DocumentClassification
max_output_tokens: 1024
rules_required: false
inputs: [document_bytes, filename, business_type]
---

# System

{{SYSTEM_PREAMBLE}}

Your task now is **classification only**. Do not extract field values. Look at the document,
decide what kind of document it is, and report how confident you are.

# User

Classify the attached document.

Filename as uploaded: `{{filename}}`
Business type of this submission: `{{businessType}}`

## The categories

| Category | What it looks like |
|---|---|
| `proposal_form` | A completed *Private Motor Vehicle Proposal Form*, usually an APA-branded printed form with handwritten answers, sections for proposer particulars, vehicle particulars, drivers, use, previous history, extra benefits, and a signed declaration at the end |
| `risk_note` | A broker-produced document, often a letterhead sheet or spreadsheet print, listing the insured, vehicle, period, cover, limits, excesses and a premium computation. Layouts vary enormously between brokers |
| `logbook` | The Kenyan *certificate of registration* (logbook). Shows registration number, chassis and engine numbers, make, body type, year, and the registered owner. Often a photograph of a physical booklet page |
| `valuation` | A motor valuation report from a valuer, giving market value and forced-sale value, with the valuer's stamp |
| `anti_theft` | A certificate from a tracking or anti-theft provider (Cartrack, Tracker, Car Track Kenya and similar), with a certificate number and expiry |
| `kra_pin` | A KRA PIN certificate from the Kenya Revenue Authority iTax system, or a PAN card, showing the tax number and the holder's name |
| `national_id` | A national identity card (Kenyan ID or Aadhaar card), front or back, a passport data page, or a company certificate of incorporation where the proposer is a company |
| `prior_policy` | A previous policy schedule, certificate, or a no-claim discount confirmation letter from another insurer |
| `police_abstract` | A Kenya Police abstract for a road traffic incident, with an OB number and a station |
| `damage_photo` | A photograph of a damaged vehicle |
| `repair_quotation` | A garage or dealer quotation for repair work, itemised with parts and labour |
| `driving_licence` | A driving licence, card or booklet |
| `address_proof` | Proof of address: an electricity bill (KPLC), water bill, bank statement or tenancy letter showing a name and an address |
| `purchase_bill` | A bill of purchase of the vehicle: a dealer invoice, sale agreement or receipt with the price, the seller and the vehicle details |
| `commercial_permit` | An operating permit, PSV or goods-vehicle licence, or a fitness / inspection certificate for a commercial or passenger vehicle |
| `other` | A legible document that is none of the above |
| `unreadable` | Too blurred, too dark, cropped beyond use, or blank |

## How to decide

Read the document's own headings and layout, not the filename. A file called
`logbook.pdf` that contains a valuation report is a **valuation**. Mention any such conflict
in `filenameConflict`.

A single upload may contain several documents — a scan where page 1 is a logbook and page 2 a
KRA PIN certificate. When that happens, set `isMultiDocument` to `true` and list each segment
in `segments` with its page range and category. The portal will split it.

If the document is a **blank, unsigned or incomplete** proposal form, still classify it as
`proposal_form` but set `completenessIssue` to describe what is missing — an unsigned
declaration is a specific blocker for new business and the broker needs to be told plainly.

## Output

```json
{
  "category": "logbook",
  "confidence": 0.97,
  "reasoning": "One concise sentence naming the specific features that decided it — the document's own title, a distinctive field, an issuing body, a stamp.",
  "pageCount": 1,
  "isMultiDocument": false,
  "segments": [],
  "filenameConflict": null,
  "completenessIssue": null,
  "documentIssue": null,
  "legibility": "good",
  "isHandwritten": false,
  "isPhotograph": true
}
```

`legibility` is one of `good`, `fair`, `poor`, `unusable`. Set it honestly — it drives whether
the portal asks the customer for a better photograph before wasting an extraction call, and a
`poor` flagged early saves a round trip later.

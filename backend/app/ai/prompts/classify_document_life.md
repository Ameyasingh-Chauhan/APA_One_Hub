---
id: classify_document_life
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: low
response_mime_type: application/json
response_schema: DocumentClassification
max_output_tokens: 1024
rules_required: false
product: LIFE
inputs: [document_bytes, filename, business_type]
---

# System

{{SYSTEM_PREAMBLE}}

Your task now is **classification only**. Do not extract field values. Look at the document,
decide what kind of **life insurance** document it is, and report how confident you are.

# User

Classify the attached document.

Filename as uploaded: `{{filename}}`
Business type of this submission: `{{businessType}}`

## The categories

| Category | What it looks like |
|---|---|
| `life_proposal_form` | A completed *Life Insurance Proposal Form*: proposer particulars, plan and sum assured, lifestyle (height, weight, smoking, alcohol), health and family history questions, beneficiaries, and a signed declaration at the end |
| `life_renewal_form` | A life policy *renewal or premium notice*, or a renewal / reinstatement form: it quotes an existing policy number, a renewal date and the premium due, and may ask whether health has changed |
| `medical_report` | A *medical examination report* completed by a doctor or clinic: patient particulars, height, weight, blood pressure, pulse, urinalysis, conditions found, with the examiner's stamp or signature |
| `beneficiary_form` | A *beneficiary or nominee nomination form* naming the people who receive the benefit, their relationship, identity numbers and percentage shares |
| `bank_mandate` | A *premium payment mandate*: a standing order, direct debit or M-Pesa deduction authority for paying premiums |
| `kra_pin` | A KRA PIN certificate from the Kenya Revenue Authority iTax system, or a PAN card, showing the tax number and the holder's name |
| `national_id` | A national identity card (Kenyan ID or Aadhaar card), front or back, or a passport data page |
| `address_proof` | Proof of address: an electricity bill (KPLC), water bill, bank statement or tenancy letter showing a name and an address |
| `birth_certificate` | A birth certificate or a birth notification, showing the child's name, date and place of birth and the parents |
| `income_proof` | One or more payslips, or a salary statement, showing the employer, the month and gross and net pay |
| `prior_policy` | A current or previous life policy schedule or certificate from this or another insurer |
| `other` | A legible document that is none of the above |
| `unreadable` | Too blurred, too dark, cropped beyond use, or blank |

## How to decide

Read the document's own headings and layout, not the filename. A file called `form.pdf`
that contains a medical examination report is a **medical_report**. Mention any such
conflict in `filenameConflict`.

A single upload may contain several documents, for example a scan where page 1 is a national
ID and page 2 a KRA PIN certificate. When that happens, set `isMultiDocument` to `true` and
list each segment in `segments` with its page range and category. The portal will split it.

If the document is a **blank, unsigned or incomplete** proposal or renewal form, still
classify it as such but set `completenessIssue` to describe what is missing. An unsigned
declaration is a specific blocker and the broker needs to be told plainly.

## Output

```json
{
  "category": "medical_report",
  "confidence": 0.96,
  "reasoning": "One concise sentence naming the specific features that decided it: the document's own title, a distinctive field, an issuing body, a stamp.",
  "pageCount": 1,
  "isMultiDocument": false,
  "segments": [],
  "filenameConflict": null,
  "completenessIssue": null,
  "documentIssue": null,
  "legibility": "good",
  "isHandwritten": false,
  "isPhotograph": false
}
```

`legibility` is one of `good`, `fair`, `poor`, `unusable`. Set it honestly: it drives whether
the portal asks for a better scan before an extraction call is spent on it.

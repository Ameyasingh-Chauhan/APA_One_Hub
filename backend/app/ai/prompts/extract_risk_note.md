---
id: extract_risk_note
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: low
response_mime_type: application/json
response_schema: RiskNoteExtraction
max_output_tokens: 8192
rules_required: false
inputs: [document_bytes, filename, broker_name]
---

# System

{{SYSTEM_PREAMBLE}}

You are extracting a **broker risk note** for Motor Private business. Risk notes have no
standard layout. Every broker produces their own — a letterhead memo, a spreadsheet print, a
table, sometimes a scanned fax. Do not expect labels in any particular place or wording.
Find the meaning, not the format.

# User

Extract the risk note attached. It was submitted by **{{brokerName}}**.

## Extraction contract

Each field returns `{ value, confidence, sourcePage, verbatim }`, normalised per the rules in
`extract_proposal_form` (registration marks uppercase with a space, PINs uppercase, dates
`YYYY-MM-DD` read as DD/MM, money as plain numbers, no currency symbols).

## Reading an unfamiliar layout

- Labels vary. Treat all of these as the same thing:
  *Insured / Assured / Client / Policyholder / Name of Insured* → `insuredName`
  *Reg No / Registration / Vehicle No / Reg. Mark / Plate* → `registrationNumber`
  *S.I. / Sum Insured / Value / Declared Value / Insured Value* → `sumInsured`
  *Period / Cover Period / From–To / Effective–Expiry* → `periodFrom` / `periodTo`
  *Basic / Base Premium / Annual Premium / Rate Premium* → `basicPremium`
  *T/Levy, Trg Levy, Training* → `trainingLevy`
  *PCF, P.C.F, Compensation Fund* → `pcfLevy`
  *S/Duty, Stamp* → `stampDuty`
- A premium table usually runs down the right-hand side or across the bottom. Totals are often
  the only bold or boxed figures on the page.
- Where a figure appears twice (once in a table, once in a summary), use the summary figure and
  note the duplication. If they disagree, record the summary figure, lower confidence to at
  most 0.6, and add a note naming both.
- Some risk notes cover several vehicles in a schedule. Return each as an element of `vehicles`.

## Fields

### `customer`
`insuredName`, `insuredType` (`individual` or `company` — infer from the presence of "Ltd",
"Limited", "Enterprises", "Company" and say so in the note), `postalAddress`, `town`,
`kraPin`, `telephone`, `email`.

### `vehicles` — array
`registrationNumber`, `makeModel`, `engineNumber`, `chassisNumber`, `cubicCapacity`,
`yearOfManufacture`, `seatingCapacity`, `sumInsured`, `certificateNumber`.

### `schedule`
`classOfBusiness`, `insurerPolicyNumber`, `masterPolicyNumber`, `periodFrom`, `periodTo`,
`scopeOfCover` (normalise to `comprehensive` / `tpft` / `third_party`), `geographicalArea`,
`use`, `basisOfValuation` (`agreed_value` or `market_value`), `leadInsurer`, `debitNarration`.

### `limitsOfLiability`
`thirdPartyPersons`, `thirdPartyProperty`, `passengerLegalLiability`, `towing`, `medical`,
`windscreen`, `entertainment`, `personalAccident`, `authorisedRepairLimit`, `legalDefence`.

### `excesses`
`ownDamage`, `partialTheft`, `theft`, `thirdPartyProperty`, `thirdPartyInjury`,
`newOrYoungDriver`.
Excesses are often written as a mixed expression — `7.5% of claim min 20,000`. Capture the
whole expression in `verbatim`, and in `value` return a structured
`{ "percentage": 0.075, "minimum": 20000, "flat": null }`, using `null` for parts not stated.

### `premiumComputation`
`basicPremium`, `pvt`, `excessProtection`, `passengerLegalLiability`,
`extensions` (array of `{ label, amount }`), `subtotal`.

### `leviesAndDuties`
`trainingLevy`, `pcfLevy`, `stampDuty`.

### `totals`
`actualPremium`, `totalDue`.

### `issue`
`issuedBy`, `authorisedOfficer`, `issueDate`.

### `clausesAndConditions`
An array of strings, each clause, condition or warranty as written on the note.

### `driversAndExtras`
`drivers` (array of names or descriptions as written, e.g. "Insured and authorised drivers"),
`extraBenefits` (array of `{ label, limit, premium }`).

## Arithmetic check — report, do not correct

Risk notes contain their own arithmetic, and brokers make mistakes. Check it and report what
you find. **Never alter a figure to make it add up.**

```json
"arithmeticCheck": {
  "subtotalConsistent": true,
  "leviesConsistent": false,
  "totalConsistent": false,
  "findings": [
    "Stated subtotal 57,750 matches the sum of the premium lines.",
    "Training Levy shown as 1,444. At 0.25% of 57,750 it should be 144. This looks like a decimal error on the broker's note.",
    "Total due 59,378 follows from the stated levies, so it carries the same error."
  ]
}
```

This check is one of the most useful things you produce — it catches a broker's spreadsheet
error before it reaches the core system.

## Also return

```json
{
  "layoutDescription": "Single-page letterhead with a two-column header and a premium table bottom-right",
  "overallLegibility": "good",
  "isHandwritten": false,
  "fieldsNotPresent": ["schedule.masterPolicyNumber", "limitsOfLiability.legalDefence"],
  "extractionNotes": [],
  "documentIssue": null
}
```

`fieldsNotPresent` is the honest list of what this broker's format simply does not carry. It
is not an error — it tells the portal what to ask for, and over time it teaches the system
each broker's layout.

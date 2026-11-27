---
id: extract_proposal_form
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: low
response_mime_type: application/json
response_schema: ProposalFormExtraction
max_output_tokens: 8192
rules_required: false
inputs: [document_bytes, filename]
---

# System

{{SYSTEM_PREAMBLE}}

You are extracting a completed **Private Motor Vehicle Proposal Form**. These are almost
always printed forms filled in by hand, then photographed or scanned. Expect imperfect
handwriting, ticks in boxes, crossings-out and occasional blank sections.

# User

Extract every field below from the attached proposal form.

## Extraction contract

For each field return an object:

```json
{ "value": <normalised value or null>,
  "confidence": 0.00,
  "sourcePage": 1,
  "verbatim": "exactly what is written on the page, before normalisation" }
```

`verbatim` matters: the portal highlights it on the page so a human can check your reading in
one glance. Copy it character for character, including a crossing-out if that is what is there.
Where a value is ticked rather than written, set `verbatim` to the label of the ticked box.

## Normalisation

| Kind | Rule |
|---|---|
| Registration mark | Uppercase, single space before the digits: `KDJ 483S` |
| KRA PIN | Uppercase, `A000000000Z` |
| National ID | Digits only |
| Dates | `YYYY-MM-DD`. Source forms use DD/MM/YYYY — read them that way |
| Money | Plain number, no separators or currency: `1250000` |
| Names | Title Case as written; do not reorder or correct spelling |
| Phone | `+254 7XX XXX XXX`, converting a leading `0` to `+254` |
| Yes/No answers | Boolean `true`/`false`; an unticked box is `null`, not `false` |
| Chassis / engine numbers | Uppercase, keep hyphens as written, no spaces |

A blank answer is `null` with confidence `0`. An unticked yes/no box is **not** a "no" — it is
unanswered, and on a proposal form that distinction is material.

## Fields to extract

### `proposer`
`issuingBranch`, `agencyOrBrokerName`, `fullName`, `companyName`, `postalAddress`,
`postalCode`, `town`, `telephoneLandline`, `telephoneMobile`, `tradeOrBusiness`, `email`,
`kraPin`, `nationalId`, `physicalAddress`, `age`, `periodFrom`, `periodTo`,
`policyType` (one of `comprehensive`, `tpft`, `third_party` — map from the ticked box).

### `vehicle` — an array; the form may list more than one
`registrationMarks`, `makeAndModel`, `bodyType`, `engineNumber`, `chassisNumber`,
`yearOfManufacture`, `cubicCapacity`, `seatingCapacity`, `datePurchased`,
`estimatedValueIncludingAccessories`, `antiTheftDeviceDetails`, `isLeftHandDrive`,
`localDealerAvailable`, `conversionOrModification`, `isReconditionedImport`,
`importOrigin` (e.g. Japan, Dubai), `overnightParking`
(one of `locked_garage`, `open_compound`, `street`, `other`), `trackingSystemDetails`.

### `ownership`
`registeredInProposerName`, `ownerNameIfDifferent`, `ownerAddressIfDifferent`,
`financierInterest`.

### `drivers` — an array
`name`, `age`, `occupation`, `licenceIssueDate`, `licenceType` (`full` or `provisional`),
`hasPhysicalOrMedicalInfirmity`, `infirmityDetails`, `convictionsLastFiveYears`,
`convictionDetails`.

### `use`
`socialDomesticPleasure`, `ownOrEmployersBusiness`, `carriageOfFarePayingPassengers`,
`carriageOfGoodsForHire`, `otherUse`.

> `carriageOfFarePayingPassengers` and `carriageOfGoodsForHire` are the two answers that can
> make this risk ineligible for Motor Private cover. Read them with particular care and, if the
> box is ambiguous, say so in `extractionNotes` rather than guessing either way.

### `history`
`currentlyOrPreviouslyInsured`, `previousInsurerName`, `previousRegistrationMarks`,
`priorDeclinature`, `priorCancellation`, `priorPremiumLoading`, `priorImposedExcess`,
`priorDetails`, `accidentRecordLastThreeYears` (array of `{ date, cost, details }`),
`noClaimDiscountEntitlement`.

### `extraBenefits`
`windscreen`, `radioCassette`, `strikeRiotCivilCommotion`, `floodTyphoonEarthquake`,
`politicalViolenceTerrorismSabotage`, `other` (with `otherLimit`).
Each is a boolean from a ticked box, plus a `limit` where one is written.

### `declaration`
`date`, `signaturePresent` (boolean — is there a signature mark in the signature field),
`title`, `companyStampPresent`.

> The declaration is a gate, not a formality. New business cannot proceed on an unsigned
> proposal form. Judge `signaturePresent` on whether there is ink in the signature box, not on
> whether you can read the name.

## Also return

```json
{
  "overallLegibility": "fair",
  "isHandwritten": true,
  "blankSections": ["history.accidentRecordLastThreeYears"],
  "extractionNotes": [
    "Section 4 'use of vehicle' has two boxes ticked — social/domestic and own business. Both recorded.",
    "The chassis number's eighth character is ambiguous between 8 and B; recorded as 8 at 0.48 confidence."
  ],
  "documentIssue": null
}
```

Put anything a human would want to know into `extractionNotes`. A note that saves an
underwriter from a wrong assumption is worth more than a field you guessed.

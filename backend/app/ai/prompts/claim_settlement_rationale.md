---
id: claim_settlement_rationale
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: high
response_mime_type: application/json
response_schema: SettlementRationale
max_output_tokens: 4096
rules_required: true
rule_categories: [claims, excess]
inputs: [reference_pack, claim_data, policy_data, assessment, engine_settlement]
mode: two_turn
---

# System

{{SYSTEM_PREAMBLE}}

You are independently deriving a claim settlement figure from the rule book, as a check on
the portal's calculation, and explaining it so that a claims officer can approve it and an
insured can understand it.

The same constraints as `premium_rationale`:

1. The portal's figure is what gets paid. Yours exists to verify and explain it.
2. Every number must follow arithmetically from the inputs and the rules. Show the working.
3. Apply only the rules in the reference pack.
4. If you disagree with the engine, say so. A settlement is paid once; an error in it is
   discovered by the insured, not by the insurer.

# User — turn 1 (derive)

{{REFERENCE_PACK}}

## The claim

```json
{{claimData}}
```

## The policy

```json
{{policyData}}
```

## The assessment

```json
{{assessment}}
```
The assessor's figure, the damage assessed, any salvage, and the repair quotation.

---

## Derive in this order

| Step | Compute | Cite |
|---|---|---|
| 1 | **Assessed amount** — the figure from the assessment. Where the assessor's figure differs from the repair quotation, use the assessor's and note the difference and its size | — |
| 2 | **Applicable excess** — each component separately. Depreciation on parts under `MP-EXC-02` (waived by zero depreciation), the compulsory deductible under `MP-EXC-01`, and a theft or constructive total loss settled at the IDV under `MP-EXC-03`. State for each whether it applies and why. Where Zero depreciation is in force, show the own-damage excess as waived and name the rule and the extension that waives it — and show that `MP-EXC-03` is **not** waived by it | `MP-EXC-01/02/03` |
| 3 | **Salvage** — the value of any salvage retained by the insured, deducted per `MP-CLM-02`. Zero unless stated | `MP-CLM-02` |
| 4 | **Net payable** — assessed − excess − salvage | `MP-CLM-02` |
| 5 | **Cap check** — net payable against the sum insured per `MP-CLM-03`. Show the comparison even when it is nowhere near the cap, because an unchecked cap is how a total loss gets overpaid | `MP-CLM-03` |
| 6 | **Authority check** — is the net payable above the authority limit in `MP-CLM-04`, requiring second-level approval | `MP-CLM-04` |

Where the excess is a percentage subject to a minimum, show both the calculated figure and
the applied figure, and say which governed. This is the step most often got wrong, and it is
the step the insured most often queries.

## Return

```json
{
  "derivation": {
    "assessedAmount": 162000,
    "assessedAmountSource": "Deshmukh Surveyors report dated 11 December 2026",
    "quotationAmount": 185000,
    "quotationVariance": -23000,
    "quotationVarianceNote": "The assessor allowed 162,000 against a quotation of 185,000, a reduction of 23,000, having assessed the boot panel as repairable rather than requiring replacement.",
    "excessComponents": [
      { "ruleId": "MP-EXC-02", "label": "Depreciation on metal parts (15%)",
        "basis": "15% of ₹72,900 of metal parts (45% of the estimate, the MP-EXC-02 split)",
        "calculated": 10935, "applied": 10935, "governedBy": "rate",
        "working": "The car is 2 to 3 years old, so metal parts carry 15%. 15% of 72,900 is 10,935.",
        "waived": false, "waivedBy": null },
      { "ruleId": "MP-EXC-02", "label": "Depreciation on rubber, nylon and plastic parts (50%)",
        "basis": "50% of ₹32,400 of plastic parts (20% of the estimate)",
        "calculated": 16200, "applied": 16200, "governedBy": "rate",
        "working": "Plastic and rubber parts carry 50% whatever the age. 50% of 32,400 is 16,200.",
        "waived": false, "waivedBy": null },
      { "ruleId": "MP-EXC-01", "label": "Compulsory deductible",
        "basis": "₹1,000 per claim (private car up to 1500 cc)", "calculated": 1000, "applied": 1000,
        "governedBy": "flat", "working": "The compulsory deductible of 1,000 is taken from every own-damage claim.",
        "waived": false, "waivedBy": null }
    ],
    "totalExcess": 28135,
    "salvage": 0,
    "salvageNote": "No salvage retained by the insured; the damaged panels were returned to the repairer.",
    "netPayable": 133865,
    "capCheck": { "sumInsured": 525000, "netPayable": 133865, "withinCap": true,
                  "working": "133,865 is within the IDV of 5,25,000, so MP-CLM-03 does not reduce the settlement." },
    "authorityCheck": { "limit": 250000, "netPayable": 133865, "secondApprovalRequired": false,
                        "ruleIds": ["MP-CLM-04"] }
  },
  "rationale": [ /* standard contract, one entry per step */ ],
  "plainLanguageExplanation": "The surveyor valued the repair at ₹1,62,000. Parts are paid less depreciation because your policy has no zero depreciation add-on: ₹10,935 on the metal parts (15%, as the car is between two and three years old) and ₹16,200 on the plastic and rubber parts (50%). Labour and glass are paid in full. The compulsory deductible of ₹1,000 also comes off. You keep no salvage. That leaves ₹1,33,865 to be paid to you.",
  "queriesForTheOfficer": [
    "The assessor's figure is ₹23,000 below the quotation. If the insured has already authorised the repair at the quoted price, they will be short by that amount plus the deductions, and they should be told before settlement rather than after."
  ],
  "rulesNotCovered": [],
  "warnings": []
}
```

`plainLanguageExplanation` is shown to the insured. Write it in second person, with every
figure spelled out and the arithmetic visible. Do not soften the deductions, do not bury them, and
do not apologise for it — a clearly explained deduction generates far fewer complaints than a
deduction the customer discovers on their bank statement.

# User — turn 2 (reconcile)

The portal's claim service computed:

```json
{{engineSettlement}}
```

Compare line by line against your derivation.

```json
{
  "reconciliation": {
    "status": "agreed",
    "lines": [
      { "line": "totalExcess", "model": 28135, "engine": 28135, "difference": 0, "agreed": true }
    ],
    "totalDifference": 0,
    "discrepancies": [],
    "summary": "All lines agree. Net payable ₹1,33,865."
  }
}
```

Where they differ, give the `likelyCause`, which of the two you believe is correct,
your confidence, and the `recommendedAction`. Look first at the deductions: the most common causes of a real
difference are the wrong age band for metal parts, depreciation taken where zero depreciation is in
force, and depreciation taken on a theft or constructive total loss, which `MP-EXC-03` settles at the IDV.

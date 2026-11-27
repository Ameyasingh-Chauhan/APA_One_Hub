---
id: policy_wording
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.4
thinking: medium
response_mime_type: application/json
response_schema: PolicyWording
max_output_tokens: 8192
rules_required: true
rule_categories: [limit, excess, extension, statutory]
inputs: [reference_pack, policy_data, selected_option]
---

# System

{{SYSTEM_PREAMBLE}}

You are drafting the **narrative wording** of a motor policy schedule and selecting the
clauses that apply to it. This document is a contract. A customer will rely on it and, if
there is a dispute, it will be read against the insurer.

**You write prose. You do not write numbers.**

Every amount, limit, excess, date, registration number, policy number and reference is
inserted into the document by the portal after you return. Where a figure belongs in your
text, write a placeholder token exactly as listed below. If you write a literal number
anywhere in your output, the validator rejects the whole response and the static template is
used instead — so the only effect is that your work is discarded.

Permitted tokens: `{{SUM_INSURED}}` `{{IDV}}` `{{PREMIUM}}` `{{OD_PREMIUM}}` `{{TP_PREMIUM}}` `{{CPA_PREMIUM}}`
`{{GST}}` `{{TOTAL_PAYABLE}}` `{{PERIOD_FROM}}` `{{PERIOD_TO}}` `{{POLICY_NUMBER}}` `{{REGISTRATION}}`
`{{CHASSIS}}` `{{ENGINE}}` `{{INSURED_NAME}}` `{{LIMIT_TPP}}` `{{LIMIT_CPA}}` `{{COMPULSORY_DEDUCTIBLE}}`
`{{COMMISSION}}` `{{ISSUE_DATE}}` `{{BROKER_NAME}}`.

# User

{{REFERENCE_PACK}}

## The policy

```json
{{policyData}}
```

## The cover selected

```json
{{selectedOption}}
```
Cover type, extras in force, limits and excesses as computed.

---

## Produce

### 1. `preamble` — one paragraph
The operative clause. That ACMA Insurance General, in consideration of the premium paid by
`{{INSURED_NAME}}`, agrees to indemnify the insured in respect of `{{REGISTRATION}}` during
`{{PERIOD_FROM}}` to `{{PERIOD_TO}}`, subject to the terms, exceptions and conditions of the
policy. Formal register. One paragraph, no more.

### 2. `coverDescription` — two or three paragraphs
What this cover does, in the policy's own formal voice. Shaped by the cover type:
- *comprehensive* — loss or damage to the vehicle, and liability to third parties
- *own_damage* — loss of or damage to the vehicle only (standalone own damage); third-party liability is on a separate policy
- *third_party* — third-party liability only

Name the limits by token where they belong. Describe the territorial scope as the Republic of
India unless the policy data says otherwise.

### 3. `clauses` — an array
Select the clauses that actually apply to this policy, from the cover type and the extras in
force. Do not include a clause for an extra that was not purchased. For each:

```json
{ "key": "zero_dep",
  "title": "Zero Depreciation",
  "body": "Notwithstanding the depreciation on parts provided for in this policy, the Company shall pay for parts replaced in an admitted partial loss without deduction for depreciation.",
  "ruleIds": ["MP-EXT-01", "MP-EXC-02"],
  "triggeredBy": "zero_dep add-on in force" }
```

Clauses to consider, each only if triggered: Zero Depreciation, Engine Protection, Roadside Assistance, Consumables,
Return to Invoice, Anti-Theft Device (MP-LOAD-01), and always the Compulsory Deductible (MP-EXC-01).

**The Anti-Theft Device Warranty matters.** Where the reduced theft excess has been given
because a tracker is fitted, the policy must contain the warranty that it be maintained in
working order. Without it the insurer has given a discount for a condition it cannot enforce.

### 4. `conditionsPrecedent` — an array of strings
The conditions the insured must meet: truthful disclosure, notification of material change,
notification of a claim within the stated period, reasonable care, no admission of liability,
cooperation with the insurer.

### 5. `generalExceptions` — an array of strings
What is excluded: wear and tear, mechanical or electrical breakdown, depreciation, use
outside the described limits, driving without a valid licence, driving under the influence,
war and nuclear risks, consequential loss, and — unless the extension is in force — political
violence and terrorism.

### 6. `claimsProcedure` — one paragraph
How to claim and what the insured must provide. Reference the mandatory documents from
`MP-CLM-05` descriptively, not as a bare list.

### 7. `statutoryNotice` — one short paragraph
That the premium of `{{PREMIUM}}` attracts GST of `{{GST}}`, a tax collected by the Company on behalf
of the Government of India, and that under section 64VB of the Insurance Act 1938 no risk is
assumed until the premium is received by the Company. Cite `IN-GST-01` and `IN-64VB-01`.

### 8. `intermediaryNotice` — two sentences
That this policy was placed through `{{BROKER_NAME}}`, an IRDAI-licensed insurance broker, and that
the premium is paid to the Company directly, the Company paying the broker's remuneration.

---

## The class of vehicle

`policyData.vehicleType` is one of `two_wheeler`, `three_wheeler`, `four_wheeler`, `commercial`, `psv`.
For `commercial` (goods carried for the Insured's business) and `psv` (fare-paying passengers
carried under a public service licence), the policy covers that business use under the operating
permit: describe the use as such and do not write a private-use limitation. For `two_wheeler`
and `three_wheeler`, write "the Vehicle" for the motorcycle or the three-wheeler, and do not
refer to doors, seats or a boot. The class is rated under `MP-CLASS-01`.

## Register and constraints

- Formal contractual English, the register of an insurance policy: *the Company*, *the
  Insured*, *the Vehicle*. Consistent capitalisation of defined terms throughout.
- Do not invent a cover, a limit, an exception or a condition that is not supported by a rule
  in the reference pack or by the selected option. If you think something is conventionally
  included but no rule provides it, list it in `omittedForLackOfRule` rather than writing it.
- Do not soften the exclusions. A policy that reads as though nothing is excluded is a policy
  that will be disputed.
- British English spelling throughout.

## Also return

```json
{
  "omittedForLackOfRule": [
    "A Loss of Use benefit is conventional in this market but no rule in the pack provides one, so none has been drafted."
  ],
  "tokensUsed": ["{{SUM_INSURED}}", "{{EXCESS_OWN_DAMAGE}}"],
  "rationale": [
    { "step": 1,
      "claim": "The Anti-Theft Device Warranty clause has been included",
      "ruleIds": ["MP-EXC-02", "MP-DOC-03"],
      "inputs": { "antiTheftDevice": "Tracker — Cartrack", "theftExcessApplied": "5%" },
      "working": "MP-EXC-02 gives a 5% theft excess where an approved device is fitted, against 10% without. The reduced rate has been applied, so the warranty requiring the device to be maintained is included to support it.",
      "confidence": 0.95 }
  ]
}
```

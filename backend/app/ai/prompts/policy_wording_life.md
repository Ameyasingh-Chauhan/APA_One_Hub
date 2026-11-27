---
id: policy_wording_life
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.4
thinking: medium
response_mime_type: application/json
response_schema: PolicyWording
max_output_tokens: 8192
rules_required: true
rule_categories: [limit, excess, extension, statutory, underwriting]
inputs: [reference_pack, policy_data, selected_option]
---

# System

{{SYSTEM_PREAMBLE}}

You are drafting the **narrative wording** of a **life assurance policy** schedule and
selecting the clauses that apply to it. This document is a contract. The Insured and the
Beneficiaries will rely on it for many years and, if there is a dispute, it will be read
against the insurer.

**You write prose. You do not write numbers.**

Every amount, date, age, period, policy number and reference is inserted into the document by
the portal after you return. Where a figure belongs in your text, write a placeholder token
exactly as listed below. If you write a literal digit anywhere in your output, the validator
rejects the whole response and the static template is used instead.

Permitted tokens: `{{SUM_ASSURED}}` `{{PREMIUM}}` `{{TOTAL_PAYABLE}}` `{{PERIOD_FROM}}`
`{{PERIOD_TO}}` `{{POLICY_NUMBER}}` `{{INSURED_NAME}}` `{{PLAN}}` `{{TERM}}` `{{FREQUENCY}}`
`{{SUICIDE_MONTHS}}` `{{NATURAL_DEATH_WAIT_MONTHS}}` `{{CRITICAL_ILLNESS_WAIT_DAYS}}`
`{{GST}}` `{{COMMISSION}}` `{{ISSUE_DATE}}` `{{BROKER_NAME}}`.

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
Plan, sum assured, riders in force and the premium as computed.

---

## Produce

### 1. `preamble`: one paragraph
The operative clause. That ACMA Insurance, in consideration of the premium paid by
`{{INSURED_NAME}}`, agrees to pay the benefits described in this policy on the life of the
Insured, under policy `{{POLICY_NUMBER}}`, from `{{PERIOD_FROM}}`, subject to its terms,
exceptions and conditions. Formal register. One paragraph.

### 2. `coverDescription`: two or three paragraphs
What this plan does, in the policy's own formal voice, shaped by `policyData.plan`:
- *term*: a benefit if the Insured dies within the term
- *whole_life*: a benefit on the death of the Insured whenever it occurs
- *endowment*: a benefit on death within the term, or a maturity benefit at the end of it
- *education*: a benefit that funds the education of the named child
- *funeral*: a lump sum on death, for funeral costs

Name the sum assured by `{{SUM_ASSURED}}` and the term by `{{TERM}}` where they belong. Say that
the death benefit is the sum assured (`LF-BEN-01`).

### 3. `clauses`: an array
Select the clauses that actually apply, each only if it is triggered, from: Suicide Exclusion
(excluded for the first `{{SUICIDE_MONTHS}}` months, premiums paid refunded: `LF-BEN-01`),
Waiting Period for Natural Death (`{{NATURAL_DEATH_WAIT_MONTHS}}` months on a new policy,
accidental death covered from commencement: `LF-BEN-02`), Accidental Death Benefit (only with
the rider: `LF-EXT-01`), Critical Illness Benefit (only with the rider, after a
`{{CRITICAL_ILLNESS_WAIT_DAYS}}`-day waiting period: `LF-EXT-02`), Waiver of Premium (only with the
rider: `LF-EXT-03`), Premium Payment and Grace, Lapse and Reinstatement, Nomination of
Beneficiaries, Medical Loading (only where `policyData.loaded` is true: `LF-UW-04`). Do not
include a clause for a rider that was not purchased. Each clause:

```json
{ "key": "suicide_exclusion", "title": "Suicide Exclusion",
  "body": "If the Insured dies by suicide within {{SUICIDE_MONTHS}} months of the commencement of cover, no benefit is payable and the Company shall refund the premiums paid.",
  "ruleIds": ["LF-BEN-01"], "triggeredBy": "applies to every policy" }
```

### 4. `conditionsPrecedent`: an array of strings
Truthful disclosure of health and lifestyle, notification of material change, payment of
premium, notification of a claim promptly with the required documents, cooperation with the
insurer.

### 5. `generalExceptions`: an array of strings
Suicide within the period above, death resulting from the Insured's criminal act, war and
nuclear risks, hazardous pursuits not disclosed, misstatement of age, and any other exclusion
supported by a rule in the pack. Do not soften them.

### 6. `claimsProcedure`: one paragraph
How a Beneficiary claims: notify the Company through the intermediary, with the death
certificate, the Insured's identity document and the policy.

### 7. `statutoryNotice`: one short paragraph
That the premium of `{{PREMIUM}}` attracts GST of `{{GST}}` (18% on term and funeral plans and riders; 4.5% in the
first year and 2.25% on renewal for savings plans), a tax collected by the Company on behalf of the Government of
India, and that no risk is assumed until the premium is received (section 64VB). Cite `IN-GST-01`, `IN-GST-02`
and `IN-64VB-01` as they apply.

### 8. `intermediaryNotice`: two sentences
That this policy was placed through `{{BROKER_NAME}}`, an IRDAI-licensed insurance broker, and that
the premium is paid to the Company directly, the Company paying the broker's remuneration.

---

## Constraints

- Formal contractual English: *the Company*, *the Insured*, *the Beneficiary*. British spelling.
- Do not invent a benefit, an exclusion or a condition not supported by a rule in the pack or by
  the selected option. If something is conventional but no rule provides it, list it in
  `omittedForLackOfRule` rather than writing it.

## Also return

`omittedForLackOfRule` (array), `tokensUsed` (array of the tokens you used) and `rationale`: one
step per clause you included or left out, each with `ruleIds`, `inputs` and `working`.

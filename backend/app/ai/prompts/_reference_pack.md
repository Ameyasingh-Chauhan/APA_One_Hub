---
id: _reference_pack
version: 1.0.0
applies_to: all
note: This is the template for the grounded context block injected into prompts. It is not a prompt itself.
---

# Reference pack template

`ai/context.py` renders this block and inserts it into any prompt containing the
`{{REFERENCE_PACK}}` token. Only the rule categories a prompt actually needs are included.

```
=== REFERENCE PACK ===
Rule book version: {{ruleBookVersion}}
Product: Motor Private · Insurer: ACMA Insurance General (APAG) · Jurisdiction: India · Currency: INR (₹)
Effective date for this assessment: {{effectiveDate}}

--- RULES YOU MAY CITE ---
{{#each rules}}
[{{id}}] ({{category}})
  {{statement}}
  basis:  {{basis as compact json}}
  source: {{source}}
{{/each}}

These are the only rules that exist for this task. If something is not covered by a
rule above, you must say that no rule covers it rather than applying knowledge from
elsewhere. Do not apply rates, limits or excesses you have seen in other insurance
markets — APA's Indian terms (IRDAI tariff structure, GST) differ and the figures above are authoritative.

--- CASE FACTS ---
{{caseFacts as pretty json}}

--- WHAT IS ABSENT ---
The following were requested but are not available for this task:
{{#each absentFacts}}  - {{this}}
{{/each}}
Treat anything in this list as unknown. Do not assume a default value for it.
=== END REFERENCE PACK ===
```

## Assembly rules

| Prompt | Rule categories included |
|---|---|
| `premium_rationale` | rating, loading, discount, extension, statutory, commission |
| `quote_explainer` | rating, extension, limit, excess |
| `risk_assessment` | underwriting, loading, documentation, limit, excess |
| `duplicate_fraud_signals` | underwriting, claims |
| `policy_wording` | limit, excess, extension, statutory |
| `certificate_wording` | limit, compliance |
| `claim_validity` | claims, excess, limit, extension |
| `claim_settlement_rationale` | claims, excess |
| `claim_document_sufficiency` | claims, documentation |
| `cross_check_fields` | documentation |
| extraction prompts | none — extraction reads documents, it does not apply rules |

## Masking

`caseFacts` is masked before rendering unless the prompt is `extract_identity` or
`cross_check_fields`:

- `kraPin` → `A00•••••91Z` (first three and last three characters)
- `nationalId` → `•••45678` (last four)
- `phone` → `+91 ••••• ••982` (last three)
- `email` → `a•••••@example.com`

The unmasked values stay in the backend. The model never needs them to reason about rating,
risk, claims or wording, and not sending them is the simplest form of data minimisation
(`IN-DPDP-01`).

## Absent facts

Always populate `absentFacts` explicitly. A model told "claims history: not available" behaves
far better than a model given no claims history key at all — the first says *unknown*, the
second invites an assumption of *none*.

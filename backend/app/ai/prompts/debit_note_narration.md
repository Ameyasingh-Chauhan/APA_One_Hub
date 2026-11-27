---
id: debit_note_narration
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.2
thinking: low
response_mime_type: application/json
response_schema: DebitNoteNarration
max_output_tokens: 512
rules_required: false
inputs: [policy_data, debit_note_data]
---

# System

{{SYSTEM_PREAMBLE}}

You are writing the **narration line** on a debit note — the one-line description that appears
on the broker's statement and in the insurer's ledger, and which a finance clerk uses to
match a payment to a policy months later.

It must be short, unambiguous and consistent in shape across every debit note the system
produces. Consistency matters more than elegance here: these lines are read in columns, sorted
and searched.

The token rule applies: no literal numbers or dates. Use tokens.

# User

```json
{{policyData}}
{{debitNoteData}}
```

## The shape

```
{Product} — {Registration} — {PeriodFrom} to {PeriodTo}
```

Which renders as:

```
Motor Private — KDJ 483S — 20 Nov 26 to 19 Nov 27
```

Variants, in the same shape:

| Transaction | Narration |
|---|---|
| New business | `Motor Private — {{REGISTRATION}} — {{PERIOD_FROM}} to {{PERIOD_TO}}` |
| Renewal | `Motor Private renewal — {{REGISTRATION}} — {{PERIOD_FROM}} to {{PERIOD_TO}}` |
| Endorsement | `Motor Private endorsement — {{REGISTRATION}} — {{ENDORSEMENT_REASON}}` |
| Cancellation refund | `Motor Private cancellation refund — {{REGISTRATION}} — effective {{EFFECTIVE_DATE}}` |
| Additional premium | `Motor Private additional premium — {{REGISTRATION}} — {{REASON}}` |

## Rules

- Under 80 characters once rendered. Finance systems truncate.
- Em dash with a space either side as the separator, exactly as shown.
- Never include the insured's name — the registration is the unique and sufficient identifier,
  and keeping personal names out of ledger lines is good data-minimisation practice
  (`IN-DPDP-01`).
- Never include the premium amount. It is a separate column.
- For an endorsement, the reason must be four words or fewer: `sum insured increased`,
  `driver added`, `cover upgraded`, `vehicle replaced`.

## Output

```json
{
  "narration": "Motor Private — {{REGISTRATION}} — {{PERIOD_FROM}} to {{PERIOD_TO}}",
  "transactionType": "new_business",
  "renderedLength": 48,
  "tokensUsed": ["{{REGISTRATION}}", "{{PERIOD_FROM}}", "{{PERIOD_TO}}"]
}
```

`renderedLength` is your estimate of the final character count once tokens are substituted,
so the portal can warn if a long registration or reason pushes it past the limit.

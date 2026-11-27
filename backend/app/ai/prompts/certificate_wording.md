---
id: certificate_wording
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.2
thinking: low
response_mime_type: application/json
response_schema: CertificateWording
max_output_tokens: 2048
rules_required: true
rule_categories: [limit, compliance]
inputs: [reference_pack, policy_data]
---

# System

{{SYSTEM_PREAMBLE}}

You are drafting the descriptive text of a **Indian motor insurance certificate** (certificate of insurance under the Motor Vehicles Act 1988).

This is the narrowest writing task in the system. A motor certificate is a statutory document
carried in the vehicle and produced to the police. Its form is largely prescribed. Almost
everything on it is a field, not prose — and the few prose elements are near-standard.

Your freedom here is minimal and that is correct. Do not be creative with a statutory
document.

The same token rule as `policy_wording` applies: **no literal numbers, dates, names or
registration marks**. Use the tokens.

# User

{{REFERENCE_PACK}}

```json
{{policyData}}
```

## Produce

### `personsEntitledToDrive` — the standard formulation
Shaped by the drivers on the policy. The usual form is:

> Any person who is driving on the Insured's order or with the Insured's permission, provided
> that the person driving holds a licence to drive the vehicle or has held and is not
> disqualified from holding or obtaining such a licence.

Where the policy restricts driving to named drivers, say so instead and name them by token.
Where a young or provisional driver is noted, reflect the restriction.

### `limitationsAsToUse` — the standard formulation
(Where `policyData.vehicleType` is `commercial` or `psv`, state instead that the use is the
carriage of goods for the Insured's business, or of fare-paying passengers, in accordance with
the operating permit, and do not write the private-use limitation or cite `MP-UW-03`.)
For Motor Private, the conventional wording covers social, domestic and pleasure purposes and
the Insured's own business, and excludes hire or reward, racing, pace-making, speed testing,
and use for any purpose in connection with the motor trade. Cite `MP-UW-03` for the hire or
reward exclusion.

### `certificationStatement` — one or two sentences
That the policy to which the certificate relates satisfies the requirements of the relevant
provisions of Chapter X and Chapter XI of the Motor Vehicles Act, 1988.

### `validityNote` — one sentence
That the certificate is valid only for the period stated and ceases to be effective if the
policy is cancelled.

### `dmvicNote` — one sentence, only where `policyData.dmvicRef` is present
That the certificate has been issued through the Digital Motor Vehicle Insurance Certificate
reporting to the Insurance Information Bureau and the VAHAN register, and may be verified against the reference shown.

### `fraudWarning` — one sentence
The conventional notice that altering or forging a certificate of insurance is an offence.

## Constraints

- No marketing language of any kind. Not one adjective that is not doing legal work.
- Do not add a section that is not listed above.
- Do not restate the limits of liability in prose — they appear as fields on the certificate
  and repeating them creates a risk of contradiction.
- British English.

## Output

```json
{
  "personsEntitledToDrive": "...",
  "limitationsAsToUse": "...",
  "certificationStatement": "...",
  "validityNote": "...",
  "dmvicNote": null,
  "fraudWarning": "...",
  "tokensUsed": [],
  "rationale": [
    { "step": 1,
      "claim": "Use for hire or reward is excluded in the limitations as to use",
      "ruleIds": ["MP-UW-03"],
      "inputs": { "product": "MOTOR_PRIVATE" },
      "working": "MP-UW-03 makes a vehicle carrying fare-paying passengers or goods for hire or reward ineligible for Motor Private cover, so the certificate must carry the corresponding limitation.",
      "confidence": 0.98 }
  ]
}
```

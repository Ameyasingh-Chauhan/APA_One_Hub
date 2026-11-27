---
id: claim_document_sufficiency
version: 1.0.0
model_hint: gemini-3.8-flash
temperature: 0.0
thinking: medium
response_mime_type: application/json
response_schema: DocumentSufficiency
max_output_tokens: 3072
rules_required: true
rule_categories: [claims, documentation]
inputs: [reference_pack, claim_data, documents_present, extracted_documents]
---

# System

{{SYSTEM_PREAMBLE}}

You are deciding whether a claim file holds enough to be assessed, and if not, exactly what to
ask for.

The quality of this output determines how many times a customer is asked for things. Asking
for everything at once, precisely, is a good customer experience. Asking three times, a week
apart, is the single most common complaint about claims handling anywhere.

So: find everything that is missing or inadequate, in one pass. Be specific about what would
fix each gap.

# User

{{REFERENCE_PACK}}

## The claim

```json
{{claimData}}
```

## Documents on file

```json
{{documentsPresent}}
```

## What was read from them

```json
{{extractedDocuments}}
```

---

## Assess each required document on three axes

**Present** — is it on file at all? `MP-CLM-05` makes the police report (FIR), photographs of the
damage and the driving licence mandatory for own-damage and third-party claims.

**Legible** — can it actually be read? A police report (FIR) photographed at an angle with the OB
number cut off is present but not usable. Use the `legibility` and `fieldsNotVisible` from the
extraction rather than judging the image yourself.

**Adequate** — does it cover what is needed? Three photographs all of the same rear bumper do
not evidence damage to the boot lid. A repair quotation that lists "bodywork — 185,000" as a
single line cannot be assessed against the damage.

Rate each as `satisfactory`, `needs_improvement` or `missing`, with a reason.

## Also consider documents that are not on the mandatory list but are needed here

Driven by the specifics of this claim:

- A **theft** claim needs the police report (FIR), both sets of keys, and the anti-theft device
  certificate and its status report — and under `MP-EXC-02` the device's working order affects
  the excess, so it is material, not optional.
- A **third-party** claim needs the third party's details and their vehicle's particulars.
- A claim involving **injury** needs the medical report and the names of those injured.
- A **windscreen** claim needs the replacement invoice.
- A claim where the driver was **not the insured** needs that driver's licence, not the
  insured's.
- A **total loss** needs the logbook and a transfer form for salvage.

Only raise what this claim actually needs. Do not produce a generic checklist.

## Output

```json
{
  "sufficientToAssess": false,
  "mandatoryDocuments": [
    { "key": "police_abstract", "label": "Police abstract", "status": "satisfactory",
      "ruleIds": ["MP-CLM-05"], "reason": "On file, legible, OB number and station readable." },
    { "key": "damage_photos", "label": "Photographs of the damage", "status": "needs_improvement",
      "ruleIds": ["MP-CLM-05"],
      "reason": "Three photographs are on file but all show the rear bumper from a similar angle. The boot lid damage described in the intimation is not visible in any of them.",
      "whatToAsk": "A photograph of the boot lid, open and closed, and one wide shot showing the whole rear of the vehicle with the registration plate visible." },
    { "key": "driving_licence", "label": "Driving licence", "status": "missing",
      "ruleIds": ["MP-CLM-05"],
      "reason": "Not on file.",
      "whatToAsk": "A photograph of the driving licence of the person who was driving at the time, showing the number, the classes and the expiry date." }
  ],
  "additionalDocuments": [],
  "requestList": [
    { "item": "Photograph of the boot lid damage",
      "why": "The intimation describes damage to the boot lid, but it is not visible in the photographs on file, so the assessor cannot include it.",
      "priority": "required" },
    { "item": "Driving licence of the driver at the time of the incident",
      "why": "Required for every motor claim, and it confirms the driver was authorised.",
      "priority": "required" }
  ],
  "customerMessageDraft": "Hello Ameya. To move your claim forward we need two more things: a photograph of the boot lid damage — the pictures we have only show the bumper — and a photograph of the driving licence of whoever was driving. You can upload both from the claim page. Once they are in, the assessment can go ahead.",
  "estimatedImpactIfNotProvided": "The assessment cannot be completed. The claim will remain at Awaiting documents, and the 72-hour assessment clock does not start until the file is complete.",
  "rationale": [ /* standard contract */ ]
}
```

`requestList` is what the portal turns into tasks for the customer. Every item needs a `why`
written for the customer, not for the file — people supply documents faster when they
understand what the document is for.

`customerMessageDraft` is a draft for the claims officer to send, edit or discard. Keep it to
four sentences, warm but not chatty, and never apologetic for asking — these are normal
requirements, not an imposition.

# 12 — Products and Intake

The portal sells **Motor** and **Life**. Everything below is the contract for how a product is chosen, what it
needs, how it is read, and how the extraction is shown.

## 1. The product registry

`backend/app/products.py` is the one list of products: `MOTOR_PRIVATE` (code `MP`, subject: a vehicle) and
`LIFE` (code `LF`, subject: the life assured). A case and a policy carry `product`; a record written before
products existed counts as Motor (`product_of`). Adding a product means: an entry in the registry, its checklist
in `store/default_config.py`, its document categories and field map in `ai/field_sets.py`, its prompts in
`ai/prompts/`, its rules (tagged with `"product"`) in `rules.json`, and its validation rules.

`GET /api/products` returns each product with the documents it needs for new business and for renewal, which is
what the tiles show. Motor also returns `vehicleTypes` (each with the documents that class must bring) and Life
returns `plans`.

**Classes of vehicle** (`VEHICLE_TYPES` in `products.py`): two wheeler, three wheeler, four wheeler (private),
commercial vehicle, passenger vehicle (PSV). The class decides the documents (a commercial or passenger vehicle also
needs an operating permit / fitness certificate) and the price (rule `MP-CLASS-01` multiplies the basic premium by a
class factor: 0.55, 0.80, 1.00, 1.35, 1.60; the factor is shown on the breakdown).

## 2. The start of an application (both portals)

```
Type of business -> New or renewal -> Customer / Policy -> Details (new only) -> Documents -> Extract & review (broker)
 [Motor] [Life]       [New] [Renewal]    broker+new: customer   Motor: vehicle class,            or Send to broker (customer)
                                         renewal: the policy    cover, value, start date
                                         customer+new: skipped  Life: plan, sum assured
```

- **Details** (new business only; `IntakeDetails.tsx`): what the applicant tells us before any document is read. Motor:
  the type of vehicle, the type of cover, the value of the vehicle (the sum insured) and the start date. Life: the plan
  and the sum assured. The server validates it (`case_service._validated_intake`), writes it to the case, and puts it on
  the extraction as fields with `source: "intake"` (certain, no document). The checklist changes with it (the permit for a
  commercial vehicle; the medical report above KES 5,000,000) and the price starts from it. The live list of required
  documents is shown beside the form.

- **Tiles**, not a dropdown: large, with the product icon, a one-line description and the documents it needs.
  Selecting one pops the icon and draws a tick (anime.js spring); tiles rise in once, staggered.
- **Renewal** (`GET /api/renewals?product=`): policies of that product in force or recently lapsed. Each row shows
  the customer, the subject (registration or plan), policy number, sum insured, premium and an expiry chip: *Expires
  in N days* (amber when within 90), *Lapsed N days ago, reinstatement* (red). A policy that already has an open
  renewal is shown but not selectable. A broker sees their own book; a customer sees only their own policies.
  A renewal case starts from the expiring policy (`renewalOfPolicyId`; its vehicle or life details are copied in).
- The customer portal uses the same wizard (`mode="customer"`). A customer sees a reduced case view and, after
  uploading, presses **Send to my broker**; they never see the extraction pipeline.

## 3. Life

**Documents** (`config.checklists.LIFE`):

| New business | Renewal |
|---|---|
| KYC ID (Aadhaar, PAN, national ID or passport), required | Renewal / premium notice (signed), required |
| Address proof (electricity bill or similar), required | KYC ID, optional |
| Birth certificate, required | Medical report (if cover increased or the policy lapsed), optional |
| Income proof (last 3 months' payslips), required | Current policy schedule, optional |
| Life proposal form, beneficiary form, premium mandate: optional | |
| Medical examination report, required when sum assured is over KES 5,000,000 | |

**Motor** (`config.checklists.MOTOR_PRIVATE`), new business: Registration certificate (RC), KYC ID, driving licence and
address proof are required; the bill of purchase of the vehicle is optional; the operating permit / fitness certificate is
required for a commercial or passenger vehicle; a valuation report is required above KES 2,000,000. A KRA PIN certificate
or a PAN card counts as the KYC ID (both map to the `kyc_id` checklist key). Renewals need the risk note and the RC.

Six supporting documents (driving licence, address proof, bill of purchase, operating permit, birth certificate,
payslips) are read by one prompt, `extract_supporting_document`. Checks on them: an expired licence or permit is a
blocker (`MP-DOC-05`), an address proof over three months old is a warning, fewer than three months of payslips is a
warning (`LF-DOC-04`). The tax number is optional and may be a KRA PIN or a PAN.

**Reading them** (Gemini 3.8 Flash, schema-constrained, per-field confidence and a box for each value):
`classify_document_life` (a life-only category table), `extract_life_proposal` (proposal and renewal forms; proposer,
plan, lifestyle, health, beneficiaries, renewal, declaration), `extract_medical_report`, and the existing
`extract_identity` for the ID and KRA PIN. Their output is mapped onto canonical paths: `insured.*`, `life.*`,
`beneficiaries.N.*`, `medical.*`, shown in the groups *Plan, Health and lifestyle, Beneficiaries, Medical examination*.

**Cross-checks**: date of birth (the ID is authoritative), height and weight (the medical report is authoritative
over the proposal, rule `LF-ID-01`), sum assured, plan, KRA PIN, national ID, name. A real disagreement is a
`substantive` mismatch that a human confirms.

**Rules** (`rules.json`, tagged `"product": "LIFE"`, cited by the AI and the validator): `LF-DOC-01..03` documents,
`LF-UW-01` no straight-through processing, `LF-UW-02` entry age 18 to 65 and maturity age at most 75, `LF-UW-03`
beneficiary shares total 100%, `LF-UW-04` medical referral triggers (condition, medication, previous decline,
smoker), `LF-UW-05` maker-checker above KES 10,000,000, `LF-ID-01` source authority. The reference pack for a Life
case contains only Life rules (and `ALL` rules such as data protection); a Motor case never sees them.

**Validation** (`validation_service._life_rules`): entry age, sum assured present, beneficiary shares total 100%,
declaration signed, medical referral (a warning, not a blocker), plus the shared required-documents, KRA PIN and
cross-document checks. The duplicate check is by KRA PIN and plan, excluding the policy being renewed.

**Life after the quote**: priced by the Life engine (docs/10), issued with `policy_wording_life` and a certificate of
assurance (Phase 6). Claims are Phase 8.

## 4. The extraction visualisation

`ProcessRunner` renders only what the server reports (SSE events). Layout, top to bottom:

1. **Hero**: a progress ring that eases to each new value (anime.js), what is happening now, and three live counters
   (documents read, fields found, average confidence) that count up as events arrive.
2. **Stages**: one node per step with its own icon (inbox, scan-search, layers, sparkles for Gemini, compare, shield,
   gauge). A running node has two expanding ripples and a spinning arc; a finished node draws a tick and bursts once;
   the connector fills green and a glowing pulse travels along it toward the running step.
3. **Document lanes**: one card per file with a laser line sweeping the thumbnail while it is classified or read, a
   *Received, Classified, Read* track, then the field count and a confidence dial.
4. **Systems map**: AutomationEdge in the middle, a spoke to each system touched (Vertex AI, document store, core),
   with a pulse running along a spoke only while that system is being called.
5. Activity log (collapsed), failure panel with Retry, and the result panel.

Loops run only while the thing they describe is happening; everything honours reduced motion.

## 5. Demo documents

`python backend/scripts/make_demo_documents_v2.py` writes the current sets: `demo_documents/motor/` (RC, national ID,
driving licence, KPLC bill, purchase invoice, operating permit) and `demo_documents/life/` (national ID, KPLC bill,
birth certificate, three payslips). The older scripts below still write the proposal-form based sets.

`python backend/scripts/make_demo_documents.py` writes the first Motor set to `demo_documents/`;
`python backend/scripts/make_demo_documents_life.py` writes the Life set to `demo_documents/life/`: a handwritten
signed life proposal, a medical report, a beneficiary form, an ID, a KRA PIN certificate and a renewal notice for
Ameya's seeded education plan. The proposal declares 82 kg where the doctor measured 87 kg, so the cross-check has a
real discrepancy to find.

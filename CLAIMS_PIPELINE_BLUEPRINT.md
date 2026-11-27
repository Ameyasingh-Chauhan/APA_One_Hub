# Claims Audit Pipeline: Blueprint

This file explains how the **Claims Analysis** pipeline in this repo works, end to end. It is written so you can rebuild the same kind of pipeline (or a better one) for another project. It covers:

- **Part A:** how the current pipeline works: inputs, processing, the checks it runs, and how the result is produced.
- **Part B:** a blueprint for rebuilding it: architecture, data contracts, prompt templates, rules, formulas, and validation.
- **Part C:** how to adapt it to other domains, plus a build checklist.

> `Explanation.md` (repo root) has a more detailed code walkthrough and the verbatim prompt. This file is the **design / reuse** view.

---

# PART A: How the current pipeline works

## A1. In one paragraph

The user uploads up to 10 claim documents (PDFs or images: discharge summary, final bill, pharmacy bills, lab reports, ID card, handwritten notes) and picks a **tariff Excel file**. The backend renders every PDF page to an image and turns the **whole tariff workbook into CSV text**. It then makes **one multimodal LLM call** (Gemini on Vertex AI, temperature 0.1) with three inputs: a long "Senior Medical Claims Auditor" prompt, the tariff text, and every page image. The model reads everything, including handwriting. It extracts the patient and claim facts, runs 7 detection modules, compares every billed line against the tariff, and returns a **Markdown audit report** that ends with *Total Excess*, *Hold & Deduct*, and *Settle Claim For*. The backend stores the Markdown (in memory and in PostgreSQL). The frontend splits it on `## ` headings, renders the tables, and can export a PDF.

**Key fact:** no Python code does any checking or arithmetic. The LLM does all the extraction, matching, maths, and judgement.

## A2. Flow

```
[React] ClaimsAnalysis.tsx
   1. GET  /api/claims/excel-files            -> list tariffs in backend/app/reference/
   2. POST /api/upload-batch  (<=10 files, <=10MB each) -> saved server paths
   3. POST /api/claims/start {upload_ids, upload_paths, excel_path} -> analysis_id
[React] ClaimsAnalysisResults.tsx
   4. poll GET /api/claims/status/{id} every 2s   (processing | success | error)
   5. GET /api/claims/result/{id} -> { result: { analysis: "<markdown>" , ...} }
         -> parseMarkdownResponse() -> cards + tables -> jsPDF export

[FastAPI] routers/claims.py
   start_claims_analysis()  -> validate paths, create id "claims_YYYYMMDD_HHMMSS_xxxxxxxx",
                               put {status: processing} in memory, schedule BackgroundTask
   background_claims_analysis() -> DB row "processing" -> run -> DB row final
        |
        v
   services/claims_analyzer_optimized.py  (thin wrapper)
        |
        v
   services/claims_analyzer_separated.py  analyze_claims_data()
        a. each file -> PIL images (PDF pages rendered at 2x, then resized so longest edge <=1024px, RGB)
        b. tariff .xlsx (all sheets) -> "### SHEET: name (rows, cols)\n<csv>" text block
        c. parts = [prompt, "UPLOADED DOCUMENTS: names", "TARIFF DATA: ...", jpeg1, jpeg2, ...]
        d. vertex_client.generate_text(parts, {temperature 0.1, topP 0.95, topK 40}, timeout=600)
        |
        v
   services/vertex_client.py -> POST .../models/{VERTEX_MODEL}:generateContent (service account)
        |
        v
   Markdown report -> CLAIMS_ANALYSIS_RESULTS[id] + claims_analysis_history (JSONB)
```

## A3. Inputs

| Input | Form | Notes |
|---|---|---|
| Claim documents | PDF / JPG / PNG / BMP / GIF / TIFF | Every page becomes one image. Unsupported files are skipped without an error. |
| Tariff workbook | `.xlsx` in `backend/app/reference/` | **Every** sheet is sent as CSV. |
| Prompt | Hard-coded in `build_analysis_prompt()` | Role + rules + 7 modules + strict output format. |

### Tariff workbook structure (`FINAL_Master_Tariff.xlsx`)

| Sheet | Columns | Used for |
|---|---|---|
| `Sheet1_Master_All` (78 rows) | Category, Sub-Category, Service, Min Rate, Max Rate, Billing Type (Package/Actual/Both), Implant Cost | General price ceilings |
| `Diagnostics_Pathology` (307 rows) | Service, Min, Max, Billing Type | Lab test ceilings |
| `Diagnostics_Radiology_Nuclear`, `Surgery_Minor`, `Surgery_Major`, `Surgeon_Professional_Fees`, `OT_Hospital_Charges`, `Bed_Charges_Ward_Wise`, `ICU_CCU_NICU`, `Cardiology_*` | same | Per-category ceilings |
| `Packages` | ..., `LOS Limit (Days)` | Package ceilings |
| `Rules_Exclusions` | Rule rows (e.g. "Implants extra", "High-risk cases → package break") | Business rules written as text |
| `COVID_Treatment_Processes` | Phase, Test, Mandatory, **Typical Frequency**, Rate | Frequency norms (necessity / over-testing) |
| `COVID_Process_Tariff_Mapping` | Clinical step → tariff item, Billing Basis | Maps clinical steps to billable items |
| `COVID_Package_Rules` | Severity, Includes, ICU/O2/Ventilator included, **LOS limit**, Min/Max package cost | Package bundling + LOS caps |
| `Oxygen_Ventilator_Costing` | Service, Min, Max, **Billing Unit (Per day)** | Per-day ceilings |

The pattern to copy: **(1) price ceilings per item, (2) billing unit, (3) package / bundling rules, (4) frequency and LOS norms, (5) exclusions.** Most of the "smart" checks depend on (3) to (5). Where those are missing, the model falls back on its own general knowledge, which you cannot audit.

## A4. What the current pipeline checks (the 7 modules + extraction)

### Step 1: Deep extraction ("Data Extraction Lock")
Cross-verify across at least 3 documents:
- Patient name (exact spelling, aliases, typos)
- Age / gender
- Member ID / policy number (exact alphanumeric string)
- Admission / discharge date and time
- **Claimed amount**: tell apart *Total Bill*, *Net Payable*, *Pre-Auth Amount*, and *Patient Share*. The claimed amount is what the provider is asking the payer for. If there are several totals, list them all and pick the one from the final bill.

### Step 2: Detection modules

| # | Module | What it checks | Data it needs |
|---|---|---|---|
| 1 | **Identity & Integrity** | Name/age/gender/ID match across all documents. Document dates later than discharge (possible fabrication). Missing signatures. | Extracted fields per document |
| 2 | **Handwriting & clinical notes** | Reads handwritten admission forms, progress notes, nursing charts, prescriptions. Compares them with the typed bill (e.g. "shift to ward" on Day 3 but ICU billed on Day 4). Finds conditions or doses left out of the typed summary. | Page images |
| 3 | **Clinical logic & necessity** | Diagnosis ↔ treatment match. LOS compared with the expected stay. Necessity of CT/MRI/labs (over-testing, "defensive medicine"). | Diagnosis, procedures, LOS norms |
| 4 | **Temporal & frequency** | Services dated before admission or after discharge. Too many repeats (e.g. physio twice a day). More than one similar service on the same day. | Line-item dates, frequency norms |
| 5 | **Pharmacy & consumables** | Quantities of high-volume consumables (PPE, gloves, masks, syringes, implants, stents) compared with usage limits. Unbundled "universal precautions" (gloves, sanitiser, cotton that should be inside room rent). Early refills. Medicines bought before the prescription or after discharge. | Pharmacy line items, consumable norms, bundling list |
| 6 | **Financial / tariff** | Every line (room, ICU, labs, surgery, consumables) compared with the tariff max. Cost spikes day to day. **Show the maths:** `Billed − Tariff Allowed = Excess`, no rounding. | Line items + tariff |
| 7 | **Evidence cross-check** | Every billed test or procedure has its report attached. Flags "Ghost Services" (billed, no report). | Bill items + list of report documents |

## A5. How the result is generated

The model writes a fixed Markdown structure:

```
**Detailed Summary Report**
## Patient Information          (name, claim id, hospital, diagnosis, admission | discharge | LOS, total bill)
## 1. Identity & Document Integrity Check
## 2. Clinical Logic & Medical Necessity   (Diagnosis vs Treatment, LOS, Handwritten findings)
## 3. Financial & Tariff Compliance        (table: Service Item | Billed Rate | Tariff Max Rate | Variance (Excess) | Auditor Note)
## 4. Fraud & Waste Analysis               (Pharmacy/Consumables, Temporal, Ghost Services)
## 5. Final Recommendation
   TOTAL EXCESS IDENTIFIED: sum of variances
   HOLD & DEDUCT: total deductible
   SETTLE CLAIM FOR: claimed − deductible
   Reasoning: one sentence
```

- The backend returns `{status, analysis (markdown), processing_time, documents_processed, pages_analyzed}`.
- The frontend splits on `^## ` and treats a section as a table section if it has `|` rows. It renders `**bold**` and `-` bullets, and exports with `jsPDF + autoTable`.
- Stored in PostgreSQL `claims_analysis_history(reference_id PK, document_name, upload_date, upload_timestamp, analysis_start, analysis_end, analysis_result JSONB, status, created_at)`.

## A6. Weak spots to fix when you rebuild

1. **The LLM does the arithmetic.** No code checks `excess = billed − max`, that the variances add up to the total, or that `settle = claimed − deductible`.
2. **Output is free Markdown.** It is hard to validate, store as data, or use for analytics, and the UI parsing breaks easily.
3. **One huge call.** Extraction, matching, and reasoning all happen together. Long claims risk truncation and timeouts, and you cannot retry just the part that failed.
4. **"Rate" vs "amount" is unclear.** The table compares *rates* but the deduction needs *rate × quantity × days*.
5. **Pages are not labelled with their source file**, so the model has to guess which page came from which document.
6. **No confidence or evidence pointers.** Findings do not cite the page or line, so a human cannot quickly verify them.
7. **"Metadata forensics" and "self-learning" are asked for but not possible**: the model only sees pixels and has no memory.
8. **Tariff ambiguity.** Duplicate rows have conflicting maxima, and there is no rule for items that are not in the tariff.
9. **1024 px cap** hurts small print and handwriting.

---

# PART B: Blueprint for the new pipeline

## B1. Recommended architecture (multi-stage, LLM + deterministic code)

The principle: **the LLM reads and judges, the code calculates and enforces.**

```
                ┌──────────────────────────────────────────────────────────┐
 Upload  ──►    │ Stage 0  Ingest & normalise                              │  code
                │   PDF→images (≥150–200 DPI, cap ~1600–2000px), keep text │
                │   layer if digital PDF, tag each page {doc_id, page_no}  │
                └──────────────┬───────────────────────────────────────────┘
                               ▼
                ┌──────────────────────────────────────────────────────────┐
                │ Stage 1  Classify each document / page                   │  LLM (cheap, JSON)
                │   discharge_summary | final_bill | itemised_bill |       │
                │   pharmacy_bill | lab_report | radiology_report |        │
                │   prescription | progress_note | id_card | other         │
                └──────────────┬───────────────────────────────────────────┘
                               ▼
                ┌──────────────────────────────────────────────────────────┐
                │ Stage 2  Extract per document type → strict JSON         │  LLM (JSON schema)
                │   header facts + line items + dates + evidence refs      │
                └──────────────┬───────────────────────────────────────────┘
                               ▼
                ┌──────────────────────────────────────────────────────────┐
                │ Stage 3  Consolidate & validate                          │  code
                │   identity consistency, bill reconciliation, LOS,        │
                │   date windows, duplicates                               │
                └──────────────┬───────────────────────────────────────────┘
                               ▼
                ┌──────────────────────────────────────────────────────────┐
                │ Stage 4  Tariff matching                                 │  code + LLM fallback
                │   normalise names → exact/alias → fuzzy → LLM pick       │
                └──────────────┬───────────────────────────────────────────┘
                               ▼
                ┌──────────────────────────────────────────────────────────┐
                │ Stage 5  Rule engine & calculations                      │  code (deterministic)
                │   rate caps, qty/frequency caps, packages, bundling,     │
                │   non-payables, ghost services → deductions[]            │
                └──────────────┬───────────────────────────────────────────┘
                               ▼
                ┌──────────────────────────────────────────────────────────┐
                │ Stage 6  Clinical / FWA reasoning                        │  LLM (JSON)
                │   diagnosis↔treatment, necessity, LOS justification,     │
                │   handwritten-vs-bill contradictions → findings[]        │
                └──────────────┬───────────────────────────────────────────┘
                               ▼
                ┌──────────────────────────────────────────────────────────┐
                │ Stage 7  Aggregate, score, decide                        │  code
                │   dedupe deductions, totals, risk score, decision        │
                └──────────────┬───────────────────────────────────────────┘
                               ▼
                ┌──────────────────────────────────────────────────────────┐
                │ Stage 8  Narrative report                                │  LLM (from JSON only)
                │   writes prose; numbers injected by code, not by LLM     │
                └──────────────────────────────────────────────────────────┘
```

If you want to keep it simple (like the current repo), you can merge Stages 1, 2 and 6 into one LLM call. Still **make the output JSON** and still **run Stages 3, 5 and 7 in code**. That one change removes most of the risk.

## B2. Data contracts (JSON)

### Page manifest (Stage 0, sent alongside the images)
```json
[{ "doc_id": "D1", "file": "final_bill.pdf", "page": 1, "image_index": 0, "has_text_layer": true }]
```
Put a text label right before each image in the request (`"--- D1 / final_bill.pdf / page 1 ---"`). This fixes weak spot 5.

### Extraction output (Stage 2)
```json
{
  "documents": [{
    "doc_id": "D1",
    "doc_type": "itemised_bill",
    "document_date": "2025-03-14",
    "patient": { "name": "…", "age": 54, "gender": "M", "member_id": "…", "policy_no": "…", "uhid": "…" },
    "provider": { "hospital_name": "…", "registration_no": "…" },
    "admission_datetime": "2025-03-10T14:20", "discharge_datetime": "2025-03-14T11:00",
    "diagnosis": [{ "text": "…", "icd10": "J12.82", "source": "typed|handwritten" }],
    "procedures": [{ "text": "…", "date": "…" }],
    "totals": { "gross_total": 0, "discounts": 0, "net_payable": 0, "pre_auth": 0, "patient_share": 0, "claimed_amount": 0 },
    "line_items": [{
      "line_id": "D1-L12",
      "date": "2025-03-11",
      "raw_description": "Inj. Ceftriaxone 1g",
      "category_hint": "pharmacy|room|icu|lab|radiology|procedure|consumable|professional_fee|ot|package|other",
      "quantity": 2, "unit": "vial", "unit_rate": 145.00, "amount": 290.00,
      "evidence": { "page": 3, "row_text": "…" },
      "confidence": 0.92
    }],
    "signatures_present": true,
    "stamps_present": true,
    "handwritten_notes": [{ "date": "2025-03-12", "text": "Pt stable, shift to ward", "page": 5, "confidence": 0.7 }],
    "unreadable_regions": [{ "page": 5, "reason": "handwriting illegible" }]
  }]
}
```

### Finding / deduction (Stages 5 and 6)
```json
{
  "finding_id": "F-007",
  "module": "identity|clinical|temporal|frequency|pharmacy|tariff|evidence|bundling|package",
  "rule_id": "TARIFF_RATE_CAP",
  "severity": "low|medium|high|critical",
  "line_ids": ["D1-L12"],
  "description": "Room rent billed above tariff ceiling",
  "calculation": { "billed": 12000, "allowed": 9000, "qty": 4, "excess": 12000, "formula": "(12000-9000)*4" },
  "deduction_amount": 12000.00,
  "action": "deduct|query|reject_line|info",
  "evidence": [{ "doc_id": "D1", "page": 2 }],
  "confidence": 0.95,
  "source": "rule_engine|llm"
}
```

### Final result (Stage 7)
```json
{
  "claim_summary": { "patient": "…", "hospital": "…", "diagnosis": "…", "admission": "…", "discharge": "…", "los_days": 4, "claimed_amount": 0 },
  "checks": { "identity": "pass|warn|fail", "reconciliation": "pass|warn|fail", "...": "..." },
  "findings": [],
  "totals": { "claimed": 0, "total_deductions": 0, "approved_amount": 0, "under_query_amount": 0 },
  "risk_score": 0.0,
  "decision": "approve|approve_with_deductions|query|investigate|reject",
  "reasons": ["…"]
}
```
Render the UI and PDF **from this JSON**, not by parsing Markdown.

## B3. Calculations and rules (put these in code, and also state them in prompts)

Use `Decimal` for money. Round **only** at the final presentation step (2 dp, half-up).

### Core derived values
| Value | Formula / rule |
|---|---|
| **LOS (days)** | `discharge_date − admission_date` in calendar days. If the result is 0 (same day), LOS = 1 (day-care). Pick one convention, write it down, and use it everywhere (the common one: count the admission day, not the discharge day). |
| **ICU / ward days** | Split LOS by transfer dates taken from the notes. `icu_days + ward_days = LOS` (± 1 for the transfer day, by convention). |
| **Line amount check** | `abs(quantity × unit_rate − amount) ≤ 1` (tolerance). Otherwise flag `LINE_ARITHMETIC_MISMATCH`. |
| **Bill reconciliation** | `Σ line amounts − discounts + taxes ≈ net_payable` (tolerance e.g. 0.5% or ₹10). A mismatch means hidden or missing lines. |
| **Claimed amount** | Priority: explicit "Amount claimed from insurer" → `net_payable − patient_share` → `net_payable`. Record which rule was used. |

### Deduction rules (each one is a `rule_id`)
| rule_id | Trigger | Deduction |
|---|---|---|
| `TARIFF_RATE_CAP` | `unit_rate > tariff_max` | `(unit_rate − tariff_max) × quantity` |
| `ROOM_RENT_CAP` | room rate per day > eligible ceiling | `(billed_per_day − allowed_per_day) × days` |
| `ROOM_ELIGIBILITY_PROPORTIONATE` *(optional, typical of Indian health policies)* | patient stayed in a room category above their eligibility | `ratio = allowed_room / billed_room`. For room-linked items (consultations, nursing, some investigations) deduct `amount × (1 − ratio)`. Pharmacy and implants are usually excluded. |
| `QTY_NORM_CAP` | quantity > norm (e.g. gloves per day × days) | `(qty − allowed_qty) × min(unit_rate, tariff_max)` where `allowed_qty = norm_per_day × applicable_days` |
| `FREQUENCY_CAP` | the same service more often than its norm (e.g. CRP "Daily", CBC "Daily/Alternate", HRCT "Once") | `excess_count × min(unit_rate, tariff_max)` |
| `DUPLICATE_LINE` | same description + date + amount appears twice | full amount of each duplicate |
| `OUT_OF_STAY_WINDOW` | service date < admission or > discharge (allow pre-/post-hospitalisation windows if the policy covers them, e.g. 30/60 days) | full line amount |
| `NON_PAYABLE` / `UNIVERSAL_PRECAUTION` | item is on the non-payables / bundled list (gloves, masks, sanitiser, cotton, admission kit, registration, etc.) | full line amount |
| `PACKAGE_UNBUNDLING` | a package is billed **and** items it includes are billed separately | full amount of the included items |
| `PACKAGE_CAP` | package amount > package max | `package_billed − package_max` |
| `PACKAGE_LOS_BREACH` | LOS > package LOS limit | apply the per-day rate for extra days only if the documents justify it, otherwise query |
| `GHOST_SERVICE` | billed test/procedure with no report or note supporting it | full amount (or `action: query` instead of deduct, as policy decides) |
| `NOT_IN_TARIFF` | no tariff match | **no automatic deduction**. `action: query`, and list it separately. |
| `ID_MISMATCH` | identity fields conflict | no money deduction. Severity high, decision → investigate. |

### Aggregation rules (the bit most pipelines get wrong)
1. **No double counting:** one line can trigger several rules. Per line, `line_deduction = min(line_amount, max(deductions on that line))`. Full-amount rules (non-payable, out-of-window, ghost) override partial ones.
2. `total_deductions = Σ line_deductions + Σ claim-level deductions`.
3. `approved_amount = max(0, claimed − total_deductions)`. After that, apply policy caps if you have them: sub-limits, co-pay %, sum insured remaining.
4. Keep `under_query_amount` separate from `deducted_amount`.
5. **Assert in code:** totals match the per-line sum, `approved ≤ claimed`, there are no negative values, and every deduction has a `rule_id` and evidence.

### Decision and risk score (example)
```
risk_score = Σ(severity_weight × confidence) over findings, normalised to 0–1
  severity weights: low 1, medium 3, high 6, critical 10

decision:
  any critical identity/fabrication finding            -> investigate
  risk_score ≥ 0.7                                     -> investigate
  deductions > 0 and no high findings                  -> approve_with_deductions
  query items exist and under_query_amount > X% claim  -> query
  else                                                 -> approve
```
Keep thresholds in a config file (the forensic pipeline already does this with `config/thresholds.json`).

## B4. Reference data design (your "tariff workbook")

Turn the free-form Excel into **normalised tables**. Excel is fine for authoring, but load it into code and give the LLM only the rows it needs.

| Table | Key columns |
|---|---|
| `tariff_items` | item_code, canonical_name, category, sub_category, **unit** (per day / per test / per procedure / per unit), min_rate, max_rate, billing_type (actual/package/both), room_category (if rates differ by room), effective_from/to |
| `item_aliases` | alias → item_code (e.g. "Room Rent – Deluxe" → `ROOM_PRIVATE`, "Inj. Ceftriax" → `DRUG_CEFTRIAXONE_1G`) |
| `packages` | package_code, name, includes (list of item_codes/categories), excludes, max_rate, **los_limit_days**, icu_included, implants_included |
| `usage_norms` | item_code or category, diagnosis/procedure context, **max_qty_per_day**, max_total, frequency ("once", "daily", "alternate") |
| `non_payables` | item / keyword list, reason (bundled in room rent, admin charge, etc.) |
| `los_norms` | diagnosis/ICD group or procedure, expected_los, max_los |
| `diagnosis_procedure_map` | diagnosis group → expected / plausible procedures & investigations (for necessity checks) |
| `policy_rules` | room eligibility, co-pay %, sub-limits, pre/post hospitalisation window days, exclusions |

Rules for the data:
- **One max per item per context.** No duplicate rows with different values. If you need several, make the context explicit (room category, city tier, hospital tier).
- **The unit must always be there.** Comparisons are only valid when `billed_unit == tariff_unit`; otherwise convert.
- Send the LLM only the rows relevant to the current claim (after matching), not the whole workbook.

## B5. Tariff matching algorithm (Stage 4)

```
for each line_item:
   n = normalise(raw_description)      # lowercase, strip dosage noise, expand abbreviations (inj→injection, tab→tablet, cbc→complete blood count)
   1. exact match on canonical_name or alias table          -> confidence 1.0
   2. fuzzy match (token-set ratio / embeddings) top-5      -> accept if score ≥ 0.90
   3. else LLM picks from top-5 candidates or "NONE"        -> confidence from LLM, ≥0.7 to accept
   4. else NOT_IN_TARIFF (query)
   store: matched item_code, method, score
```
Write every LLM-confirmed match back into `item_aliases` (with human approval). That is the real form of "self-learning": the alias table gets better over time.

## B6. Prompt templates

General rules for every prompt:
- **Role + scope + output contract** at the top. Use JSON mode / a response schema (`responseMimeType: application/json` + `responseSchema` on Gemini, or tool/JSON schema on other providers).
- **Temperature 0–0.1.** Ask for `null` instead of guesses. Ask for a `confidence` value and an `evidence` (doc_id + page) for every field.
- **Never ask the LLM for final totals** that code can compute. If it must calculate something, ask it to show the formula so code can recompute and check it.
- Label every image with `doc_id / file / page` right before it.
- Put **domain rules as data** (tariff rows, norms) in the prompt, separate from the instructions.
- List what NOT to flag. This cuts false positives a lot (the forensic prompt in `llm_runner.py` does this well).

### Prompt 1: Document classification (cheap model, per page or per doc)
```
You are a medical claim document classifier.
For each labelled page, return its document type and the patient name/date visible on it.

Allowed types: discharge_summary, final_bill, itemised_bill, pharmacy_bill, lab_report,
radiology_report, prescription, progress_note, nursing_chart, consent_form, id_card,
pre_auth, other.

Rules:
- Use only what is visible. If unsure, use "other" and confidence < 0.5.
- A page that continues the previous page's table belongs to the same document.

Return JSON: [{ "image_index": int, "doc_id": str, "doc_type": str,
               "patient_name": str|null, "document_date": "YYYY-MM-DD"|null, "confidence": 0-1 }]
```

### Prompt 2: Extraction (per document type, strict JSON)
```
Role: Medical billing data-extraction specialist.
Task: Extract structured data from the labelled pages of document {doc_id} ({doc_type}).

Rules:
1. Copy values EXACTLY as printed (names, IDs, amounts). Do not correct spelling.
2. If a value is not present or unreadable, return null and add it to "unreadable_regions".
   Never infer or invent values.
3. Dates -> ISO "YYYY-MM-DD" (keep time if shown). Amounts -> numbers without currency symbols
   or thousands separators. Keep decimals exactly.
4. Extract EVERY line item in every table, including continuation pages, sub-totals excluded.
   Each line: date, raw_description, quantity, unit, unit_rate, amount, page.
   If only amount is shown, set unit_rate null (do not divide).
5. Distinguish totals: gross_total, discounts, taxes, net_payable, pre_auth, patient_share,
   claimed_amount. If several totals exist, return all with their printed labels.
6. Transcribe handwritten text separately in "handwritten_notes" with date, page and confidence.
7. Note presence of signatures, stamps, hospital seal per page.

Return JSON matching this schema: {extraction_schema}
```
*Tips:* For long itemised bills, run extraction **per page** and merge in code. Ask for `row_count_on_page` too, so code can check nothing was skipped.

### Prompt 3: Tariff match fallback (only for unmatched lines)
```
Map each billed item to the single best tariff item from its candidate list, or "NONE".

Rules:
- Match on clinical/billing meaning, not just words (e.g. "Deluxe Room Rent" ≈ "Private Room per day").
- Units must be compatible (per day vs per test). If not, return "NONE".
- Do not choose an item just because its price is similar.

Input: [{ "line_id", "raw_description", "unit", "candidates": [{ "item_code", "name", "unit" }] }]
Return JSON: [{ "line_id", "item_code"|"NONE", "confidence": 0-1, "reason": str }]
```

### Prompt 4: Clinical and FWA reasoning (the "auditor" brain)
```
Role: Senior medical claims auditor (clinical adjudication + FWA detection).

You are given:
- CLAIM_FACTS: consolidated JSON (patient, diagnosis, procedures, admission/discharge, LOS,
  ICU/ward days, line items with dates and matched tariff items).
- HANDWRITTEN_NOTES and PROGRESS_NOTES with dates.
- REFERENCE: los_norms, usage_norms, diagnosis_procedure_map, package rules (only relevant rows).
- RULE_ENGINE_FINDINGS already computed (do NOT repeat or recompute them).

Evaluate ONLY these questions:
1. Diagnosis ↔ treatment: is each procedure, investigation and high-cost drug consistent with the
   diagnosis/severity? Flag unrelated or disproportionate items.
2. LOS justification: given LOS {los} vs expected {expected_los}, do the notes justify extra days
   (complications, ICU need)? Identify the day patient became fit for discharge if stated.
3. Level of care: do notes support ICU/HDU on each billed ICU day? (e.g. note "stable, shift
   to ward" on a date while ICU is billed after that date).
4. Over-testing: repeated investigations without documented clinical change.
5. Contradictions between handwritten/clinical notes and the typed bill or discharge summary.
6. Missing documentation: high-value services with no supporting note/report.

Do NOT flag:
- Standard admission panels, one baseline imaging, routine daily vitals/nursing.
- Items already covered by RULE_ENGINE_FINDINGS.
- Anything you cannot tie to specific evidence.

For each finding return:
{ "module", "severity", "line_ids" (if money-related), "description",
  "evidence": [{ "doc_id", "page", "quote" }],
  "suggested_action": "deduct|query|info",
  "suggested_disallowed_line_ids": [...],   // code computes the money
  "confidence": 0-1 }

If there is no issue in a category, return no finding for it. Do not pad.
Return JSON: { "findings": [...], "clinical_summary": str (≤80 words) }
```
The model says **which lines** are disallowed. **Code** works out how much.

### Prompt 5: Identity / integrity (can be code-only, or LLM for fuzzy names)
```
Compare these identity records extracted from different documents and decide if they refer to
the same person. Treat initials, honorifics (Mr/Mrs/Smt), word order and minor OCR errors
(e.g. "Rajesh" vs "Rajes") as acceptable. Treat different surnames, a different gender, an age difference
> 1 year, or a different member ID as mismatches.
Return JSON: { "same_person": bool, "mismatches": [{ "field", "values_by_doc", "severity" }] }
```
Also check in code: document_date > discharge + N days, bill date < admission, missing seal or signature on the final bill.

### Prompt 6: Narrative report (writes text only, never the numbers)
```
Write a concise audit report from the RESULT_JSON below.

Rules:
- Use ONLY facts and numbers present in RESULT_JSON. Do not compute, round, or change any number;
  copy them exactly as given.
- Sections: Patient Information, Identity & Integrity, Clinical Review, Financial & Tariff
  Compliance (table from findings with module=tariff/pharmacy/bundling), Fraud & Waste,
  Final Recommendation.
- Use hyphens for bullets. Tables in GitHub Markdown.
- One-sentence reasoning for the decision.
```
Or skip this prompt and render the report from a template in code. That is safer and gives the same result every run.

### If you must stay single-call (like the current repo)
Keep the current prompt's structure (role → critical rules → step 1 extraction → 7 modules → output). Change these:
1. Output **JSON** (schema from B2) instead of Markdown.
2. For each money finding, require `quantity`, `unit_rate`, `tariff_max`, `tariff_unit`, `formula`, `excess`.
3. Require `evidence: {doc_id, page}` for every finding.
4. Add explicit sections: "how to handle items not found in tariff" (→ query, no deduction), "unit mismatch" (→ convert or query), and "do-not-flag" items.
5. Remove the asks the model cannot do (metadata forensics, self-learning) or feed it real data for them (PDF metadata via PyMuPDF `doc.metadata`, past-case summaries via retrieval).
6. **Recompute every number in code** and replace the model's totals if they disagree. Log the difference as a quality metric.

## B7. Guardrails and validation

| Layer | Check |
|---|---|
| Schema | Validate every LLM JSON with Pydantic. On failure, re-ask once with the validation error attached. |
| Completeness | Extracted line count vs `row_count_on_page`. Σ lines reconciles with the bill total. |
| Arithmetic | Recompute every `excess` and total in code. Never trust LLM sums. |
| Evidence | Drop or downgrade findings that have no `doc_id/page`. |
| Confidence | Fields with confidence < 0.6 (handwriting!) → `query`, never an automatic deduction. |
| Determinism | temperature 0. Cache by `(file hashes, tariff version, prompt version)`. |
| Versioning | Store `prompt_version`, `model`, `tariff_version` with every result. |
| Human in loop | Decisions `investigate` / `query` go to a reviewer queue. Store accept/reject per finding, then use those labels to tune thresholds and aliases. |
| Security | Do not accept raw server paths from the client (the current `/claims/start` does). Use upload IDs only. Keep credentials out of the repo. |

## B8. Engineering notes (copy these from the current repo or improve them)

- **Async job pattern:** `POST /start` → `job_id` → background worker → `GET /status` (poll) → `GET /result`. Use a real queue (Celery/RQ/Cloud Tasks) instead of FastAPI `BackgroundTasks` for long jobs, and persist status in the DB, not in an in-memory dict.
- **Images:** render PDFs at 2× (already done). Raise the cap to about 1600–2000 px for bills and handwriting. Send the PDF text layer as text when it exists (cheaper and exact).
- **Timeouts and retries:** per-stage timeout, retry with backoff on 429/5xx, per-page extraction so a failure only retries that page.
- **Cost:** classify with a small model, extract and reason with a bigger one, and send only the relevant tariff rows.
- **Storage:** persist the extraction JSON, findings, final JSON, and rendered report separately (JSONB columns). This allows re-scoring without re-running the LLM.
- **Evaluation set:** 30–50 claims labelled by real auditors (expected deductions per line). Track precision/recall per rule, absolute error on total deduction, and extraction field accuracy. Re-run the set on every prompt or model change.

---

# PART C: Adapting to another project

## C1. Concept mapping

| Concept in this pipeline | Generic meaning | Example: motor insurance | Example: vendor invoice audit |
|---|---|---|---|
| Claim documents | Evidence bundle | Survey report, repair estimate, final invoice, photos, RC/DL | Invoice, PO, GRN, contract |
| Tariff workbook | Price ceilings + rules | Parts price list, labour hour rates, depreciation table | Contract rate card, discount slabs |
| Patient identity | Subject identity | Vehicle reg no, chassis no, policy holder | Vendor GSTIN, PO number |
| Admission/discharge window | Valid service window | Accident date → repair completion | PO validity / delivery dates |
| LOS norm | Duration norm | Standard labour hours per job | SLA / delivery days |
| Consumable usage norms | Quantity norms | Paint litres per panel, consumables % | Qty ordered vs received |
| Packages / bundling | Bundled pricing | Labour included in part replacement | Bundled services in a contract line |
| Non-payables | Exclusions | Wear & tear, consumables not covered | Non-contracted items |
| Ghost services | Billed without proof | Part replaced with no photo / old part | Billed but no GRN / delivery proof |
| Clinical necessity | Technical necessity | Is the damage consistent with the accident? | Was the item needed under the PO? |
| Settle amount | Approved payable | Claimed − deductions − depreciation − excess | Invoice − disallowed lines |

## C2. Questions to answer before writing prompts

1. What is the **claimed amount** exactly, and which document is the source of truth for it?
2. What are the **document types**, and which fields does each one carry?
3. What is the **unit** of each billable item, and what does the reference table give: a max, a range, or a fixed rate?
4. Which items are **bundled** or **non-payable**?
5. What **quantity, frequency, or duration norms** exist? (If none, accept that those checks will be "LLM judgement" and route them to `query`, not `deduct`.)
6. What counts as **identity mismatch** and what is acceptable variation?
7. What are the **decision outcomes** and who reviews them?
8. Which findings can **auto-deduct**, and which must only **query**?

## C3. Build checklist

- [ ] Reference data normalised (items, aliases, units, packages, norms, exclusions, policy rules) with a version number
- [ ] Ingest: PDF → images + text layer, page manifest with doc_id/page labels
- [ ] Prompt 1 classification + schema
- [ ] Prompt 2 extraction per doc type + schema + per-page mode
- [ ] Consolidation + identity check + bill reconciliation + LOS/date window (code)
- [ ] Tariff matcher (alias → fuzzy → LLM fallback) + alias feedback loop
- [ ] Rule engine with `rule_id`s from B3 + aggregation without double counting
- [ ] Prompt 4 clinical/technical reasoning (returns line_ids, not money)
- [ ] Totals, risk score, decision (code, thresholds in config)
- [ ] Report rendered from JSON (template or Prompt 6)
- [ ] Pydantic validation + retry, arithmetic assertions, evidence requirement
- [ ] Job queue, persistent status, result versioning (prompt/model/tariff)
- [ ] Reviewer UI with accept/reject per finding
- [ ] Labelled evaluation set + metrics dashboard

---

## Appendix: Current code locations

| Purpose | File |
|---|---|
| API endpoints (start/status/result/excel list) | `backend/app/routers/claims.py` |
| Pipeline: images, Excel → CSV, prompt, LLM call | `backend/app/services/claims_analyzer_separated.py` |
| Thin wrapper | `backend/app/services/claims_analyzer_optimized.py` |
| Vertex Gemini REST client | `backend/app/services/vertex_client.py` |
| Model / credentials config | `backend/app/config.py` (`VERTEX_MODEL`, `VERTEX_LOCATION`, `VERTEX_CREDENTIALS_FILE`) |
| History table | `backend/app/services/db.py` (`claims_analysis_history`) |
| Tariff workbooks | `backend/app/reference/*.xlsx` |
| Upload UI | `frontend/src/pages/ClaimsAnalysis.tsx` |
| Results UI + Markdown parsing + PDF export | `frontend/src/pages/ClaimsAnalysisResults.tsx` |
| Full verbatim current prompt | `build_analysis_prompt()` in the analyzer, also in `Explanation.md` Appendix A |

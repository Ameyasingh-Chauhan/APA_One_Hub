# Claims Pipeline Upgrade — Plan and Hand-off

Written 18 Nov 2026. Start here next session. Nothing below is built yet; this is the agreed plan.

---

## 0. Read first

| File | Why |
|---|---|
| `CLAIMS_PIPELINE_MAP.md` | **Motor** reference. Copy its agents, rules (FR-01..18), costing formulas, identity checks, theatre. |
| `CLAIMS_PIPELINE_BLUEPRINT.md` | **Life** reference. It describes a *health / hospital-bill* audit; use its **architecture** (classify → extract → code checks → rule engine → score → JSON report), not its tariff content. |
| `CLAUDE.md`, `docs/07-HITL-AND-FLOW.md`, `docs/10-AI-PROMPTS.md` | Non-negotiables: HITL gate 8 stays, every AI output cites a rule, money computed in code. |
| `CHECKPOINT.md` | State of the rest of the build. |

## 1. What exists today (the starting point)

- `backend/app/workflows/wf07_claim.py`: **WF-07** register (receive → validate policy → core → documents → signals → route)
  and **WF-07A** assess (read docs via Gemini → validity (Gemini) → **simulated assessor figure** → settlement in code → Gemini
  independent check → ready).
- `backend/app/ai/claims_ai.py`: `read_document`, `validity`, `settlement_check` + `reconcile`.
- `backend/app/services/claim_service.py`: claim types (`own_damage, theft, windscreen, third_party`), checklist, `validate_policy`,
  `compute_settlement` (IDV, compulsory deductible, metal depreciation by age), `simulated_assessment`, `signals_for` (a few
  signals), gate 8 (`lodge` → `decide`, maker-checker).
- Prompts: `claim_validity.md`, `claim_settlement_rationale.md`, `claim_document_sufficiency.md`, `extract_claim_document.md`,
  `duplicate_fraud_signals.md`.
- Rules: `MP-CLM-01..07` in `backend/data/rules.json`. **Life claims are blocked**: `claim_service.py:425` raises `LIFE_CLAIM`.
- Runner (`app/workflows/runner.py`) runs steps **sequentially**; UI in `frontend/src/components/process/` (`ProcessRunner`,
  `PipelineNode`) and `frontend/src/components/claims/`.

## 2. Ground rules for the upgrade (do not break)

1. **No auto-approve.** The Map's `decide()` (A5.1–A5.8) becomes a **recommended route** shown at gate 8
   (`fast_track` / `handler_review` / `refer_siu` / `request_info` / `decline_proposed`). Broker lodges, underwriter approves.
2. **LLM picks, Python computes.** Every ₹ and every score in code; LLM totals are cross-checks only, discrepancies audited.
3. Every flag / deduction carries a **rule id** in `rules.json` (`MP-FR-*`, `MP-CLM-*`, `LF-CLM-*`, `LF-FR-*`).
4. Each agent has a conservative fallback (`source: "fallback"`); a degraded agent blocks the `fast_track` recommendation.
5. Customer never sees fraud / score / SIU language — safety-filter regex + template fallback.
6. Keep the AutomationEdge call shape (`POST /start` → `requestId` → SSE → result). JSON store only, atomic writes.

---

## 3. MOTOR — build from `CLAIMS_PIPELINE_MAP.md`

### M1. Reference data (`backend/data/claims_ref/`)
- `parts_catalog.json` — 3–4 demo models (match seeded policies' vehicles) × ~20 parts:
  `part_code, model_key, part, material, replace, repair, painted, zone, rr_operation, rr_accessed_via[]`.
- `labour_operations.json`, `labour_rates.json` (tier1 1100/750, tier2 850/600, tier3 650/450), `paint_rates.json`,
  `depreciation_rules.json` (reuse/align with existing MP-EXC rules), `cities.json` (tier, lat, lng).
- Mocks: `vahan.json`, `fastag.json`, `iib.json`, `police_records.json`, `ckyc` — keyed by seeded registrations. Seed **one
  clean claim** and **one with a FASTag contradiction / pre-existing damage** for the demo.
- Add to `backend/scripts/reset_demo.py` seeds.

### M2. Costing engine (`app/services/claims_costing.py`)
- Map §4.6 exactly: labour rate × vehicle multiplier, op hours, replace/repair/refit/paint_only, paint + blend 40%,
  paint dep 12.5%, material/age depreciation (0 with zero-dep), consumables line, wheel alignment on front impact,
  total loss > 75% IDV, salvage 20%, compulsory + voluntary deductible, round to ₹10, garage variance bands, theft = IDV − ded.
- **Unit test** against the Map's worked example (Creta, 28 months, tier 1 authorised → assessed 25,129.5 → ₹24,130).
- `compute_settlement` keeps working; WF-07A uses line-level costing instead of `simulated_assessment`.

### M3. Damage agent (most value) — new prompt `claim_damage_assessment.md` + schema
- All photos in one call, labelled `photo_id | slot`; catalogue for this model only as a pipe table.
- Six steps (Map §4.5): identity per photo, quality/coverage, damage items (catalogue codes, severity defs, R1–R8 ops,
  `box_2d` 0–1000), pre-existing vs fresh, story consistency, catalogue-sum cross-check + total-loss indicator.
- Python post-processing `build_damage`: drop unknown codes → `uncatalogued`, clamp boxes, flags (not fresh → fail,
  conf < 0.75 → warn), `front_impact`, `catalogue_sum` vs `llm_estimate_inr`.

### M4. Verification + identity + DL (pure Python)
- `app/workflows/claim_verification.py`: policy (active, TP-only, early claim < 30 d), Vahan (stolen/blacklisted, owner
  fuzzy ≥ 0.85), FASTag (±90 min, > 25 km fail), IIB + own claims (≥ 2 OD in 12 m), police (theft/injury), CKYC —
  in parallel via `integration_sim`, each with tool events and latency.
- `vehicle_identity.compare` (Map §4.5 table: make aliases, body family, colour family, plate Levenshtein, cross-photo) → fr16/17/18.
- `dl_check` from the extracted DL (expired on incident date, class vs vehicle type).
- Uploads: EXIF `captured_at`/GPS with Pillow (FR-11); blur/brightness quality with Pillow (no OpenCV).

### M5. Fraud rules + scoring
- Add `MP-FR-01..18` to `rules.json` (points, level, hard_stop, customer_safe_reason). Engine `app/services/claims_fraud.py`:
  build context, score = min(100, Σ points), bands 0–29 / 30–70 / 71+ or hard stop. Replaces `signals_for` (keep its
  "innocent explanation" wording style).
- `recommend_route()` = Map A5.1–A5.8 as a pure function, returns route + reasons + rule ids. Test every branch.

### M6. Explanation + comms
- `claim_investigation.md`: explain-only evidence cards per fired rule (Python drops cards for unfired rules),
  summary ≤ 60 words, next steps, customer_items. Fits the existing `validate_rationale` machinery.
- Safety filter on customer messages (`fraud|suspici|risk|score|siu|investigat|fastag|toll|iib|rule|flagged|blacklist|tamper`).

### M7. Orchestration + UI
- WF-07A becomes stages: intake (text; voice optional) → **Document ‖ Verification ‖ Damage** → identity → costing →
  fraud → route recommendation → investigation → comms → ready. Runner needs **parallel lanes** (multiple running steps).
- Claim detail tabs: **Damage** (photos with boxes, items, pre-existing, story check), **Financials** (line table),
  **Verification** (cards + identity matrix), **Fraud** (broker/underwriter/admin only: gauge, evidence cards),
  documents. Gate 8 shows the recommended route and blockers. Customer view stays neutral.

---

## 4. LIFE — build using `CLAIMS_PIPELINE_BLUEPRINT.md` architecture

Scope (proposed, **confirm**): death claim, accidental death benefit (`LF-EXT-01`), critical illness (`LF-EXT-02`).
Optional later: waiver of premium (`LF-EXT-03`), and a health/hospital-cash rider (only then use the Blueprint's tariff,
room-rent, pharmacy modules as written).

### L1. Open Life claims
- Remove the `LIFE_CLAIM` block (`claim_service.py:425`); Life claim types `death`, `accidental_death`, `critical_illness`.
- Life checklists: death certificate, MCCD (cause of death), claimant/nominee KYC + bank proof, policy document,
  hospital records (if death in hospital / within 3 yrs), FIR + post-mortem (accidental), CI diagnosis + specialist report.

### L2. Classify + extract (Blueprint Prompts 1 & 2)
- `classify_claim_document_life.md`, `extract_claim_document_life.md`: every page labelled `doc_id / file / page`,
  fields with confidence + evidence page, handwritten notes separately, unreadable regions, signatures/seals.

### L3. Code checks (Blueprint Stage 3, adapted)
- Identity: life assured name / DOB / age across policy, death cert, hospital, KYC; nominee matches policy.
- Dates: death within 3 yrs of start → s.45 contestability review; suicide in first 12 months → 80% premium refund
  (`LF-BEN-01`); CI diagnosis within 90-day wait; policy in force (premiums paid) on date of death.
- Evidence: cause of death consistent across MCCD / FIR / post-mortem; ADB needs accident evidence.

### L4. Clinical reasoning (Blueprint Prompt 4, adapted) — `claim_life_review.md`
- **Non-disclosure check**: conditions in hospital notes dated before the proposal vs proposal medical answers.
- Cause of death vs exclusions; CI diagnosis meets listed-illness definition. Returns findings with evidence, no money.

### L5. Rules, benefit, decision
- New `LF-CLM-*` (benefit, contestability, documents) and `LF-FR-*` (non-disclosure, early death, identity mismatch,
  document date anomalies) in `rules.json`.
- Benefit in code: SA; ×2 for accidental death; 50% SA for CI; suicide refund; less premiums due. Recommended route at gate 8.
- Report rendered from JSON (no Markdown parsing).

---

## 5. Order of work

1. M1 + M2 (+ test) → 2. M3 → 3. M4 → 4. M5 → 5. M6 → 6. M7 (runner lanes + UI) → 7. L1–L5.
Each step ends runnable; demo story steps 12 (claim) must keep working throughout.

## 6. Open decisions (ask the user at the start)

1. Life scope: death + ADB + CI only, or also a health/hospitalisation rider (to use the Blueprint's bill audit)?
2. Motor: full Map (Vahan/FASTag/IIB mocks, bounding boxes, EXIF) or start with damage + costing + fraud score?
3. Voice-note intake (multilingual) — wanted for the demo or skip?

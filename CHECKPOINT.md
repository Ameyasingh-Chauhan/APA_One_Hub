# APA One Hub: checkpoint

Written 2026-11-15 (end of the build). Read this first when continuing, then `CLAUDE.md` and `docs/`.

## State in one line

**All phases (0 to 11) are built; the build plan is complete.** Backend: 158 tests pass. Frontend: `tsc --noEmit` is clean. The
acceptance run (the whole story twice after Reset demo, once per theme, live Gemini) passed. Servers stopped, demo data reset.
Anything further is new scope: see "Known gaps" below.

## What is built

| Phase | What | Where to look |
|---|---|---|
| 0-2 | Backend skeleton, JSON store, seed, auth (4 logins, admin "acting as"), design system, shell, login | `backend/app/store`, `frontend/src/components/ui`, `shell` |
| 3 | Case model, upload, classification, Gemini extraction, animated pipeline | `ai/extraction.py`, `workflows/wf01-wf03`, `components/process` |
| 4 | OCR review, gates 1-3 (intake, OCR, proposal), HITL gate component | `services/gate_service.py`, `components/hitl`, `components/review` |
| 5 | Underwriting workbench, gate 4 (maker-checker), quote options, gate 5 (broker sends, customer accepts), core push (WF-04), rating engine driven by `rules.json`, Life pricing | `services/quote_service.py`, `rating_*`, `underwriting_service.py`, `components/quote`, `components/uw` |
| Intake update | New document sets, vehicle types, "Details" step, intake fields (`source: intake`) | below |
| 9 | Customer portal: Home (actions, tracker, policies, activity), applications tabs, application detail (what happens next, documents), policies (cover in plain words, renew, ask), messages (threads, unread, request cards), notifications (by day, filters, mark read), documents, profile (masked PIN/ID with audited reveal, vehicles, preferences honoured by notify, contact change with OTP, theme), bottom tab bar on phones | `services/me_service.py`, `routers/me.py`, `pages/customer/*`, `components/customer/Tracker.tsx`, `components/shell/TabBar.tsx` |
| 8 | Claims: intimation wizard (live policy strips, per-item uploads), WF-07 registration, document request, WF-07A assessment (Gemini reads the documents and checks the cover; simulated assessor; settlement engine from the rule book; independent check reconciled in code), lodging, gate 8 with a second approval above KES 250,000, Modify, repudiation with reason and Query this decision, settlement through WF-08 with a payment advice | `services/claim_service.py`, `ai/claims_ai.py`, `workflows/wf07_claim.py`, `routers/claims.py`, `components/claims`, `pages/claims`, `pages/customer/Claims.tsx`, `pages/customer/ClaimDetail.tsx` |
| 7 | Payments: WF-08, both legs, idempotency, receipts (PDF), reconciliation + resolve, adjustments, the insurer's confirmation, the PaymentModal (details, processing driven by SSE with the M-PESA PIN beat, drawn tick + confetti, failure), broker Payments (4 tabs), customer Payments, underwriter Broker settlements, demo failure toggle | `services/payment_service.py`, `workflows/wf08_payment.py`, `routers/payments.py`, `components/payment`, `pages/broker/Payments.tsx`, `pages/customer/Payments.tsx`, `pages/underwriter/Settlements.tsx` |
| 6 | Policy issuance (WF-05), wording with no model figures, 4 PDFs, gate 6 (insurer issues), gate 7 (broker sends payment link), Policies pages | `workflows/wf05_issue.py`, `services/policy_service.py`, `ai/wording.py`, `pdf/documents.py`, `routers/policies.py`, `components/policy`, `pages/common/PoliciesPage.tsx` |

### Decisions made (do not re-litigate)

- **Flow B:** the quote comes after underwriting; the insurer sets the price; it never changes after the customer accepts.
- **Motor documents (new business):** RC (key `logbook`), KYC ID (key `kyc_id`; national ID, Aadhaar, KRA PIN and PAN all count), driving licence, address proof; bill of purchase optional; operating permit required for commercial and PSV; valuation above KES 2,000,000.
- **Life documents:** KYC ID, address proof, birth certificate, last 3 payslips; medical report above KES 5,000,000. Proposal, beneficiary and mandate forms are optional.
- **Vehicle types:** two wheeler, three wheeler, four wheeler, commercial, PSV. Rule `MP-CLASS-01` multiplies the basic premium (0.55, 0.80, 1.00, 1.35, 1.60).
- **Policy lifecycle:** `pending_issue` (drafted, insurer only) -> gate 6 -> `pending_payment` -> gate 7 sends the link -> `active` (Phase 7). A customer sees the debit note once the link is sent, and the policy documents only after payment. A customer never sees commission or net.
- **Wording rule:** Gemini writes prose with `{{TOKENS}}`; a number not printed in the rule book or the quote is refused; one retry; then labelled static wording. Gate 6 edits must use tokens.
- **Payment legs:** customerLeg `pending -> paid` (policy `active`, case `policy_active`); insurerLeg `pending -> remitted` (broker paid APA) `-> paid` (underwriter confirmed receipt; note `settled`). Leg 2 needs the customer leg paid first. Amounts are always the note's own gross / net; the server rejects any other amount.
- **Demo failure toggle** (`config.demo.injectPaymentFailure`, switch on the broker Payments page): fails only the FIRST attempt on a debit note, so Try again succeeds. Bank transfers reconcile as `pending` on purpose.
- **Claim machine:** intimated -> registered -> awaiting_documents <-> under_assessment -> lodged (broker's recommendation) -> gate 8 -> (awaiting_checker above the authority limit) -> approved -> settled; repudiated is terminal with a reason. Settlement = assessed - excess - salvage, capped at the sum insured (windscreen at its limit). The broker issues the settlement payment (insurer -> broker -> customer).
- **Simulated assessor:** 90% of the quotation (or of the estimate), rounded down to KES 500, labelled "Simulated assessor report (demo)"; the broker can edit it before lodging.
- **Premium check:** the model's independent derivation is reconciled in code; a 1 KES difference on levies is reported as rounding.

## How to run

```
# backend (no auto-reload: restart after Python changes)
cd backend && python -m uvicorn app.main:app --port 8000
# frontend
cd frontend && npm run dev            # http://localhost:5173
# reset demo data
python backend/scripts/reset_demo.py
# tests
cd backend && python -m pytest -q ; cd ../frontend && npx tsc --noEmit -p .
# sample documents
python backend/scripts/make_demo_documents_v2.py     # demo_documents/motor, demo_documents/life
```

Logins (one click on the login page): Santosh Kute (broker), Ameya Chauhan (customer), Piraji (underwriter), Sushil (admin, can act as any).

## Phase 11 (done 2026-11-15)

- **Motion:** every anime.js call and Recharts animation is guarded for reduced motion (plus the global CSS rule and
  `<MotionConfig reducedMotion="user">`). `useEntrance` now plays once per page per session (CLAUDE.md §7), not on every visit.
- **Sweep** (scratchpad scripts, not in the repo): every route for all four roles at 360/768/1024/1440, light and dark; checks
  console and page errors, 5xx/4xx API calls, horizontal overflow, empty main areas, error text. Fixed: Stepper items could not
  shrink at tablet widths (now `min-w-0`; between sm and xl only the active step shows its label); quote cards three-across only
  from 2xl, the Accepted badge moved to the card's corner; the workbench's broker pack uses `OcrReview compact` (fields under the
  viewer below 2xl, the viewer had collapsed to ~50 px); customer documents grid and application document rows `min-w-0`, quote cards one column on phones; the admin's acting-as roles were
  duplicated server side (`auth_service`, now de-duplicated).
- **Tests:** `tests/test_payments.py` (spec §8): policy, quote and debit note agree and net + commission = gross; both legs settle.
- **Docs:** `README.md` (setup, logins, the demo script, open questions); About page lists the assumptions to confirm and the
  demo controls; "As built" sections added to docs 05 and 07; 04 and 09 updated.
- **Acceptance:** customer buys Motor with the four sample documents → live Gemini extraction (~15 s) → gates 2, 3 (gate 1 is
  approved by the broker starting extraction, audited) → gate 4 → 5a/5b → core push + WF-05 wording (~47 s) → gate 6 → gate 7 →
  customer pays KES 78,128 → broker remits KES 70,358 (commission 7,770) → insurer confirms, note settled → claim with the four
  claim documents → WF-07A with Gemini (~70-90 s) → lodge → gate 8 → settled KES 147,000. Run twice (light, dark) after Reset;
  identical references both times (SUB-2026-004127, DN-26-10932, CLM-26-00871); every hand-off screen clean.

## Phase 10 (done 2026-11-15)

| Where | What |
|---|---|
| `/broker/reports` (`pages/broker/Reports.tsx`, tab in `?tab=`) | Dashboard (`BrokerAnalytics`), Reports (`ReportsTab`: catalogue, filters + status, CSV/Excel), Documents (`DocumentRepository`: search, facets, grid/list, 30 per page, preview, DMS ref), System integration (`IntegrationMap`), Workflow monitor (`WorkflowMonitor`: filters, waterfall replay of step durations, logs, Retry; polls while running) |
| `/broker` | KPI row, Needs you now (sorted by SLA), live `IntegrationCompact`, trend + funnel, quick actions |
| `/broker/service-requests` (`?id=`) | queue, thread with internal notes, reassign, resolve (note), close (stars), reopen, Raise a request |
| `/broker/admin` (`?s=`) | rating editor with a sticky live worked example (`/admin/rating/preview`), thresholds incl. hard gate, SLA, checklists (reorder/required), organisation, core, Outbox, demo controls + Reset demo |
| `/underwriter`, `/underwriter/reports`, `/underwriter/messages` | `InsurerAnalytics` (decisions stacked, premium by product, claims by status, owed by broker); reports + documents; broker conversations via new `GET /reports/threads` |
| `/admin`, `/admin/audit`, `/admin/users`, `/admin/monitor`, `*/profile` | control tower (broker + insurer KPIs, systems, recent runs, journey), audit with before/after, users (demo logins locked), monitor, `StaffProfile` |

Restyled with the kit: the reconciliation 14-day chart (status fills, table view) and the quote donut. `StackedWeekly` takes `period="day"` and per-series `fill`.
KES axes get a wider y-axis (labels were clipped); KPI values no longer wrap. Browser sweep (light/dark, 1440 and 390 px, every new page) and interaction checks
(rate edit updates the example, ticket lifecycle, document preview, funnel filter chip, WF-00 waterfall) all passed with no console errors.

To demo claims: Ameya's seeded policy `P/MP/26/00408` (KDA 771P) is active; files in `demo_documents/claim/` match it
(`python backend/scripts/make_claim_documents.py`). The live assessment takes about 60 s with Gemini (it shows a heartbeat while thinking).
To stage a payable case: seed case `SUB-2026-004122` waits on Ameya's quote; accept it, the underwriter issues (gate 6), the broker sends the link (gate 7).

## Known gaps and notes

- The Life journey through Phase 6 was verified by backend tests only, not in a browser. Commercial and PSV likewise (tests only).
- Docs 05 and 07 keep their original design text with an "As built" section on top listing the differences.
- Not built (by choice, noted in doc 05): attachments on service requests, adding new checklist document types or conditional rules, editing banking details.
- The acceptance run drove the story through the same API calls the UI makes and opened each role's screen at every hand-off; it did not click through every form.
- No placeholder routes remain (`pages/common/Placeholder.tsx` is now unused).
- Policy generation takes about 30 to 60 seconds with live Gemini (the wording call sometimes needs a retry).
- Seeded policies use the old four-document seed PDFs; new policies use the real renderers in `app/pdf/documents.py`.

## Gotchas (learned the hard way)

- dataviz skill: run `node <skill>/scripts/validate_palette.js "<hex,...>" --mode light|dark --surface <hex>` before shipping any palette; never a dual axis.
- `noUncheckedIndexedAccess` is on: `c.series[i]` is `string | undefined`, so default it (`?? c.blue`).

- With Playwright `is_mobile`, `scrollWidth > innerWidth` can miss overflow (the layout viewport widens): check that a full-page screenshot is exactly 390px wide.
- A grid or flex item holding `truncate` text needs `min-w-0` or it widens the page (`Card` now carries it).
- Never return `el.scrollIntoView()` from an effect: newer Chromium returns a Promise and React calls it as the cleanup.

- A long model call must run inside `ctx.heartbeat(step, label)` or the workflow watchdog (120 s of silence) ends the run.
- In a file input's onChange, copy `e.target.files` before clearing `e.target.value`: a React state updater runs later and would see an empty FileList.
- Workflow `item` events are drawn as document cards with thumbnails: only send document ids as item ids.

- Long Bash heredocs containing apostrophes fail here: use the Write tool for scripts and files.
- A server started from a Bash call dies when the call ends: start uvicorn with PowerShell `Start-Process` (hidden, redirected logs). Stop with `Get-NetTCPConnection -LocalPort ... | Stop-Process`. Always stop dev servers when done and say so.
- Tests share one session data directory: a test that edits config must restore it (see `test_phase6.py`).
- Prompt text containing `{{UPPERCASE}}` is read as a template variable: the wording code passes each token through as itself.
- Policy ids contain slashes (`P/MP/26/00418`); the routes use `:path`.
- Tailwind opacity modifiers on `var()` colours do not work; a `Tooltip` wrapper with `pointer-events-none` swallows clicks.
- Playwright is installed with Chromium at `~/AppData/Local/ms-playwright/chromium-1248`; browser test scripts and screenshots live in the session scratchpad, not the repo.

## Post-build fixes (15 Nov 2026, from the user's own Motor run)
- OCR review: below 2xl the document list is a strip across the top (viewer + fields keep their width); the field panel summary is a 4-tile KPI grid; Tooltip is portalled and kept inside the viewport (was clipped by overflow-hidden cards).
- Requests to the customer: gate 3 Reject offers "Back to OCR review" or "Ask the customer" (outcome `ask_customer` → awaiting_customer_docs, `requestFromStage` 3). The broker can ask for a new copy of a document already sent. The customer can upload or "Answer without a document" (POST /cases/{id}/reply), which returns the case to the gate that asked and keeps the extraction. Customer view has `canAddDocuments`.
- Newest first: underwriter pool defaults to `newest`; policies sort by issue date; claims by latest activity; "New"/"Updated" badges (last 24 h) on submissions, pool, policies, claims, customer applications/claims/policies.
- Life intake asks the term (5–40 years, term/endowment/education) and the premium frequency. Motor stays annual (renewal flow handles the next year).
- tests/test_requests.py added; backend 162 tests pass.

## India conversion (16 Nov 2026)
- Currency is INR everywhere: `backend/app/money.py` (`inr` → ₹1,85,000 for screens/AI/notifications, `rs` → Rs. for PDFs); frontend `formatINR` (`formatKES` kept as an alias).
- Rating follows Indian rules (rule book `seed_assets/rules.json`, jurisdiction IN): MP-IDV-01 IDV depreciation, MP-RATE-01 OD rates by class/cc/age (Zone A), MP-RATE-03 IRDAI TP tariff, MP-CPA-01 ₹750 CPA, MP-EXT-01..05 add-ons (zero dep, engine protect, RSA, consumables, RTI), MP-NCD-01 NCB 20–50% on OD only, IN-GST-01/02 GST, MP-COMM-01 / LF-COMM-01 suggested payouts. Cover types: comprehensive / own_damage / third_party (tpft removed). Life rates, GST and suicide clause per Indian norms.
- Claims: depreciation on parts (MP-EXC-02, waived by zero dep), compulsory deductible (MP-EXC-01), theft/CTL at IDV (MP-EXC-03).
- Payments: customer pays APA directly; APA sets and pays the broker payout (see docs/08 "As built"). Payment methods UPI / net banking / card / NEFT.
- Prompts, PDFs, wording tokens and seed data updated; seed names/registrations are still the original fictitious Kenyan set (not localised yet).

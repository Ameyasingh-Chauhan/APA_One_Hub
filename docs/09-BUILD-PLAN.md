# 09 — Build Plan

Eleven phases. Each one ends with a runnable app and a check you can actually perform. Do not
start a phase before the previous one passes its check. Commit at the end of each phase.

---

## Phase 0 — Scaffold

- `backend/` with FastAPI, `requirements.txt`, `.env.example`, `app/main.py`, `/api/health`.
- `frontend/` with Vite + React + TS + Tailwind, the `/api` proxy, Inter loaded.
- `run.sh` starting both.
- `.gitignore` covering `vertex-key.json`, `backend/data/uploads/`, `backend/data/generated/`,
  `.venv`, `node_modules`.

**Check:** both servers start; `/api/health` returns `ok`; the Vite page loads.

---

## Phase 1 — Store, seed, auth

- `store/json_store.py` with the locking and atomic-write behaviour from `03-DATA-MODEL.md`.
- `store/counters.py`, `store/seed.py` with the full seed set (24 cases, 18 policies, 4 claims,
  12 debit notes, 10 payments, 6 tickets, generated placeholder documents).
- Auth: login, logout, me, demo-users. Sessions, `current_user()`, `require_role()`.
- `scripts/reset_demo.py`.
- Startup banner reporting data counts and Vertex status.

**Check:** `POST /api/auth/login` with both accounts returns a token; `/api/auth/me` resolves;
a customer token is rejected by a broker-only route; `reset_demo.py` restores a clean state.

---

## Phase 2 — Design system and shell

Invoke the project's UI/UX and motion skills here, before writing components.

- `theme/tokens.css` with both themes, the pre-paint theme script in `index.html`,
  `ThemeProvider` with Light/Dark/System and the animated transition.
- Tailwind wired to the custom properties.
- Every component in `02-DESIGN-SYSTEM.md` §4.
- `AppShell`: header (logo, global search, context switch, bell, live clock, theme toggle,
  avatar menu) and the collapsible left menu with the sliding active indicator.
- The login page: split layout, brand panel left, card right, the two autofill tiles,
  loading and error states.
- A `/kitchen-sink` dev-only route rendering every component in both themes.

**Check:** both logins work with one click from a tile. The theme toggles smoothly with no
flash on reload. Every component renders correctly in light and dark at 360px and 1440px.
No hardcoded hex values outside `tokens.css`.

---

## Phase 3 — Cases, upload, extraction

- Case model, create, list, detail, scoping. Document upload, storage, streaming, thumbnails.
- `ai/vertex_client.py` with model resolution and the diagnostic model list.
- `ai/prompt_loader.py` (front-matter parsing, versioning), `ai/context.py` (reference-pack
  assembly and masking), `ai/schemas.py` (the pydantic response schemas),
  `ai/validators.py` (the rationale contract). Copy the shipped prompt files into
  `app/ai/prompts/` and `rules.json` into `data/` unchanged.
- `ai/extraction.py`: per-document, schema-constrained Gemini calls, field sets, merge,
  cross-check, confidence, and the fallback extractor. Prompts used:
  `classify_document`, the six `extract_*` prompts, `cross_check_fields`.
- `workflows/runner.py` with the ctx API, the pub/sub bus, SSE replay and the watchdog.
- WF-01, WF-02, WF-03.
- Frontend: `useWorkflowRun`, `<ProcessRunner>` with the pipeline, log, system strip and result
  panel. The New submission screen, steps 1–2.

**Check:** upload four real documents (including a photographed handwritten form); the
pipeline animates through its steps from genuine server events; Gemini returns fields with
honest per-field confidence; killing the network mid-run shows a failed step with a working
Retry; removing the key file falls back cleanly with the amber banner.

---

## Phase 4 — OCR review, gates 1–3 and the rating engine

**Status (2026-11-13):** the review screen, gates 1 to 3, corrections, reopen and the customer request loop are built and
verified (102 backend tests; the Life flow was driven in a browser against live Gemini). **Not yet built:** the
itemised-breakdown screen, the `premium_rationale` verifier with its `<RationaleDrawer>` (**Why this premium?**) and
`quote_explainer`. Under flow B the quote is generated when the underwriter accepts (Phase 5), so those attach to the
real quote there rather than to an estimate here.

- The three-column review screen: document list, viewer with page navigation, and the grouped
  field panel with confidence chips, inline editing, mismatch resolution and the two-way
  source highlight.
- Field correction persistence and audit.
- `services/case_state.py` with the full machine; `GET /api/admin/state-machine`.
- `<HitlGate>` and `<CaseFlowDiagram>`.
- Gates 1 and 2 wired.
- `rating_service` and the quote endpoints (the quote is generated at gate 4 in Phase 5, by the
  underwriter; build and unit-test the engine and the itemised-breakdown screen now); the composition donut.
- The `premium_rationale` two-turn verifier and the `<RationaleDrawer>` behind
  **Why this premium?**; `quote_explainer` for the customer-facing option copy.
- Gate 3 and the proposal review (the insurer's proposal form, pre-filled from extraction). Added Dec 2026: the broker must
  review the completed form (snapshot + PDF) before submitting; the underwriter generates the quotes explicitly at gate 4.

**Check:** a case moves `submitted_to_broker → ocr_review → proposal_review → underwriting_pool`
entirely through the UI, with no quote shown to the customer yet. Clicking a field
highlights the right text on the right page. Rejecting at gate 1 with requested items creates
a customer task. An out-of-sequence gate call is refused by the API. **Why this premium?**
shows a step list where every step cites a real rule id, and the model's independent total
reconciles with the engine's to the shilling. Changing a base rate in `rules.json` changes
both the engine's figure and the model's reasoning.

---

## Phase 5 — Underwriting

- The workbench: pool with sorting, case panel, signal cards, validation grid, AI risk summary,
  gate 4 (accept generates the final quote), the amend-terms drawer, maker-checker, then gate 5a/5b
  (broker sends the insurer's quote, customer accepts).
- `integration_sim.py` and WF-04 with latency, error injection and retry.
- The underwriter portal (`/underwriter`) with the submission pack view and the broker ⇄ underwriter hand-offs.
- The admin's **Acting as** switch in the header, with the menu accent change.

**Check:** signing in as Piraji shows only submitted cases and the workbench; Santosh has no workbench;
Sushil acting as underwriter reaches the same screens. A high-value case routes
to the checker panel with the flag reason shown. Setting the core error rate to 1.0 produces a
visible failed step with a Retry that then succeeds at 0.0.

---

## Phase 6 — Policy issuance (built)

*Built as follows: WF-05 starts when WF-04 succeeds; its steps are gather, confirm the premium (the engine is re-run only to prove the accepted
price stands), draft the wording, insert the figures, render, register, hand over. Gate 6 (insurer): Issue / Regenerate / Edit wording. Gate 7
(broker): Send the payment link / Hold it back / Change terms. Policies pages for the broker, the insurer and the customer. Tests:
`tests/test_phase6.py`. The customer's "Pay" button arrives with Phase 7; until then the customer sees what is due and the debit note.*

- `ai/wording.py` with the no-numbers rule and its validator.
- `pdf/` templates for the schedule, policy document, motor certificate and debit note — real,
  branded, printable PDFs with the full premium breakdown and statutory levies.
- WF-05 with its seven-step pipeline.
- Gate 6 with the wording editor in Modify; gate 7 with the payment-link preview.
- The policy record, debit note, and the document viewer modal.

**Check:** the customer accepting the final quote (gate 5b) runs core push then policy generation with the long pipeline; four
PDFs are produced and open correctly; the generated wording contains no number that was not
supplied by the rating engine; the policy appears in Policies and in the customer's portal.

---

## Phase 7 — Payments

- `payment_service`, WF-08, both legs, idempotency, reconciliation, receipts.
- `<PaymentModal>` with all four stages exactly as specified in `08-PAYMENTS.md`.
- Broker Payments page with its four tabs; customer Payments page.
- The failure path behind the demo toggle.

**Check:** the customer pays, the modal animates through processing to the drawn tick, the
policy flips to Active behind the modal, and a receipt PDF downloads. The broker then settles
with APA for the net amount and the debit note reaches `settled`.
`commission + net == gross` holds for every debit note.

*Built (2026-11-14): `services/payment_service.py`, `workflows/wf08_payment.py`, `routers/payments.py`, `pdf/documents.render_receipt`,
`components/payment/PaymentModal.tsx` + `PaymentMarks.tsx`, `pages/broker/Payments.tsx`, `pages/customer/Payments.tsx`,
`pages/underwriter/Settlements.tsx`; Pay buttons on customer Home, ApplicationDetail, Policies and the `/customer/pay/:noteId` deep link.
Leg 2 is two-step: the broker remits (`insurerLeg: remitted`), the underwriter confirms receipt (`paid`, note `settled`). The demo
failure toggle fails only the first attempt on a debit note, so Try again succeeds. Tests: `tests/test_phase7.py`.*

---

## Phase 8 — Claims

- Claim model, intimation (both portals), document checklist, WF-07 assessment pipeline,
  settlement calculator, gate 8, authority limits, duplicate and fraud flags.
- Settlement payment in the read-only modal variant.

**Check:** the customer files a claim against the active policy; the broker requests a missing
document, the customer supplies it, the assessment runs, approval computes the settlement and
the customer sees the breakdown and the expected payment date.

*Built (2026-11-14): `services/claim_service.py` (checklist, policy validation, the settlement engine from `MP-EXC-*` / `MP-CLM-*`, signals,
lodging, gate 8 with the second approval, settlement), `ai/claims_ai.py` (document reading, cover analysis, the independent settlement check
reconciled in code), `workflows/wf07_claim.py` (WF-07 registration, WF-07A assessment), the claim leg of WF-08 with a payment advice PDF,
`routers/claims.py`; frontend `components/claims` (wizard, checklist, settlement calculator, strips, signals), `pages/claims` (queue, detail,
new), `pages/customer/Claims.tsx` + `ClaimDetail.tsx`, the read-only "payment issued" variant of the PaymentModal. The claim machine is
`case_state.CLAIM_STATES` (adds `lodged` between assessment and gate 8). The assessor is simulated (labelled): 90% of the quotation.
Demo documents: `python backend/scripts/make_claim_documents.py`. Tests: `tests/test_phase8.py`.*

---

## Phase 9 — Customer portal, end to end

- Every screen in `06-CUSTOMER-PORTAL.md`, mobile-first.
- The five-step tracker, the action-required card, the buy wizard, final quote review and gate 5b,
  policies, messages, notifications, profile.
- The copy pass: no internal vocabulary anywhere.

**Check:** run the whole demo story from `CLAUDE.md` §4 on a 390px viewport without once
seeing a scrollbar, an internal status string or a dead end.

*Built (2026-11-14): `services/me_service.py` + `routers/me.py` (home, threads, documents, profile, preferences, contact OTP);
`pages/customer/Home.tsx` (action cards, tracker, policy cards with renewal countdown, recent activity), `Applications.tsx` (In progress /
Completed / Declined, inline tracker, the action owed), `ApplicationDetail.tsx` (tracker, What happens next, your documents with thumbnails),
`Policies.tsx` (current / past, plain cover summary, covered / not covered, excess, File a claim, Renew, Ask), `Messages.tsx`, `Notifications.tsx`,
`Documents.tsx`, `Profile.tsx`; `components/customer/Tracker.tsx`; the customer bottom tab bar (`shell/TabBar.tsx`); Renew deep link
`/customer/buy?renew=<policy>&product=<product>`. Every customer screen checked at 390px in light and dark: no horizontal overflow, no internal
words, no console errors. Tests: `tests/test_phase9.py`.*

---

## Phase 10 — Reports, notifications, integration map ✅ built

Built 2026-11-15. Broker *Reports & documents* (Dashboard · Reports · Documents · System integration · Workflow monitor), the
underwriter's dashboard, Reports and Messages, the admin Control tower, Audit, Users and Monitor, Service requests, and
Administration (rating editor with a live worked example, thresholds incl. the hard gate, SLA, checklists, organisation, core,
Outbox, demo controls and Reset demo). Charts come from `components/charts/ChartKit.tsx` on the validated palette.

- `notification_service` with all three channels, the bell panel, the global `/stream/events`
  feed, and the Outbox viewer.
- Messages, both sides, with the document-request card.
- Reports: all charts, all parameterised reports, CSV/Excel export, the document repository.
- `<SystemIntegrationMap>` full page and compact, with per-system stats and test calls.
- The workflow monitor with step replay and retry.
- Service requests and Administration, including the live-recalculating rating editor and the
  completeness hard-gate toggle.

**Check:** every chart renders with seeded data, re-themes correctly, and filters the table
beneath it on click. The system map lights up during a live extraction. Changing a base rate in
Administration changes the next quote.

---

## Phase 11 — Polish and hardening ✅ built

Built 2026-11-15. Motion audit (every anime.js call and chart animation honours reduced motion; page entrances now play once per
page per session, not on every visit). Sweep of every route for all four roles at 360/768/1024/1440 in light and dark (console,
page errors, failed API calls, overflow, empty screens); fixes to the Stepper, the quote cards, the workbench's broker-pack layout,
the customer documents grid and a duplicated admin role. `tests/test_payments.py` added. `README.md` with setup, the demo script
and the open questions; the About page lists the assumptions to confirm. Acceptance: the full story (customer buys, live Gemini
extraction, gates 1-8, issuance, both payment legs, a claim to settlement) ran twice after Reset demo, once in each theme, with
every role's screen opened at each hand-off and no console errors.

- A motion pass: entrances, counting numbers, chart draw-ins, decision feedback, the sliding
  menu indicator. Verify `prefers-reduced-motion` everywhere.
- A dark-mode pass over every screen, including PDFs' preview backgrounds and chart palettes.
- Empty states, loading skeletons and error states for every list and panel.
- The **About this demo** page listing what is real and what is simulated.
- Responsive sweep at 360, 768, 1024, 1440.
- The tests in `04-BACKEND-SPEC.md` §8, all passing.
- A `README.md` with setup, the demo script, and the open questions from §12 below.

**Check:** the full demo story runs twice in a row after a `Reset demo`, in both themes, with
no console errors and no unhandled promise rejections.

---

## Working rules for the build

1. **Backend before frontend, per feature.** Get the endpoint returning real data, then build
   the screen against it. Never build a screen against mock data you intend to replace.
2. **One shared component beats three similar ones.** `ProcessRunner`, `HitlGate` and
   `PaymentModal` are each built once and reused everywhere they appear.
3. **Never leave a `TODO` in a visible path.** If something is not built yet, the UI says so
   plainly rather than rendering a broken control.
4. **Run the demo story end to end after every phase from Phase 4 onward.** It is the real
   regression test.
5. **Keep `config.json` the single source of tunables.** If you find yourself typing a number
   into code — a rate, a threshold, a levy, an SLA — it belongs in config.

---

## Open questions — raise these rather than guessing

1. **Gemini model entitlement.** The build is configured for `gemini-3.8-flash` and falls back
   through `gemini-3.7-flash`, `gemini-3-flash`, `gemini-2.5-flash`. Confirm the Vertex
   project is entitled to 3.8 Flash in the configured region; the startup banner reports which
   model was actually resolved.
2. **Customer login is beyond the Phase 1 requirements spec,** which has brokers only and
   clients merely receiving documents. The demo presents it as *customer-initiated business,
   broker-assisted* — a forward look at a later phase. Confirm that framing before the
   stakeholder session.
3. **Commission rate** is assumed at 10% of subtotal (excluding levies). Confirm the real rate
   and basis.
4. **Completeness gating** is advisory by default, per the requirements spec's open item.
   Confirm whether the demo should show it as a hard gate.
5. **Maker-checker thresholds** (sum insured above 3M, premium above 200K) are assumed.
   Confirm with underwriting.
6. **Claim settlement route.** The demo pays the customer through the broker. Confirm whether
   APA settles the insured directly in practice.
7. **The rule book is the one to validate with the business.** Every rate, loading, NCD band,
   extension price, limit and excess in `data/rules.json` is a plausible Kenyan motor figure,
   not a figure supplied by APA. The statutory levies and the structure are right; the
   commercial numbers need an underwriter's eye before anyone sees a quote. Because both the
   engine and the AI read that one file, correcting it is a single edit — walk through it with
   underwriting before the demo rather than after.

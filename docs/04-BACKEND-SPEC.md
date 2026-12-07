# 04 — Backend Specification (FastAPI)

## 1. Settings — `app/config.py`

Read from `backend/.env`, with sensible defaults. Ship `.env.example`.

```ini
APP_ENV=demo
DEMO_MODE=true
API_PORT=8000
CORS_ORIGINS=http://localhost:5173

# Vertex AI
GOOGLE_APPLICATION_CREDENTIALS=../vertex-key.json
GCP_PROJECT_ID=                 # if blank, read project_id out of the key file
GCP_LOCATION=us-central1
GEMINI_MODEL=gemini-3.8-flash
GEMINI_FALLBACK_MODELS=gemini-3.7-flash,gemini-3-flash,gemini-2.5-flash
VERTEX_TIMEOUT_SECONDS=90
VERTEX_MAX_RETRIES=2

DATA_DIR=./data
MAX_UPLOAD_MB=20
SESSION_HOURS=12
DEMO_STEP_FLOOR_MS=300
```

At startup, log a clear banner:

```
APA One Hub backend
  data dir .......... ./data  (24 cases, 18 policies loaded)
  vertex ............ ENABLED  project apa-demo-4412  model gemini-3.8-flash
  demo mode ......... ON
```

If the key file is missing: `vertex ............ DISABLED — fallback extractor in use`.
Never print the key contents or any credential field.

---

## 2. Endpoints

All under `/api`. `[B]` broker only, `[U]` underwriter only (the insurer's login), `[C]` customer only,
`[A]` any authenticated user, `[S]` system admin only. The admin passes every `[B]`, `[U]` and
`[C]` check by acting as that persona (`X-Acting-As`); see `docs/11-ROLES-AND-ACCESS.md`.
Policy generation and issuance (gate 6), underwriting and the final quote (gate 4), claim approval (gate 8) and
settlement confirmation are `[U]`; submission, proposal (gate 3), sending the final quote (gate 5a), payment link (gate 7) and claim lodging are `[B]`.

### Auth
```
POST   /auth/login                 { username, password } → { token, user }
POST   /auth/logout                [A]
GET    /auth/me                    [A] → user + organisation/customer
GET    /auth/demo-users            → autofill tiles (demo mode only)
```

### Cases
```
GET    /cases                      [A] list, scoped by role
          ?status=&businessType=&q=&from=&to=&page=&pageSize=&sort=
GET    /cases/{id}                 [A] full case + documents + latest extraction + quote + timeline
POST   /cases                      [A] create — customer starts an application, or broker does
PATCH  /cases/{id}                 [B] edit header fields (cover, vehicle, drivers)
POST   /cases/{id}/withdraw        [A] before underwriting only
GET    /cases/{id}/timeline        [A]
GET    /cases/{id}/audit           [B]
POST   /cases/{id}/assign          [B] assign to a broker user / pick up from the pool
GET    /cases/summary/kpis         [A] dashboard tiles, role-scoped
```

### Documents
```
POST   /cases/{id}/documents       [A] multipart, 1..n files → document records, classification queued
GET    /documents/{docId}          [A] metadata
GET    /documents/{docId}/file     [A] inline stream, correct content-type
GET    /documents/{docId}/thumb    [A]
DELETE /documents/{docId}          [A] only before the OCR-review gate is approved
```

### Extraction and validation
```
POST   /cases/{id}/extract         [B] starts WF-02 → { requestId }
GET    /cases/{id}/extraction      [A] latest extraction record
PATCH  /cases/{id}/extraction/fields  [B] { corrections: [{ path, value }] } — logs each one
POST   /cases/{id}/validate        [B] starts WF-03 → { requestId }
POST   /cases/{id}/mismatch/{field}/resolve  [B] { value, documentId }
```

### HITL gates — one endpoint, eight stages
```
POST   /cases/{id}/gates/{stage}/decide    [B|U]
       { decision: "approve" | "reject" | "modify",
         comment?: string,
         modifications?: [{ path, value, reason }],
         requestedItems?: string[] }      // for reject-with-request at stage 1
       → { case, nextStatus, startedWorkflowRequestId? }
GET    /cases/{id}/gates                   [A] gate states (customer sees a reduced view)
```
Stage 5 (final quote) and 7 also accept a customer decision through the customer routes below.

### Gates, corrections and documents (Phase 4)
```
GET    /cases/{id}/gates                         [B][U] all eight gates: status, who, receipt, modifications, history, open, canDecide, canReopen,
                                                 and the server's blockers for the open one
POST   /cases/{id}/gates/{n}/decision            [B][U] { decision: approve|reject, comment?, requestedItems? }  reject needs a comment;
                                                 gate 1 approve also starts extraction and returns the run
POST   /cases/{id}/gates/{n}/modify              [B][U] { changes: [{path,before,after,reason}] } recorded on the open gate; not a decision
POST   /cases/{id}/gates/{n}/reopen              [B] { comment } gates 2 and 3, only while the next party has not picked the case up; audited
PATCH  /cases/{id}/extraction/fields             [B] { path, value } | { path, undo:true } | { path, confirm:true }  persisted at once,
                                                 revalidated, audited, recorded on the open gate
POST   /cases/{id}/extraction/mismatches/resolve [B] { field, documentId } choose which document's value is right
PATCH  /documents/{id}                           [B] { classifiedAs } re-classify; recomputes the checklist, recorded on the open gate
GET    /documents/{id}/pages/{n}                 [A] one page as a PNG, for the review viewer's highlight overlays
GET    /cases/{id}/proposal                      [B][U] the insurer's proposal form: sections and fields from the verified data, each with its
                                                 source (document + confidence, application, broker); `submitted` is the snapshot the broker sent
POST   /cases/{id}/proposal/review               [B] the broker has reviewed the completed form: snapshot + fingerprint + PDF; required for gate 3
GET    /cases/{id}/proposal/pdf                  [B][U] the reviewed proposal form as a PDF (`?download=true` to save)
```
Gate 3 is blocked until the form has been reviewed as it now stands: an edit after the review changes the fingerprint and asks for
it again (`proposal_service.blocker`). The proposal form is never a second copy of the data: editing a field on it is a correction to
the extracted data (`PATCH /cases/{id}/extraction/fields`).
Errors: `GATE_OUT_OF_SEQUENCE` (an earlier gate is undecided), `GATE_NOT_OPEN`, `GATE_BLOCKED`, `COMMENT_REQUIRED`,
`GATE_NOT_BUILT` (gates 4 to 8 arrive in later phases), `NOT_EDITABLE` (data can change in OCR review and proposal review only).

### Products and renewals
```
GET    /products                   [A] Motor and Life with the documents each needs (new business and renewal)
GET    /renewals?product=&q=       [B][C] policies of that product in force or recently lapsed, with the customer
POST   /cases                      { product, businessType, customerId?, renewalOfPolicyId? }  (renewal needs a policy)
GET    /cases?product=             filter by product; every list row carries product and subject
```

### Quotes
```
POST   /cases/{id}/quotes/generate [U] the underwriter's **Generate quotes**: the rating engine rates the case at the current terms and
                                   holds the options on the case (`quoteDraft`, with a fingerprint of the rating input and amendments).
                                   Gate 4 approve is blocked until they are generated, and again if the terms or data change afterwards;
                                   approving issues exactly the generated options as the FINAL quote
GET    /quotes/{id}                [A]
POST   /quotes/{id}/send           [B] gate 5a broker approval of the insurer's quote → notifies the customer
POST   /quotes/{id}/requote        [B] ask the underwriter to re-quote (case returns to underwriting_review)
POST   /quotes/{id}/decide         [C] { optionId, decision: "approve"|"reject", comment? }
```

### Policies (built in Phase 6)
```
POST   /cases/{id}/issue           [B,U] (re)starts WF-05 policy generation while the case is `generating_policy` → { requestId }
                                   (WF-05 also starts by itself the moment WF-04, the core push, succeeds)
GET    /cases/{id}/policy          [A] the policy drafted for the case: wording (with tokens and filled), figures, documents, rationale.
                                   The insurer sees it from the draft; the broker once issued; the customer a sanitised view; null if none
POST   /cases/{id}/gates/6/modify  [U] { changes:[{ path, after, reason }] } edit the wording (prose only: a literal figure is refused,
                                   a token such as {{SUM_INSURED}} is welcome); re-renders schedule, policy and certificate
POST   /cases/{id}/gates/7/modify  [B] { changes:[{ path: "dueDate"|"message", after, reason }] } the payment request's terms
GET    /policies                   [A] scoped; ?status=&q=
GET    /policies/{id}              [A] policy ids contain slashes (P/MP/26/00418) and are passed as-is
GET    /policies/{id}/documents/{kind}   [A] kind ∈ schedule|policy|certificate|debit_note → PDF (?download=true to save)
                                   a draft is the insurer's; a customer gets the policy documents only once the policy is active
                                   and the debit note once the payment link is sent; a customer never sees commission or net
POST   /policies/{id}/renew        [A] creates a renewal case pre-filled from the policy
POST   /policies/{id}/endorse      [B] { changes, reason } → endorsement case
POST   /policies/{id}/cancel       [B] { reason, effectiveDate } — blocked if dues or open claims
```

### Payments
```
GET    /payments                   [A] scoped; ?leg=&status=
GET    /debit-notes                [A] scoped; ?status=
GET    /debit-notes/{id}           [A]
POST   /payments/initiate          [A] { debitNoteId, leg, method, methodDetail, amount }
                                       → { paymentId, requestId }  (starts WF-08)
GET    /payments/{id}              [A] poll for the modal
POST   /payments/{id}/retry        [A]
GET    /payments/reconciliation    [B] matched / pending / exceptions
POST   /payments/{id}/resolve-exception  [B] { action: match|duplicate|query, note }
POST   /payments/{id}/confirm-receipt    [U] { comment? } the insurer confirms a broker's settlement; its debit notes settle
GET    /payments/{id}/receipt      [A] the receipt PDF (?download=true)
POST   /payments/adjustments       [B] { debitNoteId, kind: refund|reversal|partial, amount, note }
GET    /payments/steps             [A] WF-08's steps, for the modal's checklist
GET|PUT /payments/demo             demo control: injectPaymentFailure (the first attempt on a debit note fails at confirmation)
```

### The customer's own pages
```
GET    /me/home                    [C] action items, the active application tracker, policies (renewal countdown), recent activity
GET    /me/threads                 [C] one conversation per application or claim: last message, unread count, open document request
POST   /me/threads/{id}/read       [C] marks the broker's messages in that conversation read
GET    /me/documents               [C] issued policy documents, receipts and payment advices, and what the customer uploaded
GET    /me/profile                 [C] details (PIN and ID masked), vehicles, notification preferences, the broker
POST   /me/profile/reveal          [C] { field: kraPin|nationalId } -> the value; audited
PUT    /me/preferences             [C] { preferences: { category: { in_app, email, sms } } }; notify() honours them
POST   /me/contact/otp             [C] { field: email|phone, value } -> a one-time code to the NEW address (simulated, in the Outbox)
POST   /me/contact/verify          [C] { field, code } -> the change is applied and audited
```

### Claims
```
GET    /claims                     [A] scoped
POST   /claims                     [A] intimate — customer or broker
GET    /claims/{id}                [A]
POST   /claims/{id}/documents      [A] multipart
POST   /claims/{id}/assess         [B] starts WF-07 assessment → { requestId }
POST   /claims/{id}/decide         [B] gate 8 — { decision, assessedAmount?, comment }
POST   /claims/{id}/settle         [B] triggers the settlement payment
POST   /claims/{id}/request-documents  [B] { items[], message }
POST   /claims/precheck            [A] { policyId, incidentDate, claimType, estimatedLoss } -> the live green/red strips and the checklist
POST   /claims/{id}/register       [A] starts WF-07 (POST /claims with registerNow:false files first, so the wizard uploads before it runs)
PATCH  /claims/{id}/assessment     [B] { assessorName?, assessedAmount?, notes?, salvage? } before lodging; the settlement is recomputed
POST   /claims/{id}/lodge          [B] { recommendation: settle|repudiate, comment } -> gate 8 opens for APA
POST   /claims/{id}/gates/8/decision  [U] { decision, comment } approve (second approval above the authority limit) or repudiate (reason required)
POST   /claims/{id}/gates/8/modify    [U] { changes:[{ path: assessedAmount|excess|salvage, after, reason }] }
GET|POST /claims/{id}/messages     [A] channel customer | insurer; kind: decision_query for "Query this decision"
(WF-07 registration and WF-07A assessment; the settlement payment runs through WF-08 as leg `claim_settlement`)
```

### Workflows
```
POST   /workflows/{workflowId}/start   [B] { entityType, entityId, payload } → run record
GET    /workflows/runs                 [B] ?entityId=&status=  (the monitor page)
GET    /workflows/runs/{requestId}     [A]
POST   /workflows/runs/{requestId}/retry  [B]
GET    /stream/workflow/{requestId}    [A] SSE
GET    /stream/events                  [A] SSE — global notification + case-update feed
```

### Notifications and messages
```
GET    /notifications              [A] ?unreadOnly=  (in_app only)
POST   /notifications/{id}/read    [A]
POST   /notifications/read-all     [A]
GET    /outbox                     [B] simulated email/SMS sends, for the demo viewer
GET    /messages?threadId=         [A]
POST   /messages                   [A] { threadType, threadId, body, requestType?, requestedItems? }
POST   /messages/{id}/read         [A]
```

### Service requests, reports, admin
```
GET    /tickets, /tickets/meta     [S] queue sorted by SLA; categories, teams, SLA hours, reopen window
POST   /tickets                    [S] { category, subject, description, relatedType?, relatedId?, assignedTeam? }
GET    /tickets/{id}               [S] with replies (internal notes flagged)
POST   /tickets/{id}/{action}      [S] reply | assign | resolve (note required) | close (satisfaction 1-5) | reopen (within 7 days)
GET    /reports/dashboard          [S] broker/admin: KPIs (spark, delta), 12-week trend, funnel, cover mix, SLA, accuracy, drill rows; ?from&to&product
GET    /reports/insurer            [S] insurer: KPIs, decisions per week, premium by product, claims by status, net owed by broker
GET    /reports/catalogue          [S] the six parameterised reports
GET    /reports/run/{kind}         [S] ?from&to&product&status → { columns, rows, count }
GET    /reports/export/{kind}      [S] same filters, ?format=csv|xlsx
GET    /reports/documents          [S] repository: ?q&kind&from&to → { rows, total, kinds } with DMS refs
GET    /reports/threads            [S] broker ⇄ insurer conversations, one per case, newest first
GET    /integration/systems|live   [S] per-system stats from workflow runs; what is calling right now
POST   /integration/test/{system}  [S] WF-00 test call (Vertex makes a real tiny call)
GET    /admin/rating               [B] rating rules from rules.json with a worked example
POST   /admin/rating/preview       [B] { edits } → current vs edited example
PUT    /admin/rating               [B] { edits, reason } → rule-book version bump, audited
PUT    /admin/config/{section}     [B] thresholds | sla | demo | checklists
GET    /admin/audit                [S] ?q&entityType&action&limit
GET    /admin/outbox               [B] email and SMS that would have been sent
GET    /admin/users; PATCH /admin/users/{id} [A]; [system admin] demo logins cannot be deactivated
GET|PUT /admin/organisation        [B]
GET    /admin/core                 [B] simulated core records
GET    /search                     [A] ?q=&types=  global search
GET|PUT /admin/config              [B] the whole config.json, editable
POST   /admin/reset-demo           [B] re-seed
GET    /admin/system-map           [A] nodes + edges + last-touched timestamps
GET    /health                     → { ok, vertex, dataCounts, uptime }
```

---

## 3. The workflow runner

`workflows/runner.py` is the single door into every simulated AutomationEdge workflow.

```python
async def start(workflow_id: str, *, entity_type: str, entity_id: str,
                payload: dict, user_id: str, idempotency_key: str | None = None) -> WorkflowRun
```

- Generates `requestId` (`AE-{6 digits}`) and `correlationId`.
- If `idempotency_key` matches a run from the last 10 minutes, returns that run instead of
  starting a new one.
- Writes a `queued` run to `workflow_runs.json`, then launches the handler as an
  `asyncio.Task` and returns immediately. **The HTTP call never blocks on the work.**
- The handler receives a `ctx` object:

```python
await ctx.step("classify", "Classifying documents", detail="4 files")   # marks running
await ctx.progress("classify", 0.5, detail="logbook_KDJ483S.jpg")
await ctx.system("VERTEX_AI", "calling")
await ctx.log("info", "Gemini returned 23 fields")
await ctx.done("classify")
await ctx.fail("extract", code="VERTEX_TIMEOUT", message="…", recoverable=True)
ctx.result = {...}
```

- Every `ctx` call appends to the run record **and** publishes to an in-process pub/sub bus
  keyed by `requestId`. The SSE endpoint subscribes to that bus and replays everything already
  recorded first, so a client that connects late still sees the whole run.
- `ctx.done()` enforces `DEMO_STEP_FLOOR_MS` so a step that completes in 20 ms is still visible.
  This is the **only** place an artificial delay is allowed.
- On an unhandled exception the run is marked `failed`, the current step goes `failed`, and the
  error is published. Nothing is left `running` forever — a watchdog marks any run with no event
  for 120 s as `failed` with `WORKFLOW_STALLED`.

### Registry

| Id | Name | Trigger | Produces |
|---|---|---|---|
| WF-01 | Intake & case creation | upload or customer submit | case, document records, checklist |
| WF-02 | Document intelligence | broker clicks Extract | extraction record (Vertex) |
| WF-03 | Completeness & validation | after WF-02, on resubmission | validation block, missing items, duplicate check |
| WF-04 | Core submission push | customer accepts the final quote (gate 5b) | simulated core reference |
| WF-05 | Policy issuance | core push succeeded (WF-04), or gate 6 "Regenerate" | draft policy, 4 PDFs, debit note, then gate 6 |
| WF-06 | Policy & portfolio sync | schedule / on demand | refreshed policy read-model + timestamp |
| WF-07 | Claims intimation & assessment | claim submitted / assess clicked | registration, validation, assessment |
| WF-08 | Payment & reconciliation | payment initiated | gateway result, receipt, reconciliation |
| WF-09 | Policy lifecycle | renewal / endorsement / cancellation approved | revised policy + documents |
| WF-10 | Notifications | any workflow event | in-app + simulated email/SMS records |
| WF-11 | Reporting sync | schedule | report aggregates with a refresh timestamp |
| WF-12 | SLA & escalation | background loop every 60 s | SLA flags, escalation notifications |

WF-06, WF-11 and WF-12 run on a background `asyncio` loop started at app startup and cancelled
cleanly on shutdown.

---

## 4. Vertex AI extraction — `app/ai/`

### Client

`vertex_client.py` resolves the model once at startup:

1. Read `GOOGLE_APPLICATION_CREDENTIALS`; take `project_id` from the key if `GCP_PROJECT_ID`
   is unset.
2. Build `genai.Client(vertexai=True, project=..., location=...)`.
3. Try `GEMINI_MODEL`, then each of `GEMINI_FALLBACK_MODELS`, with a one-token probe call.
   Cache the first that works in `settings.resolved_model`.
4. List available models once and write the ids to `data/_vertex_models.json`.
5. If none work, set `settings.vertex_enabled = False` and log one clear warning.

Retries: 2 attempts with exponential backoff on 429/503/timeout. No retry on 400/403.

### Extraction

`extraction.py` turns documents into fields. Process **per document**, not all at once —
it gives better accuracy and lets the UI show per-file progress.

For each document:
1. Read the bytes. PDFs go to Gemini as a `Part` with `mime_type="application/pdf"`; images
   as their own mime type. Convert `.docx`/`.xlsx` to PDF or text first.
2. Call Gemini with a **schema-constrained** request — use
   `response_mime_type="application/json"` and a `response_schema`, so the output is parsed
   JSON, not scraped prose.
3. The schema requires, for every field: `value`, `confidence` (0–1), `sourcePage`, and
   `verbatim` (the exact text seen on the page, used for the source-highlight tooltip).

**Prompts are never written inline in Python.** Every one lives as a versioned markdown file in
`app/ai/prompts/`, is loaded through `ai/prompt_loader.py`, and is documented in
`docs/10-AI-PROMPTS.md`. Read that document before writing any `app/ai/` code — it contains
the full text of all nineteen prompts, the rule book they cite, and the rationale contract that
makes every AI output explainable.

Field sets per document type come from §9.3 of the requirements specification — implement
them as `ai/field_sets.py`:
- **proposal_form** — proposer particulars, vehicle particulars, ownership, drivers, use,
  previous history, extra benefits, declaration
- **risk_note** — customer details, vehicle details, schedule details, premium computation,
  levies, issue details
- **logbook** — registration no., chassis, engine, make, body type, year, registered owner
- **kra_pin** — PIN, taxpayer name
- **national_id** — ID number, full name, date of birth
- **valuation** — valuer, date, market value, forced-sale value
- **anti_theft** — provider, certificate number, expiry
- **police_abstract** — OB number, station, date, incident summary
- **damage_photo** — visible damage description, panels affected (free text, low weight)

### Merge, cross-check, confidence

`extraction.py` then merges per-document results into one field list:
- A field present in several documents keeps the **highest-confidence** value and records a
  **mismatch** if the normalised values differ.
- Cross-checked fields: `registrationNo`, `chassisNo`, `engineNo`, `kraPin`, `insured.fullName`,
  `sumInsured`, `periodFrom`, `periodTo`.
- `overallConfidence` is the mean of required-field confidences, weighted ×2 for the fields
  that drive rating (sum insured, cover type, registration, year of manufacture).
- Below `thresholds.confidenceReviewBelow` → flagged amber for review.
  Below `confidenceBlockBelow` → red, and the OCR-review gate cannot be approved until the
  broker touches that field.

### Fallback extractor

If Vertex is unavailable, `extraction.py` falls back to a deterministic stub that returns a
plausible field set derived from the filename and any seeded case data, every field at
confidence `0.55`, `"source": "fallback"`. The UI must make this obvious — an amber banner
reading *"Extracted in fallback mode — AI extraction unavailable"* with a **Retry with AI**
button. Never silently pretend it was AI.

### Wording, rationale and assessment

The other AI tasks — premium rationale, quote explanation, risk assessment, policy and
certificate wording, claim validity and settlement rationale, customer messages — are
specified in full in `docs/10-AI-PROMPTS.md`. Three rules govern all of them:

1. **The model never originates money.** Amounts come from `rating_service` and
   `claim_service`. The model re-derives them from the rule book as an independent check and
   explains them; a mismatch blocks the stage and is surfaced, never silently corrected.
2. **Every output cites rule ids** from `data/rules.json`. An assertion with no citation is a
   validation failure.
3. **Every call is recorded** in `ai_outputs.json` with the prompt id and version, the inputs,
   the rationale and the latency, so the UI's "Why?" drawer can show the working.

---

## 5. Rating engine — `services/rating_service.py`

Deterministic, in code, from `config.rating`. No AI anywhere near it.

```
basic            = max(sumInsured × baseRate, minPremium)           # or flatPremium for TP
loadings         = basic × Σ(applicable loading rates)
ncd              = (basic + loadings) × ncdDiscount                 # renewals only
extrasTotal      = Σ(rate × sumInsured) + Σ(flat)
subtotal         = basic + loadings − ncd + extrasTotal
trainingLevy     = subtotal × 0.0025
pcfLevy          = subtotal × 0.0025
stampDuty        = 40
totalPayable     = subtotal + trainingLevy + pcfLevy + stampDuty
commission       = subtotal × commissionRate                        # on subtotal, not levies
netToInsurer     = totalPayable − commission
```

Round every intermediate to 2 dp, present to the nearest shilling. Return the full breakdown —
the UI shows every line, because an itemised premium is what makes the quote screen credible.

Generate **two or three options** per quote: the requested cover, one step up (more extras) and,
for comprehensive, a TPFT alternative. Mark one `recommended`.

---

## 6. Simulated core — `services/integration_sim.py`

Every call here emits a `system` event, sleeps a random interval from
`config.demo.simulateCoreLatencyMs`, and may raise `CoreUnavailable` at
`injectCoreErrorRate` so the retry path can be demonstrated on purpose.

```python
async def create_submission(case) -> CoreRef
async def issue_policy(case, quote_option) -> CorePolicy       # returns policy no. + terms
async def fetch_policy_documents(policy_no) -> list[DocRef]
async def register_claim(claim) -> str
async def post_receipt(payment) -> str
async def check_duplicate(reg_no, kra_pin) -> DuplicateResult
async def get_rate_tables(org_id) -> dict
```

All of it reads and writes the same JSON store under a `core_` prefix so the "core" has its own
visible state. The Administration screen has a **Core system** panel showing those records and
the latency/error toggles, which makes the integration story tangible during the demo.

---

## 7. Notifications

`notification_service.notify(...)` is called by every workflow and gate. It writes one record
per channel:
- **in_app** — appears in the bell immediately, pushed over `/stream/events`
- **email** — rendered subject and body stored; visible in the Outbox viewer
- **sms** — 160-character rendered body; visible in the Outbox viewer

Templates live in `services/templates/notifications.py`, keyed by event. Every customer-facing
notification carries an action link into the right screen.

Events that must notify:

| Event | Customer | Broker |
|---|---|---|
| Application submitted | confirmation + reference | new case in queue |
| Document requested | task + email + SMS | — |
| Document supplied | — | case returned to queue |
| Quote sent | quote ready, action required | — |
| Quote approved / rejected by customer | — | customer decision |
| Submitted to underwriting | status update | — |
| Underwriting decision | status update | decision recorded |
| Policy issued | documents ready | documents ready |
| Payment link sent | payment due, action required | — |
| Payment confirmed | receipt | premium received |
| Broker settled with insurer | — | confirmation |
| Claim intimated | reference | new claim |
| Claim documents requested | task | — |
| Claim decision | outcome | — |
| Claim settled | payment advice | — |
| SLA breach | — | escalation |

---

## 8. Testing

Not exhaustive, but these must exist and pass:

- `tests/test_rating.py` — the worked example in §5 produces exactly the figures in
  `docs/03-DATA-MODEL.md`'s quote sample.
- `tests/test_store.py` — concurrent writes do not lose updates; a killed write leaves the
  original file intact.
- `tests/test_gates.py` — the full gate sequence drives a case from `draft` to `policy_active`;
  out-of-order gate decisions are rejected with `GATE_OUT_OF_SEQUENCE`.
- `tests/test_scoping.py` — a customer token cannot read another customer's case, policy,
  claim, payment or document.
- `tests/test_extraction_fallback.py` — with Vertex disabled, extraction still returns a usable
  field set marked `fallback`.
- `tests/test_payments.py` — both legs settle a debit note correctly and `netToInsurer` plus
  `commission` reconcile to `grossPremium`.

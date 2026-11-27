# 01 — Architecture

## 1. The shape of the system

```
┌──────────────────────────────────────────────────────────────────────┐
│  BROWSER — React PWA (Vite + TS + Tailwind + anime.js)               │
│                                                                      │
│  Customer portal        Broker portal        Underwriter portal      │
│  (Ameya Chauhan)        (Santosh Kute)       (Piraji, ACMA Insurance) │
│            Admin console (Sushil): all of the above, "acting as"     │
└───────────────────────────────┬──────────────────────────────────────┘
                                │  REST /api/*   +   SSE /api/stream/*
┌───────────────────────────────▼──────────────────────────────────────┐
│  FASTAPI BACKEND                                                     │
│                                                                      │
│  routers/         services/              workflows/   (simulated AE) │
│   auth             case_service           wf01_intake                │
│   cases            rating_service         wf02_extract   ← Vertex AI │
│   documents        policy_service         wf03_validate              │
│   workflows        payment_service        wf04_core_push             │
│   policies         claim_service          wf05_issue_docs            │
│   claims           notification_service   wf06_policy_sync           │
│   payments         audit_service          wf07_claims                │
│   reports          integration_sim        wf08_payment_recon         │
│   notifications                           wf09_lifecycle             │
│   messages                                wf10_notify                │
│   admin                                   wf11_reporting             │
│                                           wf12_sla                   │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
┌───────────────────────────────▼──────────────────────────────────────┐
│  JSON STORE — backend/data/*.json  (atomic read/modify/write)        │
│  + backend/data/uploads/   (source documents)                        │
│  + backend/data/generated/ (issued PDFs)                             │
└──────────────────────────────────────────────────────────────────────┘
                                │
                   ┌────────────▼────────────┐
                   │  Google Vertex AI       │
                   │  Gemini — extraction    │
                   │  and document wording   │
                   └─────────────────────────┘
```

The twelve workflow modules mirror the twelve AutomationEdge workflow families in the
technical architecture document. In this demo they are plain Python; in production each one
becomes a REST call to AutomationEdge. **Keep the boundary clean** — a workflow module may only
be entered through `workflow_runner.start(workflow_id, payload)` and may only report back through
progress events and a final result. No router calls workflow internals directly.

## 2. Repository layout

```
apa-one-hub/
├── CLAUDE.md
├── docs/                           ← these spec files
├── vertex-key.json                 ← provided, gitignored
├── automationedge-logo.png         ← provided
├── run.sh                          ← starts both servers
├── backend/
│   ├── requirements.txt
│   ├── .env.example
│   ├── app/
│   │   ├── main.py                 ← FastAPI app, CORS, startup checks
│   │   ├── config.py               ← settings from .env
│   │   ├── store/
│   │   │   ├── json_store.py       ← atomic read/modify/write + locking
│   │   │   ├── counters.py         ← reference-number generation
│   │   │   └── seed.py             ← initial demo data
│   │   ├── models/                 ← pydantic schemas, one file per entity
│   │   ├── routers/                ← one file per resource
│   │   ├── services/               ← business logic
│   │   ├── workflows/
│   │   │   ├── runner.py           ← start, progress bus, status, result
│   │   │   ├── registry.py         ← workflow_id → callable
│   │   │   └── wf01..wf12.py
│   │   ├── ai/
│   │   │   ├── vertex_client.py    ← model resolution, retries
│   │   │   ├── extraction.py       ← document → fields + confidence
│   │   │   └── wording.py          ← policy/certificate/clause drafting
│   │   └── pdf/                    ← reportlab templates
│   ├── data/                       ← the JSON "database"
│   └── scripts/reset_demo.py
└── frontend/
    ├── index.html
    ├── vite.config.ts              ← /api proxy → :8000
    ├── tailwind.config.ts
    └── src/
        ├── main.tsx, App.tsx, router.tsx
        ├── theme/                  ← tokens.css, ThemeProvider
        ├── lib/                    ← api client, sse hook, format, anime presets
        ├── store/                  ← zustand slices: auth, ui, notifications
        ├── components/
        │   ├── shell/              ← AppShell, Header, SideMenu, GlobalSearch
        │   ├── ui/                 ← Button, Card, Badge, Table, Modal, …
        │   ├── hitl/               ← HitlGate, DecisionBar, ModifyDrawer
        │   ├── process/            ← ProcessRunner, PipelineNode, WorkflowMonitor
        │   ├── charts/             ← KpiCard, TrendChart, DonutChart, FunnelChart
        │   ├── flow/               ← CaseFlowDiagram, SystemIntegrationMap
        │   └── payment/            ← PaymentModal and its stages
        └── pages/
            ├── auth/Login.tsx
            ├── broker/             ← 8 pages + administration
            └── customer/           ← 8 pages
```

## 3. Frontend ⇄ backend contract

### REST

All endpoints live under `/api`. Responses are always wrapped:

```jsonc
{ "ok": true,  "data": { /* … */ } }
{ "ok": false, "error": { "code": "CASE_NOT_FOUND", "message": "No case SUB-2026-004127" } }
```

The API client in `src/lib/api.ts` unwraps `data`, throws a typed `ApiError` on `ok: false`,
and is the only place `fetch` is called. Every mutating call carries the auth token
(`Authorization: Bearer <token>`) and an `X-Correlation-Id` header the client generates.

### Live progress (SSE)

Anything that takes more than a moment is a **workflow run**:

```
POST /api/workflows/{workflow_id}/start   → { requestId, correlationId, steps: [...] }
GET  /api/stream/workflow/{requestId}     → text/event-stream
GET  /api/workflows/runs/{requestId}      → full run record (polling fallback)
```

Each SSE message is one of:

```jsonc
{ "type": "step",     "stepId": "classify", "status": "running", "progress": 0.4,
  "label": "Classifying 4 documents", "detail": "logbook_KDG482M.jpg" }
{ "type": "step",     "stepId": "classify", "status": "done", "durationMs": 1840 }
{ "type": "system",   "system": "VERTEX_AI", "state": "calling" }
{ "type": "log",      "level": "info", "message": "Gemini returned 23 fields" }
{ "type": "complete", "result": { /* workflow-specific */ } }
{ "type": "error",    "code": "...", "message": "...", "recoverable": true }
```

`useWorkflowRun(requestId)` subscribes, keeps the step array in state, and reconnects once on
drop before falling back to polling. **The UI renders from these events** — never from a timer.
Because the work is genuinely fast, each workflow deliberately emits a step event at every
meaningful boundary so the pipeline reads as a sequence rather than a flash. Do not pad with
artificial sleeps beyond a 150–400 ms floor per visible step, and make that floor a single
constant (`DEMO_STEP_FLOOR_MS`) so it can be set to 0.

### The `system` event and the integration panel

Every time a workflow "touches" a simulated external system it emits a `system` event. The
**System Integration Map** (`components/flow/SystemIntegrationMap.tsx`) listens globally and
lights the matching node. Systems: `APAG_CORE`, `DMS`, `VERTEX_AI`, `PAYMENT_GATEWAY`,
`MAIL`, `SMS`, `DMVIC`, `KRA`, `AUTOMATION_EDGE`. This is what demonstrates
"backend systems integrated for functional flow execution", and it is where the
AutomationEdge logo appears.

## 4. Auth

Token-based, deliberately simple. `POST /api/auth/login { username, password }` returns
`{ token, user }`. The token is an opaque UUID stored in `data/sessions.json` with the user id
and an expiry 12 hours out. A dependency `current_user()` resolves it; `require_role("broker_admin")`
guards broker routes. A system admin may send `X-Acting-As: customer|broker|underwriter|admin`;
`current_user()` then returns an *effective user* whose roles are that persona's (audit still
records the admin's id and the persona as actor role). The header is ignored for everyone else.
Store the token in `localStorage`; restore the session on app load via
`GET /api/auth/me`.

`GET /api/auth/demo-users` returns the autofill tiles (username, display name, role label,
one-line description, avatar initials) — **never the passwords in a general listing**; the tile
endpoint may include them because this is a demo, but gate it behind
`settings.demo_mode == True` and comment why.

## 5. Role and data scoping

| Role | Sees |
|---|---|
| `customer` | Only their own cases, policies, claims, payments, messages |
| `broker_admin` | Every case belonging to their broker organisation |
| `underwriter` | Insurer side. Only cases the broker has submitted for underwriting, and everything downstream (issued policies, debit notes, claims), across brokers |
| `system_admin` | Everything, in every organisation. Acts as any persona per request (`X-Acting-As`) |

Details and the permission matrix are in `docs/11-ROLES-AND-ACCESS.md`.

Enforce scoping **in the backend**, in the service layer, not only by hiding menu items.
A customer requesting another customer's case gets `403 FORBIDDEN`.

## 6. Error handling and resilience

- Every router wraps service calls; unhandled exceptions become a 500 with a safe message and
  a logged stack trace with the correlation id.
- Vertex failures: retry twice with backoff, then fall back to the stub extractor and mark
  `"source": "fallback"`. The UI shows an amber "extracted in fallback mode" notice with a
  **Retry with AI** button.
- A workflow that fails sets the run to `failed`, keeps every step completed so far, and the UI
  shows the failed step in red with **Retry** and **Continue manually**.
- File uploads: cap at 20 MB, accept `pdf, png, jpg, jpeg, webp, docx, xlsx`. Reject anything
  else with a readable message. Never trust the client-supplied filename for a path — store
  under a generated id and keep the original name as metadata.
- The JSON store serialises writes behind a single `asyncio.Lock` and writes via temp file +
  `os.replace` so a crash mid-write cannot corrupt a file.

## 7. What is deliberately simulated

State this on an **About this demo** page reachable from the header, so nobody in the room
mistakes it for production:

| Real system | In this demo |
|---|---|
| APAG core (policy, claims, finance) | `services/integration_sim.py` — JSON-backed, with realistic latency and an occasional injected error you can toggle |
| AutomationEdge workflow engine | `app/workflows/` — same start/progress/result contract |
| DMS | `data/generated/` plus a document index |
| Payment gateway (M-PESA, bank, card) | `payment_service` — deterministic success, with a "simulate failure" toggle for the demo |
| Email / SMS | Written to `notifications.json` and shown in an in-app **Outbox** viewer so the audience can see what "was sent" |
| OCR / IDP | **Real** — Google Vertex AI Gemini |

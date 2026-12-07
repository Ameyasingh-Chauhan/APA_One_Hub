# APA One Hub — Demo Build Instructions

You are building **APA One Hub**, a demo of a digital insurance intermediary portal for
ACMA Insurance (Kenya). It is a working full-stack application used to demonstrate the
end-to-end digitisation of **insurance, for more than one product**: **Motor** and **Life** today, with
the product registry (`backend/app/products.py`) built so another can be added. A customer buys a policy through
a broker, the broker processes it with AI document extraction, an underwriter approves it,
the policy is issued, and money moves customer → broker → insurer.

Read every file in `docs/` before writing code. They are the specification.

| File | What it covers |
|---|---|
| `docs/01-ARCHITECTURE.md` | Stack, repo layout, how frontend and backend talk |
| `docs/02-DESIGN-SYSTEM.md` | Colours, dark/light theme, typography, components, motion |
| `docs/03-DATA-MODEL.md` | The JSON "database" — every file and schema |
| `docs/04-BACKEND-SPEC.md` | FastAPI services, every endpoint, Vertex AI extraction |
| `docs/05-BROKER-PORTAL.md` | Every broker/underwriter screen, in detail |
| `docs/06-CUSTOMER-PORTAL.md` | Every customer screen, in detail |
| `docs/07-HITL-AND-FLOW.md` | The 8 human-in-the-loop gates and the case state machine |
| `docs/08-PAYMENTS.md` | The payment modal and the two-leg payment flow |
| `docs/09-BUILD-PLAN.md` | Phased build order with acceptance checks |
| `docs/10-AI-PROMPTS.md` | The prompt library, the rule book, and how every AI output is explained and audited |
| `docs/12-PRODUCTS-AND-INTAKE.md` | Motor and Life, the type-of-business, new-or-renewal flow, Life documents and rules, the extraction visualisation |
| `docs/11-ROLES-AND-ACCESS.md` | The four roles, who issues the policy, broker ⇄ underwriter hand-offs, the admin's "acting as" |

The prompt files themselves ship ready to use in `backend/app/ai/prompts/`, and the rule book
they cite ships as `backend/data/rules.json`. Read `docs/10-AI-PROMPTS.md` before touching
anything in `app/ai/`.

---

## 1. Non-negotiables

Break any of these and the demo fails.

1. **No database.** All state lives in JSON files under `backend/data/`. They are read and
   written on the fly. Every mutation is persisted immediately and atomically.
2. **No external workflow engine.** Everything the real system would hand to AutomationEdge
   runs inside the FastAPI backend, in `backend/app/workflows/`. Each simulated workflow keeps
   the **same call shape** as a real one (`POST /start` → `requestId` → progress events →
   result) so it can be swapped for a real endpoint later without touching the UI.
3. **Real extraction.** Document extraction calls **Google Vertex AI (Gemini)** using the
   service-account JSON in the project root. It is not mocked. If the key is missing or the
   call fails, fall back to a deterministic stub extractor and clearly label the result as
   `"source": "fallback"` — never crash.
3b. **Every AI output shows its working.** No number, decision or recommendation appears in the
   UI without a retrievable reason that cites the rule it came from. See
   `docs/10-AI-PROMPTS.md`. Money is computed in code and *verified* by the model, never
   invented by it.
4. **Four logins** (see §3): customer, broker, underwriter, admin. Each must work with one click
   from the login page. Roles are separate accounts, not hats on one account. The admin alone
   can act as any of the other three.
5. **Every long operation is visualised.** Extraction, validation, policy generation, payment,
   claim assessment and core integration each render a live animated pipeline, driven by real
   server-sent progress events — not a fake `setTimeout`.
6. **HITL everywhere.** The eight gates in `docs/07-HITL-AND-FLOW.md` each render the same
   three controls: **Approve** (green), **Reject** (red), **Modify** (white/outline).
7. **Nothing dead-ends.** Every button does something. Every error is caught and shown as a
   readable message with a retry. No blank screens, no raw stack traces, no `alert()`.

---

## 2. Stack

**Frontend** — `frontend/`
- Node 20+, Vite, React 18, TypeScript
- Tailwind CSS v3 (with CSS custom properties for theming)
- **anime.js v3** for timeline and micro animations
- **Recharts** for charts
- **@xyflow/react** (React Flow) for interactive flow diagrams
- `lucide-react` for icons
- `zustand` for client state, `react-router-dom` v6 for routing
- No component library. Build the components; they are specified in `docs/02-DESIGN-SYSTEM.md`.

**Backend** — `backend/`
- Python 3.11+, FastAPI, uvicorn, pydantic v2
- `google-genai` for Vertex AI
- `pypdf`, `pillow` for document handling; `reportlab` for generated PDFs
- `sse-starlette` for live progress streams
- JSON file store, no ORM, no migrations

**Files you will find in the project root (provided, do not create):**
- `vertex-key.json` — Google Cloud service-account key. Never commit it, never log it,
  never return it from an endpoint. Load it via `GOOGLE_APPLICATION_CREDENTIALS`.
- `automationedge-logo.png` (or `.svg`) — copy to `frontend/public/automationedge-logo.png`
  and show it in the System Integration panel and the workflow monitor.

If either file is absent at startup, log a clear warning and run in fallback mode. Do not crash.

### Gemini model

**Use Gemini 3.8 Flash.** Set it in `backend/.env`:

```ini
GEMINI_MODEL=gemini-3.8-flash
GEMINI_FALLBACK_MODELS=gemini-3.7-flash,gemini-3-flash,gemini-2.5-flash
```

Resolution order, logged at startup so it is never a mystery:

```
GEMINI_MODEL → each fallback in turn → deterministic stub extractor
```

On first run, call the Vertex model-list endpoint once, log the available model IDs and write
them to `backend/data/_vertex_models.json`. If `gemini-3.8-flash` is not in the project's
entitlement list, the fallback chain handles it and the banner says which model is actually
in use. Do not hardcode a model name anywhere outside `config.py`.

Gemini 3.8 Flash takes PDF and image input directly and supports `response_schema`, so every
extraction call is schema-constrained — see `docs/10-AI-PROMPTS.md`.

---

## 3. Logins

Seed `backend/data/users.json` with exactly these four accounts. Passwords are plaintext in the
JSON — this is a demo, say so in a code comment, and do not build real crypto.

| Username | Password | Role(s) | Organisation | Lands on |
|---|---|---|---|---|
| `Santosh Kute` | `123` | `broker_admin` | Savanna Brokers Ltd | `/broker` |
| `Ameya Chauhan` | `1234` | `customer` | (customer of Savanna) | `/customer` |
| `Piraji` | `12` | `underwriter` | ACMA Insurance General (the insurer) | `/underwriter` |
| `Sushil` | `11` | `system_admin` (holds `broker_admin`, `underwriter` and `customer` too) | Platform | `/admin` |

The login page shows **four autofill tiles**, one per account. Clicking a tile fills both fields
and signs in — one click, no typing. Each tile shows the avatar initials, the name, the role
label and a short line of what that persona does.

**Roles are separate logins.** The broker has no underwriter tab and no context switch: Santosh
cannot see the underwriting workbench, and Piraji cannot see broker-only screens. They see each
other's work only through the hand-offs in `docs/11-ROLES-AND-ACCESS.md`.

**Sushil (admin) has every permission** and is the account for demonstrating the whole journey,
from buying a policy to paying to filing a claim, in one login. The header carries an **Acting as**
switch (`Admin · Customer · Broker · Underwriter`). Switching changes the portal shown and the
role the server applies (the frontend sends `X-Acting-As`; the backend honours it for the admin
only), recolours the menu accent (violet for admin, blue for underwriter, orange for broker),
and never logs out or reloads. The admin can approve, reject or modify at every gate, in every
role. Every audit entry records Sushil's own user id and the persona he acted as.
Store the active persona in `zustand` and persist to `localStorage`.

---

## 3a. Build status

All phases (0 to 11) are built (intake, extraction, gates 1-8, underwriting and the quote, core push, policy issuance, payments on both legs,
claims to settlement, the whole customer portal, reports, integration map, workflow monitor, service requests, administration, and the Phase 11 polish and acceptance run). The build plan is complete; `README.md` has the demo script. `docs/09-BUILD-PLAN.md` has the detail.

## 3b. Products and the start of every application

The UI says **insurance**, not "motor insurance": Motor and Life are two products chosen inside the flow.
Both the customer (**Buy insurance**) and the broker (**New submission**) start the same way:

1. **Type of business**: two tiles, **Motor** or **Life**, each listing the documents it needs.
2. **New or renewal**: two tiles.
3. **Renewal**: a list of customers with a policy of that product that is due or has lapsed; picking a row picks the
   customer and the policy. **New**: the broker picks (or adds) a customer; a customer skips this step.
4. **Details** (new business): Motor: the type of vehicle (two wheeler, three wheeler, four wheeler, commercial, passenger),
   the cover, the value and the start date. Life: the plan and the sum assured.
5. **Documents**: the product's own checklist. Motor: registration certificate (RC), KYC ID (Aadhaar, PAN, national ID or
   passport), driving licence, address proof (an electricity bill); optional bill of purchase; an operating permit for a
   commercial or passenger vehicle. Life: KYC ID, address proof, birth certificate, last three months' payslips; the
   medical report above ₹50,00,000. Each file is recognised as it lands.
6. **Extraction** (broker; animated pipeline) or **Send to broker** (customer).

Life has its own classifier and extractor prompts, field catalogue, rules (`LF-*`), checklist and validation, and is
read by the same Gemini pipeline. See `docs/12-PRODUCTS-AND-INTAKE.md`.

## 4. The demo story

Build the app so this runs start to finish without touching any JSON by hand.

1. **Ameya (customer)** signs in, starts *Buy motor insurance*, picks a cover type, uploads a
   logbook, national ID, KRA PIN certificate and a signed proposal form, and submits. He sees
   a tracker that says it is with his broker.
2. **Santosh (broker)** gets a notification and a new case in the Submissions queue. He opens it
   and runs **extraction**. The extraction pipeline animates; Gemini reads the documents and
   returns fields with per-field confidence.
3. **Gate 1 — Intake:** Santosh approves the document set (or requests a missing one, which
   pushes a task to Ameya, who uploads it, which re-runs extraction).
4. **Gate 2 — OCR review:** Santosh sees the extracted values beside the source document with a
   confidence heatmap and cross-document mismatch flags. He corrects what is wrong and approves.
5. **Gate 3 — Proposal:** the broker completes the proposal / underwriting form (pre-filled from the
   extracted data, with every field the insurer requires), **reviews it** (which prints it as a PDF) and
   submits the pack. It goes to APA **before any quote**: the customer has not seen a price yet.
6. **Gate 4 — Underwriting:** the case lands in **Piraji's** (APA's underwriter) workbench with
   the broker's pack: the submitted proposal form first, then documents, verified extracted data, mismatch flags. It shows the risk
   summary, validation results, duplicate check and SLA timer. He presses **Generate quotes**, checks them, and **issues** them (the backend rates
   the risk with deterministic tables (India Motor Tariff structure) plus GST and produces two or three **final quote
   options**; Piraji can amend terms), refers back to the broker with a question, or declines
   (high-value cases route to a maker-checker step first, and Sushil can act as the checker).
7. **Gate 5 — Final quote:** the options return to **Santosh**, who reviews and sends them to
   Ameya (5a). **Ameya approves his chosen option** in his portal (5b). Because the insurer set
   the price, the premium never changes after the customer accepts.
8. **Gate 6 — Policy issuance (by the insurer):** the policy is issued by **APA, i.e. the
   underwriter**, not the broker. The policy-generation pipeline (WF-05) animates and starts by
   itself when the core push succeeds. The backend takes the premium from the accepted quote (and
   proves it with the engine) and uses Gemini only to **draft the wording** of the schedule, clauses and
   certificate, with tokens for every figure; a figure written by the model is refused. The underwriter
   can edit the wording or regenerate the documents. It renders four PDFs: policy schedule, policy document, motor certificate and
   debit note. Piraji approves the issuance; the policy number, final premium and documents
   flow back to Santosh, who gives them to Ameya.
9. **Gate 7 — Payment link:** issuing the policy (gate 6) creates **APA's own payment link**
   (the payee is the insurer). Santosh (broker) approves forwarding it to Ameya. Ameya is notified.
10. **Ameya pays APA directly** (Insurance Act s.64VB: no risk before premium) by UPI, net banking
    or card. The payment modal animates and ends with a Google-Pay-style tick. His policy goes
    **Active** and his documents appear.
11. **Piraji decides the broker's payout** in *Premiums & payouts*: he sees what Ameya paid, the
    payout is pre-filled with the rule book's suggestion (MP-COMM-01 / LF-COMM-01), he can change it,
    and he pays it to Savanna Brokers by bank transfer through the same modal. Santosh sees the payout
    set and paid under *Payments → Payouts from APA*; the debit note settles.
12. **Ameya files a claim** against the active policy, uploads a police abstract and photographs.
    The claims pipeline animates. **Gate 8 — Claim approval:** Santosh lodges the claim and
    recommends an assessment; **Piraji (the insurer) approves the settlement**; it is computed
    and Ameya is notified.

Throughout, the parties exchange messages in a thread on the case (customer ⇄ broker, broker ⇄
underwriter), and each receives notifications.

**Admin run:** steps 1 to 12 can all be performed from **Sushil's** single login by switching
*Acting as* between Customer, Broker and Underwriter. That is the primary demo script.

---

## 5. Build order

Follow `docs/09-BUILD-PLAN.md`. Summary:

1. Backend skeleton, JSON store, seed data, auth
2. Design system, theme, shell (header, left menu, search), login page
3. Case model, upload, extraction pipeline + its visualisation
4. HITL gate component, gates 1–3 (intake, OCR, proposal), rating engine
5. Underwriter workbench, gate 4 (underwriting, issues the final quote), gate 5 (quote approval), maker-checker
6. Policy generation, PDFs, gates 6–7
7. Payments — both legs, the modal
8. Claims, gate 8
9. Customer portal end to end
10. Reports, notifications, messages, system integration panel
11. Polish: animations, dark mode pass, empty states, error states

Each phase ends runnable. Never leave the app broken between phases.

---

## 6. Conventions

- **Currency** is Indian Rupees, formatted `₹1,38,400` (Indian lakh/crore grouping; `Rs. 1,38,400` in PDFs, whose
  fonts have no ₹ glyph). Never show raw floats. Calculations follow Indian rules: the India Motor Tariff structure
  (IDV, OD by class/cc/age, IRDAI third-party tariff, compulsory PA, NCB, compulsory deductible, depreciation on parts)
  and GST (18%; 4.5% / 2.25% on savings life plans). See `backend/app/money.py` and the rule book.
- **Dates** are `12 Nov 2026`; times are 24-hour `14:32`. The customer-facing tracker may use
  relative time ("2 hours ago").
- **References**: cases `SUB-2026-004127`, policies `P/MP/26/00418`, claims `CLM-26-00871`,
  debit notes `DN-26-10932`, receipts `RCP-77120`, payments `PAY-…`, tickets `SR-…`.
  Generate them sequentially from a counter in `backend/data/counters.json`.
- **Every state change writes an audit entry** (`who`, `what`, `when`, `before`, `after`,
  `correlationId`). The audit trail is visible in the UI on each case.
- **Correlation ID** on every workflow run, shown in the workflow monitor.
- Python: `snake_case`, typed, `ruff`-clean. TypeScript: `camelCase`, strict mode, no `any`.
- API responses are `{ ok: true, data: ... }` or `{ ok: false, error: { code, message } }`.

---

## 7. Use the project's skills

Before building any UI, invoke the project's design and motion skills if they are listed as
available in this session — the user has a UI/UX skill and a motion skill installed. Use them
for the login page, the shell, the HITL gates, the processing pipelines, the payment modal and
the dashboards. If a skill is not present, follow `docs/02-DESIGN-SYSTEM.md` directly.

Do not over-decorate. The rule is: **animate what is happening, not what is sitting still.**
A chart that animates once on mount is good; a page where everything slides in every time the
user navigates is not.

---

## 8. Running it

```bash
# backend
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then confirm GEMINI_MODEL and GCP project
uvicorn app.main:app --reload --port 8000

# frontend
cd frontend && npm install && npm run dev     # http://localhost:5173
```

Vite proxies `/api` → `http://localhost:8000`. Provide a root `make dev` or `./run.sh` that
starts both. Provide `backend/scripts/reset_demo.py` that restores the seed JSON so the demo
can be re-run cleanly, and expose it as a **Reset demo** button in the broker's Administration
area with a confirmation dialog.

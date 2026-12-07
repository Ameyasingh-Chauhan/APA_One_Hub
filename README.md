# APA One Hub

A working demo of a digital insurance intermediary portal for **ACMA Insurance (Kenya)**. A customer buys a policy through a
broker, the broker processes it with AI document extraction, APA's underwriter accepts the risk and issues the policy, and the
money moves customer → broker → insurer. Two products today, **Motor** and **Life**, from one product registry
(`backend/app/products.py`).

It is a demo: data lives in JSON files, the core system, workflow engine, payment gateway, DMS, email and SMS are simulated
in the backend. **Document extraction and policy wording are real calls to Google Vertex AI (Gemini)**, with a labelled
fallback when the key is missing. The in-app **About this demo** page lists exactly what is real and what is simulated.

---

## Run it

Requirements: Python 3.11+, Node 20+. Put the service-account key at `vertex-key.json` in the project root (never commit it).
Without it, extraction runs in fallback mode and says so.

```bash
./run.sh            # Linux, macOS, Git Bash: installs on first run, starts both, Ctrl+C stops both
.\run.ps1           # Windows PowerShell: opens one window per server
```

Or by hand:

```bash
cd backend && python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                                  # confirm GEMINI_MODEL and the GCP project
uvicorn app.main:app --port 8000

cd frontend && npm install && npm run dev                             # http://localhost:5173
```

The startup log prints which Gemini model was resolved (`GEMINI_MODEL` → each fallback → the deterministic stub) and writes
the project's available models to `backend/data/_vertex_models.json`.

**Reset the demo** between runs: *Administration → Demo controls → Reset demo* (or the account menu), or
`python backend/scripts/reset_demo.py`. Sample documents: `python backend/scripts/make_demo_documents_v2.py` (motor and life)
and `python backend/scripts/make_claim_documents.py` (a claim on the seeded policy `P/MP/26/00408`), written to `demo_documents/`.

## Logins

One click on the login page; each tile signs in directly. Passwords are plaintext on purpose (demo only).

| Login | Password | Role | Lands on |
|---|---|---|---|
| Ameya Chauhan | `1234` | Customer of Savanna Brokers | `/customer` |
| Santosh Kute | `123` | Broker (Savanna Brokers Ltd) | `/broker` |
| Piraji | `12` | Underwriter (ACMA Insurance General) | `/underwriter` |
| Sushil | `11` | System admin: every permission, plus **Acting as** Customer / Broker / Underwriter | `/admin` |

Roles are separate accounts: the broker cannot see the underwriting workbench and the underwriter cannot see broker screens.
They meet only at the hand-offs (see `docs/11-ROLES-AND-ACCESS.md`). Every action Sushil takes is audited under his own id
with the persona he acted as.

## The demo script

The whole story can be run from **Sushil's** login by switching *Acting as* in the header, or across the four logins.
Every long step draws a live pipeline driven by the server; every approval point shows **Approve / Reject / Modify**.

1. **Customer: Buy insurance.** Pick **Motor**, **New**, the vehicle type, the cover, the value and the start date; upload
   the RC (logbook), a KYC ID, a driving licence and an address proof from `demo_documents/motor`. Send to broker. The home
   page tracker shows it is with the broker.
2. **Broker: Submissions.** Open the new case and run **extraction**: Gemini classifies and reads each document and returns
   fields with confidence.
3. **Gate 1, intake:** approve the document set, or request a missing one (the customer gets a task; uploading it re-runs
   extraction).
4. **Gate 2, OCR review:** values beside the source with the confidence heatmap and cross-document mismatch flags; correct
   and approve.
5. **Gate 3, proposal:** open the **Proposal form** tab, complete the form (pre-filled from the verified data), press **Review the proposal**, confirm (this prints it as a PDF), then **Submit to the underwriter**. No price exists yet.
6. **Underwriter: workbench, gate 4.** Read the **Proposal form** tab (the form as the broker submitted it, with its PDF), then
   the documents and extracted data, the risk summary, validation, duplicate check and SLA. Amend terms if needed, press
   **Generate quotes** (the engine rates the risk from the rule book), check the options, then **Issue the quotes to the broker**,
   or refer back, or decline. High values route to a checker; Sushil can act as checker.
7. **Gate 5, the quote:** the broker sends the options (5a); the customer accepts one (5b). The premium never changes after.
8. **Gate 6, issuance by APA:** after the core push, policy generation (WF-05) runs by itself: the figures come from the
   accepted quote, Gemini drafts only the wording, and four PDFs are rendered (schedule, policy, certificate, debit note).
   The underwriter approves.
9. **Gate 7, payment link:** the broker sends it.
10. **Customer pays the broker** (M-PESA, card or bank). The policy goes **Active** and its documents appear.
11. **Broker pays APA** the net premium from *Payments → Settle with APA*; the **underwriter confirms receipt** in *Broker
    settlements*. The debit note settles and reconciliation shows matched.
12. **Customer files a claim** with the police abstract and photographs (`demo_documents/claim`). The broker lodges it with a
    recommendation; **gate 8**: the underwriter approves the settlement (a second approval above ₹2,50,000).

Shortcut: seeded case `SUB-2026-004122` is waiting on the customer's quote acceptance, so steps 7 to 11 can be shown
without running extraction. Seeded policy `P/MP/26/00408` (KDA 771P) is active for a claim.

Afterwards, *Reports & documents* shows the charts, reports with CSV/Excel export, the document repository, the system
integration map (run a test call to watch an edge light up) and the workflow monitor with step timings and correlation ids.
*Administration* has the rating editor: change a base rate and the worked example recalculates; save it and the next quote
uses it.

### Life cases in the demo data

After **Reset demo** there is a Life case at every stage, none of them Ameya's (his account stays clean for the live run).
Each is built through the real checklist, validation and Life rating engine, so every figure, loading and flag is genuine.

| Case | Customer | Plan | Stage | What it shows |
|---|---|---|---|---|
| SUB-2026-004127 | Achieng Ouma | Term ₹75,00,000, 25 yrs, monthly | With the broker | Fresh portal application with a medical report (above ₹50 lakh, LF-DOC-02): approve intake and run extraction |
| SUB-2026-004128 | Otieno Odhiambo | Endowment ₹25,00,000, 15 yrs | Proposal (gate 3) | Life proposal form: health, income, beneficiaries; review it and submit |
| SUB-2026-004129 | Njeri Mwangi | Term ₹1,50,00,000, 30 yrs + critical illness | Underwriting pool | "High value": needs a checker (LF-UW-05); submitted proposal PDF |
| SUB-2026-004130 | Mutua Kilonzo | Education ₹20,00,000, 15 yrs, quarterly | With Piraji | Smoker on BP medication: smoker, condition and mode loadings; generate quotes, amend terms |
| SUB-2026-004131 | Wanjiru Kamau | Term ₹50,00,000, 20 yrs, monthly | Quote with the customer | Three options (Standard, Plus, Essential) |
| SUB-2026-004132 | Fatuma Hassan | Whole life ₹20,00,000 | Active, settled | Customer paid APA, APA paid the broker's payout |
| SUB-2026-004133 | Otieno Odhiambo | Term ₹40,00,000 + accidental death | Active, unpaid | Payment link with the customer |
| SUB-2026-004134 | Kiprotich Langat | Term ₹60,00,000 | Declined | Uncontrolled diabetes, BMI 33.9: the decline reason cites the rules |

## Layout

```
backend/   FastAPI, JSON store (data/), workflows/ (simulated AutomationEdge), ai/ (Vertex prompts and rules), pdf/, tests/
frontend/  Vite + React 18 + TypeScript, Tailwind, anime.js, Recharts, React Flow
docs/      the specification: architecture, design system, data model, every screen, the gates, payments, prompts, roles
```

Tests: `cd backend && python -m pytest -q` (the backend suite) and `cd frontend && npx tsc --noEmit -p .`.

## Open questions for APA

Raise these before a stakeholder session rather than guessing (from `docs/09-BUILD-PLAN.md`):

1. **Gemini entitlement.** Configured for `gemini-3.8-flash` with fallbacks; confirm the Vertex project is entitled in the
   region. The About page and startup log show the model actually in use.
2. **Customer login** goes beyond the Phase 1 requirements (brokers only; clients receive documents). It is shown as
   customer-initiated, broker-assisted business, a forward look. Confirm that framing.
3. **Commission** is assumed at 10% of the subtotal excluding levies. Confirm the rate and basis.
4. **Completeness gating** is advisory by default (*Administration → Thresholds* switches it to a hard gate). Confirm which.
5. **Maker-checker thresholds** (motor IDV above ₹25,00,000, life sum assured above ₹1,00,00,000, premium above ₹1,00,000) are assumed. Confirm with underwriting.
6. **Claim settlement route:** the demo pays the customer through the broker. Confirm whether APA pays the insured directly.
7. **The rule book** (`backend/data/rules.json`): the structure and statutory levies are right, but every rate, loading,
   NCD band, extension price, limit and excess is a plausible Kenyan figure, not one supplied by APA. The engine and every AI
   prompt read that one file, so correcting it is a single edit. Walk through it with underwriting before anyone sees a quote.

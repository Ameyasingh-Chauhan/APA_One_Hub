# 05 — Broker Portal (Santosh Kute)

The broker's own login. There is **no underwriter tab and no context switch** here: the
underwriter is a different person at the insurer (Piraji, see `docs/11-ROLES-AND-ACCESS.md`).
The broker sees underwriting only as a status ("With underwriter") and as the messages and
decisions Piraji sends back. The admin (Sushil) reaches this portal by acting as the broker.

```
Dashboard
New submission
Submissions                 ● count
Policies
Claims                      ● count
Payments
Reports & documents
────────────────────────
Service requests
Administration
```

Service requests and Administration sit below a divider — they are supporting, not part of the
main journey.

---

## As built (Phases 6 to 11): where the screens differ from the text below

The sections below are the original design; these are the deliberate differences in what shipped.

- **Dashboard (§1).** Six KPI tiles from `GET /reports/dashboard` (submissions, median time to quote, first-time complete,
  extraction accuracy, premium written, customer self-service), each with a sparkline and a signed delta against a named period.
  Then **Needs you now** (cases at a broker step, breached SLA first), the compact integration map, submissions per week, the
  funnel and four quick actions. The workflow-monitor strip lives in Reports (tab 5) and on the admin's Control tower.
- **Reports (§9).** No dual-axis chart anywhere (dataviz rule): "submissions and time to quote" is two aligned charts,
  columns above a line. Every chart has a Chart/Table toggle, a removable filter chip and an updated time; the palette is the
  validated `--series-*` set in `theme/tokens.css`. The tab lives in the URL (`?tab=reports|documents|integration|monitor`).
  The workflow monitor expands a run into a waterfall of step durations on one time axis, with logs and Retry.
- **Service requests (§10).** Attachments on a new request are not built; the related reference is typed.
- **Administration (§11).** Sections in a side list (`?s=`): Rating, Thresholds, SLA targets, Checklists, Organisation,
  Core system, Outbox, Demo controls; Users & roles is the admin's page (`/admin/users`). Rates are edited in the rule book
  (`rules.json`), not `config.json`, so the engine and every prompt read the same numbers; saving needs a reason and bumps the
  rule-book version. Levies are part of the rating editor. Checklists reorder and toggle required; adding a new document type or
  a new conditional rule is not built. Banking details are not on the screen (they stay in the seed).
- **Underwriter portal (§5).** Also has a dashboard and Reports from `GET /reports/insurer` (decisions per week, premium by
  product, claims by status, net owed by broker) and a Messages page for broker conversations (`GET /reports/threads`).

---

## 1. Dashboard

**Row 1 — four KPI cards** (`KpiCard`, counting up on mount, each with a 12-point sparkline):

| Card | Value | Secondary |
|---|---|---|
| Open submissions | count | delta vs last week, green/red arrow |
| Awaiting your input | count, in **orange** | "missing items / low-confidence fields" |
| Issued this week | count | "avg 5h 20m to issue" |
| Premium due | `₹1.84 Cr` | "7 debit notes · 2 overdue" (overdue in red) |

**Row 2, left (2/3) — Recent submissions.** Table: reference, insured, reg. no., type, status
pill, time with underwriter / age. Row click opens the case. A **View all →** link to
Submissions. Above the table, filter chips: `All · Needs me · With underwriter · Issued`.

**Row 2, right (1/3) — two stacked cards:**
- **Needs your attention** — up to five tinted rows, each a real actionable item
  (`SUB-2026-004119 · Logbook copy missing`, `SUB-2026-004098 · 3 fields need confirmation`,
  `CLM-26-00871 · Police abstract requested`). Clicking jumps straight to the gate that needs
  deciding, not merely to the case.
- **Quick actions** — `+ New submission` (primary), `Intimate a claim`, `Pay a debit note`.

**Row 3 — two charts side by side:**
- **Submissions this quarter** — stacked bar by week (issued / in underwriting / awaiting
  customer / rejected). Clicking a segment filters the Submissions page.
- **Live system integration** — the compact `<SystemIntegrationMap>`, with the AutomationEdge
  logo, edges pulsing as real workflows touch each system. Links to the full map.

**Row 4 — Workflow monitor strip.** The last six workflow runs: id, workflow name, entity,
duration, status chip, correlation id. Links to the full monitor. This is what shows the
audience that something real is executing underneath.

---

## 2. New submission

A `Stepper` of five steps: **Type of business → New or renewal → Customer (or Policy to renew) → Documents → Extract & review**.
The full contract is in `docs/12-PRODUCTS-AND-INTAKE.md`; summary below.

### Steps 1 to 3 — Type of business, new or renewal, customer or policy
1. Two tiles: **Motor insurance** and **Life insurance**, each listing the documents it needs.
2. Two tiles: **New** and **Renew an existing policy**.
3. **New**: a customer picker (search existing customers or **+ New customer** with an inline form: name, type, KRA
   PIN, national ID, phone, email, address). **Renewal**: the list of customers whose policy of that product is due
   or has lapsed; choosing a row chooses the customer and the policy.

### Step 2 — Upload documents
Left (2/3): the `FileDropzone` — *"Drag and drop PDF, image, Word or Excel. Handwritten forms
and phone photos are supported. Up to 20 MB per file."* Plus a **Take a photo** button that
opens the device camera on mobile.

Beneath it, one row per file: filename · detected type chip · status. Status progresses
`Uploading → Classifying → Classified as Logbook (97%)`. Classification runs as each file
lands, so the chips appear one by one.

Right (1/3): two cards.
- **Required documents** — the live checklist from `config.checklists`. Green tick when
  present, red cross when missing, hollow circle when conditional and not yet applicable.
  It updates as files are classified — this is a small thing that reads as intelligence.
- **Other ways to submit** — the email-to-portal address `motor-submissions@apa-onehub.example`
  with a copy button, and a note that registered broker emails create a case automatically.

A primary **Extract data** button is enabled once at least one document is classified.

### Step 3 — Review & confirm
This is the **OCR review screen**, the most important screen in the product. Three columns.

**Left (280px) — Documents.** Each uploaded file as a card: thumbnail, name, detected type,
per-document confidence, page count. Selecting one loads it in the viewer. A re-classify
dropdown on each card.

**Centre (flexible) — Document viewer.** The actual PDF/image rendered, page navigation,
zoom, and **highlight overlays**: when a field is focused on the right, its `verbatim` text is
highlighted on the page and scrolled into view. Clicking a highlight focuses the field. This
two-way link is the detail that sells the whole thing.

**Right (420px) — Extracted data**, grouped into collapsible sections: *Customer · Vehicle ·
Cover · Drivers · History · Premium · Declaration*. Each field row:

```
Chassis number                                        [ 48% ]  ⟶ source
┌────────────────────────────────────────────────────┐
│ NZE141-9108812                                     │   ← editable, amber/red tinted border
└────────────────────────────────────────────────────┘
⚠ Logbook reads NZE141-9108812, proposal form reads NZE141-9108B12   [Use logbook] [Use form]
```

- Confidence chip, colour-tinted per the heatmap bands.
- Editing a field turns it blue-bordered and marks it `corrected` with a small "edited" tag;
  an undo returns the original. Every correction is persisted immediately via
  `PATCH /cases/{id}/extraction/fields` — never batched until submit.
- Mismatches render as an inline resolution strip with one button per candidate value.
- A sticky summary bar at the top of the column: *23 fields · overall confidence 91% ·
  3 need review · 1 mismatch unresolved*, with a **Jump to next issue** button.

Above all three columns, while extraction is running, the `<ProcessRunner>` replaces the
content with the live pipeline, then collapses to a single summary line when done
(*Extracted 23 fields from 4 documents in 7.4s · Gemini 2.5 Flash · 91% confidence*) which can
be expanded to re-watch the run.

At the bottom: the `<CaseFlowDiagram>` and **Gate 1** (intake) then **Gate 2** (OCR review).

### Step 4 — Submit
A read-only summary of the confirmed data, the checklist, and **Generate quote** as the primary
action, which moves to the quote stage.

---

## 3. Submissions

The case list and the broker's working queue.

- **Filter bar**: free-text search, status multi-select, business type, date range, and a
  saved-view dropdown (`Needs me`, `With underwriter`, `Awaiting customer`, `Issued this month`).
- **Table**: reference · insured · reg. no. · type · stage (a small 8-dot progress indicator
  showing which gate the case is at) · status pill · confidence · SLA remaining · updated.
  Sortable, paginated, with a count and a CSV export.
- **Row hover** reveals quick actions: Open, Message customer, Reassign.
- **Bulk select** for: assign to me, export, send reminder.
- **Empty and loading states** built properly — skeleton rows, not a spinner.

### Case detail (`/broker/submissions/:id`)

Header: reference, insured name, business type badge, status pill, SLA chip, and actions
(Message customer, Reassign, Withdraw, Print).

Then the `<CaseFlowDiagram>` across the full width, current stage highlighted.

Tabs: **Overview · Documents · Extracted data · Quote · Underwriting · Documents issued ·
Activity · Audit · Messages**.

- **Overview** — insured, vehicle, cover requested, drivers, checklist, validation summary
  (the six green ticks from the architecture mockup), duplicate-check result, and the active
  HITL gate panel pinned at the bottom.
- **Extracted data** — the three-column review screen from Step 3, re-usable here.
- **Quote** — the options as cards with full premium breakdowns (see §4).
- **Underwriting** — read-only mirror of what the underwriter saw and decided.
- **Messages** — the thread with the customer, with a document-request composer.

---

### Proposal form (gate 3)

At `proposal_review` the case opens on a **Proposal form** tab: the insurer's form laid out in sections (Motor: proposer, vehicle,
use and security, cover, driver, declaration; Life: proposer, occupation and income, plan, health and lifestyle, medical,
beneficiaries, declaration), every field pre-filled from the verified data with its source, editable in place, required fields
marked. **Review the proposal** opens it read-only; confirming stamps the review and prints the PDF. The gate's Approve is
**Submit to the underwriter**, blocked until the form has been reviewed as it now stands.

After the customer accepts a quote the case shows the WF-04 core push with a note that it is automatic: nothing for the broker to
do until APA issues the policy and the payment link is ready to forward (gate 7).

## 4. Final quote stage (inside the case)

Shown when the case reaches `quote_review`: the **insurer's** final options, produced when the underwriter
accepted at gate 4. The broker reviews and sends them (gate 5a); they cannot be re-priced here, only
sent back with **Ask underwriter to re-quote**. Before this, the case shows a clearly-labelled
*indicative estimate* only.

- **Options as cards**, two or three across. Each: option name, cover type, sum insured,
  a large total, a `Recommended` ribbon on one, and an expandable itemised breakdown —
  basic premium, loadings, NCD discount, each extra, subtotal, then **Training Levy, PCF Levy
  and Stamp Duty shown as distinct statutory lines**, then the total. Below, limits and excesses
  in a two-column list.
- A small **donut** beside the breakdown showing premium composition (basic / extras / levies).
- **Modify** at this gate opens a drawer with cover type, sum insured, period, extras
  checkboxes and a loadings override; changing anything re-rates live and the numbers animate
  to their new values.
- **Approve** opens a confirm sheet: *"Send 2 options to Ameya Chauhan"*, with a preview of the
  email and SMS that will be sent, and an optional covering note. Sending moves the case to
  `awaiting_customer_quote`.
- Once the customer decides, the card they chose gets a green border and a
  *"Accepted by customer · 13 Nov 14:12"* stamp.

---

## 5. Underwriter workbench (Piraji's portal, `/underwriter`)

This is the **insurer's** screen, in a separate portal with its own menu: Dashboard, Underwriting
workbench, Policies issued, Claims, Broker settlements, Reports, Messages. Follows the
architecture mockup closely. Reachable by the `underwriter` role (and by the admin acting as it).

**What the underwriter receives from the broker** (the *submission pack*, read-only to the
underwriter): the classified source documents, the verified extracted data with per-field
confidence and the broker's corrections, the cross-document mismatch flags, the quote the
customer accepted with its working, and the broker's notes. The underwriter can **refer back**
to the broker with a question (case goes to `proposal_review` with the comment) or decline.

**What the underwriter sends back:** the decision with reasons; amended terms if any (loading,
excess, limits) and therefore the **final premium**; the issued policy number, the four policy
documents and the debit note. The broker passes these to the customer and collects the premium.

**Left (1/3) — Pool.** Header `Pool · 18 open`, sort selector (SLA / confidence / value / age).
Each row: case reference, insured, type, confidence chip, SLA remaining (red under 1h).
Selecting a row loads it on the right. A tab beside *Pool* for **My cases**.

**Right (2/3) — the case under review:**

1. **Header strip** — reference · insured · `NEW BUSINESS` badge · "Picked up by D. Ochieng ·
   reassign". A **Pick up** button if unassigned.
2. **Key facts row** — Vehicle · Cover / Sum insured · Premium (at broker rates).
3. **Signal cards** — green *Duplicate check — no active policy for KDJ 483S in core*;
   amber *Flag — sum insured above maker-checker threshold*. Red if a check fails.
4. **Validation summary** — a grid of six checks with ticks or crosses: required documents
   complete, PIN format valid, cross-document fields match, period dates valid, rating tables
   applied, corrections logged (n). Below it three buttons: **Open information screen**,
   **View source documents**, **Activity history**.
5. **Risk summary** — a short generated narrative (Vertex, prose only) plus the driver and
   claims history at a glance. Label it *AI-prepared summary — verify against the documents.*
6. **Proposal form tab** (first) — the form exactly as the broker submitted it, with View and Download PDF; then
   **Documents and extracted data**, Messages and Activity.
7. **Quotes** — **Generate quotes** rates the case at the current terms (the same engine and the same two or three options as
   before) and shows them; **Generate again** after amending terms. A change after generating marks them stale.
8. **Decision** — the gate 4 `HitlGate`. Comment box (*required for reject / request info*),
   then `Issue the quotes to the broker` / `Request information` / `Reject with comments`.
   Approve is blocked until the quotes are generated, and issues exactly those options. Modify opens an **Amend terms** drawer: premium loading %, excess overrides, limit
   overrides, added clauses, each with a mandatory reason.

When accepted and flagged, a **Checker review** panel appears below with its own approve/reject
and the maker's decision shown above it for comparison.

After approval, the `<ProcessRunner>` for WF-04 (core push) runs inline, then WF-05
(policy generation) — the longest and most impressive pipeline in the demo. On core error the
run shows the failed step in red with **Retry** and **Continue manually**.

---

## 6. Policies

Matches the architecture mockup.

- **Filters**: search by reg. no. / policy no. / insured, status, expiry window
  (`Next 30 / 60 / 90 days`), cover type. **Export Excel** top right.
- **Table (2/3)**: policy no. · insured · reg. no. · cover · expiry · status pill.
  Footer: *Status synchronised from APAG core · last refreshed 09:42* with a manual
  **Refresh** that runs WF-06 and animates the timestamp.
- **Detail panel (1/3)**: policy number with status, insured, vehicle, period, premium with a
  paid/unpaid indicator, then **Documents** — four rows (debit note, policy schedule, policy
  document, motor certificate) each with a PDF button that opens the generated file in a viewer
  modal with download. Then three actions: **Renew** (primary), **Endorse**, **Cancel** (red
  outline).
  - *Renew* creates a renewal case pre-filled from the policy, with an NCD band suggested from
    the claims history, and routes into the normal flow at gate 1.
  - *Endorse* opens a drawer to choose what changes (cover, sum insured, vehicle, driver,
    period) and submits an endorsement case to underwriting.
  - *Cancel* requires a reason and effective date, and is **blocked** with a clear message if
    there are outstanding dues or an open claim.
- A **Renewals due** band at the top of the page when any policy expires within 60 days, with a
  one-click *Start renewal* per policy.

---

## 7. Claims

- **Queue**: status filter tabs (`All · Awaiting documents · Under assessment · Approved ·
  Settled · Repudiated`), table of claim no. · policy · insured · incident date · type ·
  estimated loss · status · SLA.
- **Intimate a claim** — a stepper: pick policy (search, shows cover and excess), incident
  details (date, time, location, description, estimated loss, claim type), upload documents
  against the claim checklist, review and submit. Policy validity, period and cover are checked
  live and shown as green/red strips before submit.
- **Claim detail**:
  - Header with claim reference, policy link, status, SLA.
  - **Status timeline** as a horizontal tracker: Received → Validated → Documents → Assessment →
    Decision → Settlement, with the current step pulsing.
  - **Policy validation** card: policy active, incident in period, cover includes claim type,
    excess applicable `₹20,000`.
  - **Documents** with the claim checklist and a **Request documents** action that notifies the
    customer.
  - **Assessment** — run assessment starts WF-07 with its `<ProcessRunner>`; the result fills
    in assessor, assessed amount and notes, all editable.
  - **Settlement calculator**: assessed amount − excess − salvage = net payable, each line
    editable, the total animating on change.
  - **Gate 8** at the bottom. Approve above the authority limit routes to checker.
  - Duplicate and fraud flags shown as amber/red banners when set.
- Approved claims expose a **Settle** action that creates the settlement payment.

---

## 8. Payments

Two legs, clearly separated. See `docs/08-PAYMENTS.md` for the modal itself.

**Tabs: `Collect from customers` · `Settle with APA` · `Reconciliation` · `Receipts`**

### Collect from customers
Debit notes where the customer leg is outstanding. Table: debit note · policy · insured · due
date (overdue in red) · amount. Each row has **Send payment link** (gate 7 if not yet sent) and
**Record manual payment**. A summary card shows total outstanding and total overdue.

### Settle with APA
Debit notes the customer has paid but the broker has not yet remitted. Table: debit note ·
policy · gross · commission (10%) · **net payable to APA** · age. Rows are checkbox-selectable
and a right-hand **Settlement summary** card totals the selection:

```
3 debit notes selected
Gross premium collected      ₹412,300
Less broker commission        ₹41,230
──────────────────────────────────────────
Net payable to APA           ₹371,070
Pay with  ( ) M-PESA  ( ) Bank transfer  ( ) Card
[ Pay ₹371,070 ]
```

This is the broker→insurer leg. The same payment modal handles it.

### Reconciliation
Three columns of counts (Matched / Pending match / Exceptions) and a table of unmatched
transactions with **Resolve** actions (match manually, mark as duplicate, raise a query).
A small chart of reconciliation status over the last 14 days.

### Receipts
Every confirmed payment, both legs: receipt no., method, date, amount, leg, reconciliation
status, with a PDF receipt download.

---

## 9. Reports & documents

**Tab 1 — Dashboard.** KPI row (turnaround, first-time-complete rate, extraction accuracy,
broker adoption), then:
- Submissions and turnaround trend — 12-week line/area chart with a dual axis
- Funnel — intake → extracted → underwriting → issued → paid, horizontal, with drop-off
  percentages between stages
- Donut — cover mix
- Radial gauge — SLA compliance, with breached count
- Horizontal bars — extraction accuracy by document type (this is where handwritten proposal
  forms visibly score lower, which is an honest and useful thing to show)
- Every chart: hover tooltip, click-to-filter, and a data-refresh timestamp

**Tab 2 — Reports.** Parameterised reports (submissions and statuses, turnaround, approval and
rejection rates, production, claims, premium collection) with date range, status and product
filters, an on-screen table and **Export CSV / Excel**.

**Tab 3 — Document repository.** Global document search across submitted and generated
documents: filter by type, case, policy, claim, date. Grid or list view with thumbnails, a
preview modal and download. Shows the DMS index reference for each.

**Tab 4 — System integration map.** The full-page `<SystemIntegrationMap>` with the
AutomationEdge logo, a live edge-activity log, and per-system cards showing last call,
average latency, success rate and calls today. A **Run a test call** button per system makes
the map demonstrable on demand.

**Tab 5 — Workflow monitor.** Every workflow run: id, workflow, entity, trigger, duration,
status, correlation id, systems touched. Expanding a row replays the full step list and logs,
with a **Retry** for failed runs. This is the AutomationEdge story made concrete.

---

## 10. Service requests

Ticket list with category and status filters, SLA chips (amber at risk, red breached), and a
detail view with the conversation thread, internal notes toggle, reassign, resolve with a
required resolution note, close, reopen within the window, and a satisfaction capture on
closure. A **Raise a request** form with category, subject, description, related policy/claim
and attachments.

---

## 11. Administration

Grouped into cards, all editable and persisted to `config.json`:

- **Users & roles** — the broker organisation's users, add/edit/deactivate, role assignment.
  Sensitive changes (banking, licence, role elevation) show a maker-checker notice.
- **Organisation profile** — name, contacts, IRA licence with expiry, KRA PIN, banking details,
  commission rate.
- **Rating configuration** — base rates, extras, loadings, NCD bands, commission. Changing a
  rate immediately affects new quotes; show a worked example that recalculates live as the
  values are edited.
- **Levies** — Training Levy, PCF Levy, Stamp Duty.
- **Checklists** — per product and business type, drag to reorder, toggle required, add
  conditional rules.
- **Thresholds** — confidence bands, maker-checker triggers, claim authority limit, and the
  **completeness hard-gate toggle** (the open item from the requirements spec — make it a
  visible switch, because it is a live business decision).
- **SLA targets** — per stage.
- **Core system panel** — the simulated APAG core's records, with latency and error-injection
  controls. Clearly labelled as demo instrumentation.
- **Demo controls** — step floor, simulate payment failure, **Reset demo** (confirmation
  required, re-seeds everything).

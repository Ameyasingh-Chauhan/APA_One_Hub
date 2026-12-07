# 07 — Human-in-the-Loop Gates and the Case State Machine

Nothing advances in APA One Hub without a person deciding. The platform extracts, validates,
rates, drafts and reconciles; a human approves. That is the product's central claim and the
demo must make it unmistakable.

---

## As built

The gates, the machine and maker-checker below are as built. Two lifecycles outside the case machine, settled during
Phases 6 to 8:

- **Policy:** `pending_issue` (drafted by WF-05, seen by the insurer only) → gate 6 → `pending_payment` → gate 7 sends the
  link → `active` when the customer pays. The customer sees the debit note once the link is sent, and the policy documents only
  after payment. A customer never sees commission or net.
- **Claim:** `intimated` → `registered` → `awaiting_documents` ⇄ `under_assessment` → `lodged` (the broker's recommendation)
  → gate 8 → (`awaiting_checker` above `claimAuthorityLimit`) → `approved` → `settled`; `repudiated` is terminal and carries a
  reason the customer can query. Settlement = assessed − excess − salvage, capped at the sum insured.

---

## 1. The eight gates

| # | Gate | Who decides | Approve means | Reject means | Modify means |
|---|---|---|---|---|---|
| 1 | **Intake — document collection** | Broker | The document set is complete enough to extract | Request missing items from the customer | Add, replace or re-classify a document |
| 2 | **OCR review** | Broker | The extracted data is correct | Send back for better documents | Correct field values inline |
| 3 | **Proposal approval** | Broker | Submit the reviewed proposal form and pack to underwriting (no quote yet). Blocked until the broker has reviewed the completed form as it now stands (review prints it as a PDF) | Return to OCR review | Edit the proposal form before submitting |
| 4 | **Underwriting** | Underwriter (+ checker if flagged) | After reading the proposal form, documents and data, the underwriter presses **Generate quotes** (the rating engine produces the options); Approve issues exactly those options. Blocked until generated, and again if the terms or data change afterwards | Decline, with comments to the broker (or refer back with a question) | Accept with amended terms (loading, excess, limits) |
| 5 | **Final quote approval** | Broker (5a), then **Customer** (5b) | Broker: send the insurer's quote options to the customer. Customer: I accept this option | Broker: ask the underwriter to re-quote. Customer: decline, with a reason | Broker: adjust extras or sum insured, which sends it back to the underwriter to re-rate |
| 6 | **Policy issuance** | **Underwriter** (the insurer issues) | Issue the policy and release the documents to the broker | Regenerate | Edit the schedule or clause wording before release |
| 7 | **Payment link** | Broker | Send the payment request to the customer | Hold — do not send yet | Change the amount, due date or instalment terms |
| 8 | **Claim approval** | **Underwriter** (insurer's claims authority) on the broker's recommendation | Approve the settlement | Repudiate, with a documented reason | Adjust the assessed amount, excess or salvage |

Three controls, always the same, always in the same order:

```
[ ✔  Approve ]        solid green,   primary weight
[ ✎  Modify  ]        white / outline, neutral
[ ✕  Reject  ]        outline red,   destructive
```

Approve sits left because it is the common path. Modify is neutral because it is neither
success nor failure. Reject is never the visually dominant control.

---

## 2. `<HitlGate>` — build once, use eight times

`components/hitl/HitlGate.tsx`

```tsx
<HitlGate
  caseId={caseId}
  stage={2}
  title="OCR review"
  subtitle="Confirm the extracted data before it goes to underwriting"
  summary={<ExtractionSummary …/>}       // what the human is deciding on
  blockers={blockers}                    // string[] — Approve disabled while non-empty
  requireCommentOn={['reject']}
  modifyRenderer={<FieldCorrectionPanel …/>}
  onDecided={(result) => …}
/>
```

Behaviour:

- **Approve** — disabled while `blockers` is non-empty, with a tooltip naming the first blocker.
  On click: the button fills, a checkmark path draws over 220 ms, the card flashes a green ring,
  the flow diagram node flips to done, and the next stage animates in. Then it `POST`s and, on
  success, usually starts the next workflow and shows its `<ProcessRunner>` in place.
- **Reject** — opens a required-comment composer. For stage 1 and 2 the composer also offers a
  **checklist of items to request**, which becomes a task and a notification for the customer.
  On confirm: 4px shake, red ring, status moves back.
- **Modify** — opens a right-hand `Drawer` with the stage-specific editor (field corrections,
  cover adjustment, terms amendment, wording editor, amount editor). Saving records each change
  as `{ path, before, after, reason }` in the gate's `modifications[]`, writes an audit entry,
  and **leaves the gate open** — modify is not a decision, it is preparation for one.
- Every decision writes `case.gates[stage]`, a timeline entry and an audit entry, and fires the
  notifications in `docs/04-BACKEND-SPEC.md` §7.
- Gates are strictly ordered (`services/gate_service.py` is the one place a decision is taken; the server computes the blockers, the screen only shows them). Deciding stage 4 while stage 3 is pending returns
  `GATE_OUT_OF_SEQUENCE`. A gate already decided shows as a read-only **decision receipt** —
  who, when, what they said, what they changed — with a **Reopen** action for the broker that
  is itself audited.

### Where the gate appears

Each gate renders inside the case detail page, in a panel pinned below the working area, with
the `<CaseFlowDiagram>` above it so the human always sees where they are in the journey. On
mobile it becomes a sticky bottom action bar.

---

## 3. Case state machine

```
                    ┌──────────┐
                    │  draft   │  customer is still filling the application
                    └────┬─────┘
                         │ submit
                    ┌────▼─────────────┐
   gate 1  ◄────────│ submitted_to_broker │  broker's queue
                    └────┬─────────────┘
                         │ broker clicks Extract  → WF-02
                    ┌────▼──────────┐
                    │  extracting   │  ProcessRunner visible
                    └────┬──────────┘
                         │ WF-02 complete → WF-03
                    ┌────▼──────────┐
   gate 2  ◄────────│  ocr_review   │◄─────┐
                    └────┬──────────┘      │ documents supplied → re-extract
                         │ approve         │
                         │          ┌──────┴───────────────┐
                         │          │ awaiting_customer_docs │  gate 1 or 2 rejected
                         │          └────────────────────────┘
                    ┌────▼──────────────┐
   gate 3  ◄────────│ proposal_review   │  broker completes the insurer's proposal form
                    └────┬──────────────┘
                         │ submit to underwriting (NO quote yet)
                    ┌────▼──────────────┐
                    │ underwriting_pool │  SLA timer running, shared pool; the broker may still pull it back
                    │                   │  to proposal_review (Reopen) until an underwriter picks it up
                    └────┬──────────────┘
                         │ underwriter picks up
                    ┌────▼──────────────┐
   gate 4  ◄────────│ underwriting_review │──reject──► uw_rejected ──► back to broker
                    └────┬──────────────┘   (or refer back ──► proposal_review)
                         │ accept → rating engine produces the final quote options
                    ┌────▼──────────────┐   only when flagged (see §4)
                    │ awaiting_checker  │────────────┐
                    └────┬──────────────┘            │ checker rejects → underwriting_review
                         │ checker approves          │
                    ┌────▼──────────────┐            │
   gate 5a ◄────────│ quote_review      │────────────┘   broker sends, or asks for a re-quote
                    └────┬──────────────┘
                         │ broker approves + sends
                    ┌────▼──────────────────┐
   gate 5b ◄────────│ awaiting_customer_quote │  customer picks an option
                    └────┬──────────────────┘
                         │ customer approves
                    ┌────▼──────────────┐
                    │ pushing_to_core   │  WF-04       errors → core_error (retryable)
                    └────┬──────────────┘
                         │ core accepted
                    ┌────▼──────────────┐
                    │ generating_policy │  WF-05 — rate, draft, render 4 PDFs
                    └────┬──────────────┘
                    ┌────▼──────────────┐
   gate 6  ◄────────│ issuance_review   │  broker checks the documents
                    └────┬──────────────┘
                         │ approve
                    ┌────▼──────────────┐
   gate 7  ◄────────│ payment_pending   │  broker approves sending the payment link
                    └────┬──────────────┘
                         │ customer pays (leg 1)
                    ┌────▼──────────────┐
                    │  policy_active    │  ← the case is done; the policy takes over
                    └───────────────────┘

   terminal: withdrawn · uw_rejected · expired
```

Claims run their own short machine, ending at gate 8:

```
intimated → registered → awaiting_documents ⇄ under_assessment
   → [gate 8] → approved → settled
                 └─ repudiated (terminal, reason required)
```

Store the whole machine in one place — `services/case_state.py` — as a dict of
`{ status: { allowed_next: [...], gate: n|None, actor: "broker"|"customer"|"underwriter" } }`.
Every transition goes through `case_state.transition(case, to_status, actor)`, which validates
the move, writes the timeline and audit entries, and triggers the notification. **No router or
service may set `case["status"]` directly.** Export the same map to the frontend from
`GET /api/admin/state-machine` so the flow diagram is generated from it rather than duplicated.

---

## 4. Maker-checker

A case accepted at gate 4 routes to `awaiting_checker` when any of these is true:

- `sumInsured > thresholds.makerCheckerSumInsuredAbove` (3,000,000)
- `totalPayable > thresholds.makerCheckerPremiumAbove` (200,000)
- the underwriter amended terms during Modify
- `validation.duplicateCheck.duplicateFound` is true
- `extraction.overallConfidence < 0.80`

The workbench shows an amber **Flag** chip naming the reason, exactly as in the architecture
mockup. In the demo Piraji is the maker. The checker should be a different user: **Sushil (admin)**,
acting as the underwriter, approves in a visibly separate **Checker review** panel. If Piraji
tries to check his own decision the panel still allows it in demo mode but is labelled *"demo:
maker and checker are the same user; in production these are segregated"*. The audit records
both decisions, with the user id of whoever acted.

Claims settlement above `thresholds.claimAuthorityLimit` (250,000) goes through the same
pattern at gate 8.

The rating engine (`rating_service`) runs when the underwriter accepts, so the quote carries the
underwriter's amended terms from the start. The broker may show an **indicative estimate** to the
customer earlier; it is clearly labelled indicative, creates no quote record and is not a gate.

---

## 5. What the customer sees of all this

The customer is never shown gates they do not own. Their tracker renders a **simplified
five-step view** mapped from the full machine:

| Customer sees | Covers statuses |
|---|---|
| **Submitted** | `submitted_to_broker` |
| **Being reviewed by your broker** | `extracting`, `ocr_review`, `proposal_review`, `awaiting_customer_docs` |
| **With the insurer** | `underwriting_pool`, `underwriting_review`, `awaiting_checker`, `uw_rejected` |
| **Your quote** | `quote_review`, `awaiting_customer_quote` |
| **Issuing your policy** | `pushing_to_core`, `core_error`, `generating_policy`, `issuance_review` |
| **Payment due** | `payment_pending` |
| **Active** | `policy_active` |

Each step shows a plain-language line, a timestamp and, where the customer must act, a single
primary button. Never show the customer an internal status string, an SLA timer, a confidence
score or an underwriter's internal comment. Comments explicitly addressed to the customer
(reject reasons, information requests) **are** shown, in full.

---

## 6. SLA and escalation

- `sla.targetMinutes` comes from `config.sla`, per stage.
- The clock **pauses** while a case sits in `awaiting_customer_docs` or
  `awaiting_customer_quote` — the broker is not responsible for the customer's delay. Record
  paused intervals so turnaround reporting can show both gross and net.
- WF-12 runs every 60 s, flags cases past 80% of target as *at risk* (amber) and past target as
  *breached* (red), and notifies.
- The underwriting workbench sorts by time remaining, breaches first.

---

## 7. Audit and explainability

Every case detail page carries an **Activity** tab showing the full timeline, and an
**Audit** tab (broker only) showing the raw audit entries with before/after values and the
correlation id. For each gate decision the audit shows:

- the decision, the decider, the timestamp and the comment
- every modification made at that gate, as `field: before → after (reason)`
- the extraction confidence at the moment of the decision
- the workflow run id, linked to the workflow monitor

On the OCR review screen, every extracted value carries a **source link**: clicking it opens
the source document at the right page with the `verbatim` text highlighted. This is the single
most convincing detail in the demo — build it properly.

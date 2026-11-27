# 08 — Payments

> **As built (Indian model, 16 Nov 2026) — this supersedes the Kenyan two-leg flow described below.**
>
> ```
>          premium + GST (gross)                      broker payout (decided by APA)
> CUSTOMER ─────────────────────────► APA (insurer) ─────────────────────────────► BROKER
>  Ameya   UPI / net banking / card     ACMA Insurance    NEFT/RTGS, after receipt    Savanna Brokers
>          through APA's own link                         suggested: 15% OD + 2.5% TP (Motor), 25% (Life)
> ```
>
> - Gate 6 (underwriter issues) creates **APA's payment link** (`insurerLink`, payee APA). Gate 7 (broker) forwards it (`paymentLink`).
> - Leg 1 `customer_to_insurer`: only the customer pays; the policy goes active on receipt (Insurance Act s.64VB).
> - Leg 2 `insurer_to_broker`: the underwriter sets the payout per policy (`POST /api/debit-notes/{id}/payout`, between ₹0 and the
>   premium excluding GST), then pays it. `commission` on the debit note is the payout (suggested until decided), `netAmount` is APA's
>   share, and `commission + netAmount == grossAmount` always holds. `brokerPayout` carries `pending → decided → paid`.
> - Screens: customer *Payments* (pay APA), broker *Payments → Customer premiums / Payouts from APA*, underwriter *Premiums & payouts*.
> - The old `broker_to_insurer` leg and `confirm-receipt` endpoint are gone. Money is in rupees (`app/money.py`).

## 1. The two legs (original Kenyan design, kept for reference)

Money moves twice for every policy, and the demo must make both visible.

```
         premium (gross)                    net premium
CUSTOMER ──────────────────► BROKER ──────────────────────► APA (insurer)
 Ameya      KES 58,078      Savanna Brokers   KES 52,303      APAG
                             keeps commission
                             KES 5,775 (10%)
```

| | Leg 1 | Leg 2 |
|---|---|---|
| `leg` | `customer_to_broker` | `broker_to_insurer` |
| Payer | Customer | Broker organisation |
| Payee | Broker organisation | ACMA Insurance General |
| Amount | `debitNote.grossAmount` | `debitNote.netAmount` (gross − commission) |
| Triggered from | Customer portal → Payments, or the Pay now action card | Broker portal → Payments → *Settle with APA* |
| Effect on the policy | `pending_payment` → `active`; documents released | Debit note `part_settled` → `settled` |
| Gate | Preceded by gate 7 (broker approves sending the link) | None — it is the broker's own obligation. The **underwriter confirms receipt** (Broker settlements), which settles the debit note |

The debit note is issued by the **insurer** (the underwriter, at gate 6) to the broker; its gross
amount, commission and net amount come from the issued policy, so the broker never invents the premium.

A third payment type exists for **claim settlements** (approved by the underwriter at gate 8), which flow outward:
`insurer → broker → customer`. In the demo this is a single `claim_settlement` payment with a
payment advice shown to the customer; build it with the same modal in a read-only
"payment issued" variant.

Invariant, enforced in `payment_service` and covered by a test:
`commission + netAmount == grossAmount` for every debit note.

---

## 2. The payment modal

One component, `components/payment/PaymentModal.tsx`, used by both portals and both legs. It
has four stages and never navigates away from the page.

### Stage 1 — Details

```
┌──────────────────────────────────────────────────────────┐
│  Pay premium                                        ✕    │
├──────────────────────────────────────────────────────────┤
│  Payable to                                              │
│  Savanna Brokers Ltd                                     │
│                                                          │
│  Debit note      DN-26-10932                             │
│  Policy          P/MP/26/00418 · KDJ 483S                │
│  Period          20 Nov 2026 – 19 Nov 2027               │
│  Due             27 Nov 2026                             │
│  ──────────────────────────────────────────────────────  │
│  Basic premium                            KES  50,000    │
│  Extras (3)                               KES   7,750    │
│  Training Levy                            KES     144    │
│  PCF Levy                                 KES     144    │
│  Stamp Duty                               KES      40    │
│  ──────────────────────────────────────────────────────  │
│  Total                                    KES  58,078    │
│                                                          │
│  Pay with                                                │
│  ◉  M-PESA          0711 ••• 982            [ change ]   │
│  ○  Bank transfer   reference generated                  │
│  ○  Card            secure hosted page                   │
│                                                          │
│                    [ Cancel ]  [ Pay KES 58,078 ]        │
└──────────────────────────────────────────────────────────┘
```

- The amount in the button, always. Never a bare "Pay".
- Method selection animates: the chosen row gets an orange border and its detail panel
  expands (M-PESA → phone number; bank → the generated reference with a copy button;
  card → a note that details are entered on the gateway's page and never stored here).
- For the broker→insurer leg the header reads **Settle with ACMA Insurance General**, the
  breakdown shows *Gross collected / less commission / Net payable*, and the payee is APA.

### Stage 2 — Processing

The modal body is replaced — same size, no jump — by a live animation driven by the WF-08
SSE stream. Do not fake this with a timer; the backend emits real steps.

```
            ◜◝
          (  ⟳  )         ← orange conic-gradient ring, 1.1s rotation
            ◟◞

      Sending request to M-PESA…

   ● Payment initiated
   ● Awaiting confirmation
   ○ Confirming with gateway
   ○ Updating your policy
```

- A central ring with an orange rotating conic gradient and a soft pulsing glow.
- Beneath it, the current step label, crossfading as steps change.
- A compact four-item checklist, each item ticking green as its SSE step completes, with a
  200 ms stagger.
- For M-PESA, an extra realistic beat: *"Check your phone and enter your M-PESA PIN"* with a
  small phone illustration, held for a moment before confirmation.
- **Cancel is disabled** during this stage; the close button is hidden.

### Stage 3 — Success

A Google-Pay-style confirmation. This is the moment the room watches, so get the timing right.

1. The ring contracts into a filled green circle — `scale 1 → 0.85 → 1`, 320 ms, `easeOutBack`.
2. The checkmark **path draws** inside it with `stroke-dashoffset`, 260 ms, `easeOutCubic`,
   starting 120 ms after the circle settles.
3. A single soft ripple expands outward from the circle and fades, 500 ms. One ripple only.
4. The text fades up 8px: **Payment successful** in 20px semibold, then the amount in 28px.
5. The receipt block fades in 120 ms later.
6. Optional: a brief, restrained confetti burst for the customer leg only — 18 particles,
   orange and green, 700 ms, nothing cartoonish. Skip it for the broker leg.

```
                   ╭─────────╮
                   │    ✓    │          green #15803D fill, white check
                   ╰─────────╯

              Payment successful

                KES 58,078

   Receipt          RCP-77121
   Method           M-PESA · QJ73KD91LM
   Paid at          13 Nov 2026, 14:32
   Policy           P/MP/26/00418 — now Active

   [ Download receipt ]      [ Continue ]
```

- **Continue** is the primary button and closes the modal. The page behind refreshes its data,
  and the affected row or card animates its status change (a green ring pulse on the policy
  card as it flips to Active).
- Everything behind the modal has already been updated by the time Continue is pressed, so
  closing never shows stale data.

### Stage 4 — Failure

- Red circle with an `✕` drawn the same way as the tick, no shake on the modal itself.
- **Payment failed** plus the actual reason in plain language
  (*"The M-PESA request timed out. No money has left your account."*).
- Two buttons: **Try again** (returns to stage 1 with the method preselected) and
  **Use another method** (returns to stage 1 with the method cleared).
- A quiet line: *"Reference PAY-05103 — quote this if you contact your broker."*
- Trigger this path deliberately with `config.demo.injectPaymentFailure`, so the demo can show
  graceful failure on purpose.

### Accessibility and behaviour

- Focus moves into the modal on open and returns to the trigger on close.
- Esc closes in stages 1 and 3/4 only.
- `aria-live="polite"` on the status region so the stage changes are announced.
- Under `prefers-reduced-motion`, every stage still transitions but with opacity only — the
  tick appears rather than draws.
- The modal is full-screen below `sm`, as a bottom sheet with a drag handle.

---

## 3. Backend behaviour — WF-08

```
POST /api/payments/initiate
  { debitNoteId, leg, method, methodDetail, amount }
  → { paymentId: "PAY-05103", requestId: "AE-558204" }
```

Steps emitted by WF-08, in order:

| Step id | Label | Systems |
|---|---|---|
| `initiate` | Payment initiated | — |
| `gateway` | Sending request to the payment gateway | `PAYMENT_GATEWAY` |
| `confirm` | Awaiting gateway confirmation | `PAYMENT_GATEWAY` |
| `receipt` | Issuing receipt | — |
| `post_core` | Posting receipt to the APAG core | `APAG_CORE` |
| `reconcile` | Reconciling against the debit note | `APAG_CORE` |
| `update` | Updating policy and premium status | — |

On success the service, in one store transaction:
1. Sets `payment.status = "confirmed"`, assigns a receipt number and a gateway reference.
2. Updates the correct leg on the debit note; recomputes `debitNote.status`.
3. For leg 1 only: activates the policy if it was `pending_payment`, and releases the documents
   per the credit-control rule.
4. Writes reconciliation as `matched` (or `pending` for bank transfers, deliberately — it
   gives the reconciliation exception queue something true to show).
5. Writes the audit entry and fires notifications to both parties.

Idempotency: `initiate` takes an idempotency key of `{debitNoteId}:{leg}:{attempt}`. A repeat
within 10 minutes returns the existing payment rather than charging twice.

Partial payments, refunds and reversals exist as endpoints and statuses (they are
`Should`-priority in the requirements) but need no polished UI beyond a **Record adjustment**
action in the broker's Reconciliation tab.

---

## 4. Where a Pay button appears

| Location | Leg | Notes |
|---|---|---|
| Customer → Home → Action required card | 1 | The headline path |
| Customer → Payments → Due now | 1 | |
| Customer → Policy detail (if unpaid) | 1 | |
| Customer → notification action link | 1 | Deep-links and opens the modal directly |
| Broker → Dashboard → Quick actions → Pay a debit note | 2 | |
| Broker → Payments → Settle with APA | 2 | Multi-select, one payment for several notes |
| Broker → Policy detail (if the insurer leg is outstanding) | 2 | |
| Broker → Claims → approved claim → Settle | settlement | Read-only "payment issued" variant |

Every one of them opens the same `PaymentModal`. Build it once.

# 11 — Roles and Access

Four logins, four roles. This file is the source of truth for who may do what, and how the
broker and the insurer's underwriter hand work to each other.

| Login | Password | Role | Organisation | Home |
|---|---|---|---|---|
| Ameya Chauhan | `1234` | `customer` | — | `/customer` |
| Santosh Kute | `123` | `broker_admin` | Savanna Brokers Ltd | `/broker` |
| Piraji | `12` | `underwriter` | ACMA Insurance General | `/underwriter` |
| Sushil | `11` | `system_admin` | Platform | `/admin` |

## 1. Who issues the policy? The insurer.

In the Kenyan market the **insurer issues** the policy, the motor certificate and the debit note.
The broker is an intermediary: it advises, collects documents, rates against the insurer's
tariff, submits the proposal, collects premium from the customer and remits it to the insurer net
of commission. A broker cannot bind cover or issue a certificate on its own authority.

So in this build:

- **Gate 4 (underwriting)** and **gate 6 (policy issuance)** belong to the **underwriter**.
- The policy-generation pipeline (premium computed in code, Gemini drafts wording, four PDFs)
  runs when the underwriter accepts the risk, and the underwriter approves the issuance.
- **The insurer prices the risk, so the quote comes after underwriting** (flow B). The broker submits
  the reviewed proposal form and pack with no price; the underwriter reads it, presses **Generate quotes**, and approving issues the
  **final quote options** (with any amended terms already in). The broker sends them to the customer
  and the customer accepts, so the premium cannot change after acceptance. Until then the broker may
  only show a clearly-labelled indicative estimate. The **debit note**, with gross, commission and net,
  is issued by the insurer to the broker.
- The broker then performs gate 7 (send the payment link for the debit-note amount), collects from
  the customer, and pays the insurer the net.

## 2. The hand-offs

```
CUSTOMER ──documents──► BROKER ──proposal pack (no price)──► UNDERWRITER (APA)
   ▲                      │  ▲                                  │
   │ final quote (5a/5b)  │  └── decision, FINAL QUOTE ◄───────┘
   └──────────────────────┘      options, amended terms
   then policy docs and payment link, after the customer accepts;
   policy no., documents and debit note follow from the underwriter
CUSTOMER ──gross premium──► BROKER ──net premium──► UNDERWRITER confirms receipt
CUSTOMER ──claim──► BROKER ──claim file + recommendation──► UNDERWRITER approves settlement
```

| Direction | What moves | Where it happens |
|---|---|---|
| Broker → Underwriter | The **proposal pack** (no price yet): classified documents, verified extracted data (with confidence and the broker's corrections), mismatch flags, the completed proposal form, broker notes | Gate 3 → case enters `underwriting_pool` |
| Underwriter → Broker | Decision with reasons; referral questions; amended terms; the **final quote options** and premium; later the policy number, the four documents and the debit note | Gates 4 and 6; messages thread on the case |
| Broker → Customer | The insurer's final quote (5a), then the policy documents and the payment link | Gates 5a and 7 |
| Customer → Broker | Acceptance of a quote option | Gate 5b |
| Customer → Broker → Underwriter | Premium, then net premium | Payments (two legs); underwriter confirms receipt in **Broker settlements** |
| Broker → Underwriter | Claim file and recommended assessment | Claim lodging |
| Underwriter → Broker → Customer | Settlement decision and amount | Gate 8 |

The underwriter sees a case **only after** the broker has submitted it (`underwriting_pool` and
every later status). A broker's drafts, OCR review and quote preparation never leak.

## 3. Permission matrix

| Capability | Customer | Broker | Underwriter | Admin |
|---|:--:|:--:|:--:|:--:|
| Start an application, upload documents | ✔ | ✔ (on behalf) | | ✔ (as customer or broker) |
| Run extraction, gates 1–3 (intake, OCR, proposal), send the final quote (5a) | | ✔ | | ✔ |
| See the submission pack | | ✔ own org | ✔ once submitted | ✔ |
| Gate 4 underwriting and final quote, maker/checker | | | ✔ | ✔ |
| Accept the final quote (5b) | ✔ | ✔ (on behalf) | | ✔ (as customer) |
| Policy generation, gate 6 issuance, debit note | | | ✔ | ✔ |
| See a drafted policy (before it is issued) | | | ✔ | ✔ |
| See an issued policy and its four documents | ✔ own, once paid (debit note once the link is sent; no commission) | ✔ own org | ✔ | ✔ |
| Gate 7 payment link | | ✔ | | ✔ |
| Pay premium (leg 1) | ✔ | | | ✔ (as customer) |
| Pay insurer (leg 2) | | ✔ | | ✔ (as broker) |
| Confirm settlement receipt, reconciliation | | view | ✔ | ✔ |
| File a claim | ✔ | ✔ (on behalf) | | ✔ |
| Gate 8 claim approval | | recommend | ✔ | ✔ |
| Reset demo, users, audit trail, workflow monitor, all organisations | | reset only | | ✔ |

Scoping is enforced in the backend (`app/services/scope.py`, `case_service.assert_can_see`),
not only by hiding menu items.

## 4. The admin's "acting as"

Sushil is for demonstrating the whole journey from one login: buy a policy, process it, underwrite
and issue it, pay both legs, file and settle a claim.

- The header shows an **Acting as** pill: `Admin · Customer · Broker · Underwriter`.
- The frontend sends `X-Acting-As: <persona>` on every request (`lib/api.ts`). The backend honours
  it **only for a user holding `system_admin`** (`auth_service.effective_user`); for everyone else
  the header is ignored.
- Acting as *customer* is scoped to the demo customer (`CUS-1001`, Ameya's records); *broker* to
  Savanna Brokers; *underwriter* to the insurer's view; *admin* sees every record in every
  organisation.
- Notifications and messages follow the persona: acting as the broker shows Santosh's inbox.
- **Audit**: every entry carries Sushil's own user id and the persona as the actor role, so the
  trail shows who really acted.
- The admin may open any portal's pages; the customer area additionally requires the Customer
  persona because it is scoped to one customer.

## 5. Implementation map

| Concern | File |
|---|---|
| Users, roles, personas | `backend/app/store/seed.py` (`USERS`, `INSURER`), `backend/data/users.json` |
| Effective user, `X-Acting-As` | `backend/app/services/auth_service.py` |
| Visibility rules | `backend/app/services/scope.py`, `case_service.assert_can_see` |
| Gate actors | `backend/app/services/case_state.py` (`issuance_review` actor is `underwriter`) |
| Portals and nav | `frontend/src/router.tsx`, `components/shell/nav.ts` |
| Acting-as switch | `components/shell/ContextSwitch.tsx`, `store/auth.ts` |
| Tests | `backend/tests/test_roles.py` |

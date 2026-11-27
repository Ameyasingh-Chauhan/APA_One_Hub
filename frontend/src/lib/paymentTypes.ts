/** Payments and debit notes as the API returns them (docs/08). A customer's view never carries the broker payout.
 *
 *  The Indian flow: the customer pays the premium (with GST) to APA directly through APA's payment link, which the broker
 *  forwards (leg customer_to_insurer). APA then decides the broker's payout on that premium and pays it (leg insurer_to_broker). */
import type { Breakdown } from './quoteTypes';
import type { StepDef } from './caseTypes';

export type Leg = 'customer_to_insurer' | 'insurer_to_broker';
export type Method = 'upi' | 'net_banking' | 'card' | 'bank_transfer' | 'manual';

export interface LegState {
  status: 'pending' | 'paid';
  paymentId: string | null;
  paidAt: string | null;
  receiptNo?: string | null;
  payee?: string;
}

/** The broker's payout on one policy: suggested by the rule book, decided and paid by APA. */
export interface BrokerPayout {
  status: 'pending' | 'decided' | 'paid';
  suggested: number;
  amount: number | null;
  /** what will be (or was) paid: the decided amount, else the suggested one */
  effective?: number;
  decidedBy: string | null;
  decidedAt: string | null;
  note: string | null;
  paymentId: string | null;
  paidAt: string | null;
  dueDate: string | null;
  receiptNo?: string | null;
}

export interface DebitNoteView {
  id: string;
  policyId: string;
  caseId?: string | null;
  status: string;
  issuedAt: string | null;
  dueDate: string;
  grossAmount: number;
  premiumExGst?: number | null;
  gst?: number | null;
  payee?: string;
  narration: string | null;
  customerLeg: LegState;
  paymentLink: { sentAt: string; amount: number; dueDate: string; message: string | null; payee?: string } | null;
  product: 'MOTOR' | 'LIFE' | string | null;
  subject: string | null;
  customerName: string | null;
  customerPhone: string | null;
  brokerName: string | null;
  periodFrom: string | null;
  periodTo: string | null;
  policyStatus: string | null;
  inFlightPaymentId: string | null;
  ageDays: number | null;
  breakdown: Partial<Breakdown> | null;
  // broker / insurer only
  commission?: number;
  netAmount?: number;
  brokerPayout?: BrokerPayout;
  insurerLink?: { createdAt: string; payee: string; amount: number } | null;
  commissionRate?: number;
  commissionBasis?: { text: string; ruleId: string } | null;
}

export interface PaymentView {
  id: string;
  leg: Leg | 'adjustment' | 'claim_settlement';
  policyId: string | null;
  debitNoteIds: string[];
  payerLabel: string;
  payeeLabel: string;
  amount: number;
  method: Method;
  methodLabel: string;
  methodDetail: { vpa?: string; reference?: string; bank?: string; brand?: string; last4?: string } | null;
  status: 'initiated' | 'processing' | 'confirmed' | 'failed';
  gatewayRef: string | null;
  receiptNo: string | null;
  initiatedAt: string;
  confirmedAt: string | null;
  reconciliation: { status: string; matchedAt: string | null; exceptionReason: string | null; resolution?: string } | null;
  failureReason: string | null;
  requestId: string | null;
  hasReceipt: boolean;
  subject: string | null;
  policyStatus: string | null;
  kind?: string | null;
  note?: string | null;
  payouts?: { debitNoteId: string; policyId: string; amount: number }[] | null;
}

export interface InitiateResult {
  paymentId: string;
  requestId: string | null;
  existing: boolean;
  status: string;
  steps: StepDef[];
}

/** WF-08's `complete` result. */
export interface PaymentResult {
  paymentId: string;
  receiptNo: string;
  gatewayRef: string;
  amount: number;
  method: Method;
  methodLabel: string;
  paidAt: string;
  leg: Leg;
  policyId: string;
  activated: string[];
  debitNoteIds: string[];
  reconciliation: string;
}

export interface Reconciliation {
  counts: { matched: number; pending: number; exception: number; failed: number };
  unmatched: PaymentView[];
  failed: PaymentView[];
  trend: { date: string; matched: number; pending: number }[];
}

export const LEG_LABEL: Record<string, string> = {
  customer_to_insurer: 'Customer → APA',
  insurer_to_broker: 'APA → broker (payout)',
  adjustment: 'Adjustment',
  claim_settlement: 'Claim settlement',
};

/** The amount APA will pay (or paid) the broker on a note. */
export const payoutOf = (n: Pick<DebitNoteView, 'brokerPayout' | 'commission'>): number =>
  n.brokerPayout?.effective ?? n.brokerPayout?.amount ?? n.commission ?? 0;

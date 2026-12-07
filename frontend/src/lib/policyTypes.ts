import type { Breakdown } from './quoteTypes';

export interface PolicyDocLink {
  kind: 'schedule' | 'policy' | 'certificate' | 'debit_note' | 'proposal';
  label: string;
  url: string;
  generatedAt: string | null;
}

export interface PaymentLink {
  token: string;
  url: string;
  sentAt: string;
  sentBy: string;
  amount: number;
  dueDate: string;
  message: string | null;
}

export interface DebitNoteView {
  id: string;
  status: string;
  dueDate: string;
  narration: string;
  grossAmount: number;
  paymentLink: PaymentLink | null;
  customerLeg: { status: string; paymentId: string | null; paidAt: string | null };
  payee?: string;
  /** staff only: the broker payout (suggested, then decided and paid by APA) and what APA keeps */
  commission?: number;
  netAmount?: number;
  brokerPayout?: { status: 'pending' | 'decided' | 'paid'; suggested: number; amount: number | null; paidAt: string | null; dueDate: string | null } | null;
  insurerLink?: { createdAt: string; payee: string; amount: number } | null;
}

export interface WordingClause {
  key: string;
  title: string;
  body: string;
  ruleIds: string[];
  triggeredBy: string;
}

export interface Wording {
  preamble: string;
  coverDescription: string;
  clauses: WordingClause[];
  conditionsPrecedent: string[];
  generalExceptions: string[];
  claimsProcedure: string;
  statutoryNotice: string;
  intermediaryNotice: string;
  omittedForLackOfRule?: string[];
}

export interface WordingStep {
  step: number;
  claim: string;
  ruleIds: string[];
  working: string;
  confidence: number;
}

export interface PolicyView {
  id: string;
  caseId: string | null;
  customerId: string;
  product: 'MOTOR_PRIVATE' | 'LIFE';
  status: string;
  coverType: string | null;
  optionName: string | null;
  periodFrom: string;
  periodTo: string;
  sumInsured: number;
  grossPremium: number;
  subject: string | null;
  vehicle: Record<string, unknown> | null;
  life: Record<string, unknown> | null;
  limits: Record<string, number>;
  excesses: Record<string, unknown>;
  extrasLabels: string[];
  issuedAt: string | null;
  draftedAt: string | null;
  debitNoteId: string | null;
  dmvicRef: string | null;
  documents: PolicyDocLink[];
  debitNote?: DebitNoteView;
  commission?: number;
  netToInsurer?: number;
  breakdown?: Breakdown;
  // the insurer's view of a draft
  wording?: Wording;
  certificateWording?: Record<string, string | null>;
  filled?: Wording;
  tokens?: Record<string, string>;
  wordingSource?: string;
  wordingNote?: string | null;
  rationale?: WordingStep[];
  rationaleStatus?: string;
  omitted?: string[];
  version?: number;
}

export interface PolicyRow {
  id: string;
  product: 'MOTOR_PRIVATE' | 'LIFE';
  customerName: string;
  subject: string;
  coverType: string | null;
  status: string;
  periodFrom: string;
  periodTo: string;
  sumInsured: number;
  grossPremium: number;
  caseId?: string | null;
  debitNoteId: string | null;
  debitNoteStatus: string | null;
  hasDocuments: boolean;
  issuedAt?: string | null;
}

export const POLICY_STATUS: Record<string, { label: string; tone: 'ok' | 'warn' | 'danger' | 'info' | 'neutral' }> = {
  pending_issue: { label: 'Being issued', tone: 'info' },
  pending_payment: { label: 'Awaiting payment', tone: 'warn' },
  active: { label: 'Active', tone: 'ok' },
  lapsed: { label: 'Lapsed', tone: 'danger' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
  expired: { label: 'Expired', tone: 'neutral' },
};

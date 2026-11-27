/** One status → tone map, so a status always looks the same everywhere (docs/02 §4). */

export type Tone = 'ok' | 'danger' | 'warn' | 'info' | 'neutral' | 'primary';

const TONES: Record<string, Tone> = {
  // case
  draft: 'neutral',
  submitted_to_broker: 'primary',
  extracting: 'info',
  ocr_review: 'warn',
  awaiting_customer_docs: 'warn',
  quote_review: 'info',
  awaiting_customer_quote: 'warn',
  proposal_review: 'info',
  underwriting_pool: 'info',
  underwriting_review: 'info',
  awaiting_checker: 'warn',
  pushing_to_core: 'info',
  core_error: 'danger',
  generating_policy: 'info',
  issuance_review: 'info',
  payment_pending: 'warn',
  policy_active: 'ok',
  withdrawn: 'neutral',
  uw_rejected: 'danger',
  expired: 'neutral',
  // policy
  pending_payment: 'warn',
  active: 'ok',
  lapsed: 'danger',
  cancelled: 'neutral',
  // claim
  intimated: 'primary',
  registered: 'info',
  awaiting_documents: 'warn',
  under_assessment: 'info',
  lodged: 'info',
  approved: 'ok',
  repudiated: 'danger',
  settled: 'ok',
  // payment / debit note
  initiated: 'info',
  processing: 'info',
  confirmed: 'ok',
  failed: 'danger',
  reversed: 'neutral',
  outstanding: 'warn',
  part_settled: 'info',
  awaiting_payment: 'warn',
  issued: 'info',
  remitted: 'info',
  exception: 'danger',
  duplicate: 'neutral',
  not_applicable: 'neutral',
  overdue: 'danger',
  matched: 'ok',
  pending: 'warn',
  // quote
  sent_to_customer: 'warn',
  customer_approved: 'ok',
  customer_rejected: 'danger',
  broker_approved: 'info',
  // ticket
  open: 'primary',
  in_progress: 'info',
  awaiting_requester: 'warn',
  resolved: 'ok',
  closed: 'neutral',
  reopened: 'warn',
  // workflow
  queued: 'neutral',
  running: 'info',
  completed: 'ok',
};

const LABELS: Record<string, string> = {
  submitted_to_broker: 'Submitted',
  ocr_review: 'OCR review',
  awaiting_customer_docs: 'Awaiting documents',
  quote_review: 'Final quote review',
  awaiting_customer_quote: 'Awaiting customer',
  underwriting_pool: 'Underwriting pool',
  underwriting_review: 'In underwriting',
  awaiting_checker: 'Awaiting checker',
  pushing_to_core: 'Pushing to core',
  core_error: 'Core error',
  issuance_review: 'Issuance review',
  payment_pending: 'Payment pending',
  policy_active: 'Policy active',
  uw_rejected: 'Declined',
  part_settled: 'Paid to APA · payout due',
  awaiting_payment: 'Awaiting payment',
  remitted: 'Remitted',
  decided: 'Payout set',
  not_applicable: 'n/a',
  awaiting_documents: 'Awaiting documents',
  under_assessment: 'Under assessment',
  lodged: 'With APA',
  pending_payment: 'Pending payment',
  sent_to_customer: 'Sent to customer',
};

export function statusToTone(status: string | null | undefined): Tone {
  return (status && TONES[status]) || 'neutral';
}

export function statusLabel(status: string | null | undefined): string {
  if (!status) return '—';
  if (LABELS[status]) return LABELS[status] as string;
  const t = status.replace(/_/g, ' ');
  return t.charAt(0).toUpperCase() + t.slice(1);
}

/** Tailwind classes per tone: soft tint fill + tone text + tone dot. */
export const TONE_CLASSES: Record<Tone, { pill: string; dot: string; text: string; ring: string }> = {
  ok: { pill: 'bg-ok-soft text-ok', dot: 'bg-ok', text: 'text-ok', ring: 'ring-ok' },
  danger: { pill: 'bg-danger-soft text-danger', dot: 'bg-danger', text: 'text-danger', ring: 'ring-danger' },
  warn: { pill: 'bg-warn-soft text-warn', dot: 'bg-warn', text: 'text-warn', ring: 'ring-warn' },
  info: { pill: 'bg-info-soft text-info', dot: 'bg-info', text: 'text-info', ring: 'ring-info' },
  neutral: { pill: 'bg-neutral-soft text-fg-muted', dot: 'bg-fg-subtle', text: 'text-fg-muted', ring: 'ring-border-strong' },
  primary: { pill: 'bg-primary-soft text-primary-text', dot: 'bg-primary', text: 'text-primary-text', ring: 'ring-primary' },
};

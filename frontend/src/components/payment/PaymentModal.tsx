/** The one payment modal (docs/08 §2), used by both portals and both legs: Details → Processing (driven by WF-08's server-sent
 *  events, never a timer) → Success (the drawn tick) or Failure. It never navigates away. Everything behind it is already updated
 *  by the time Success shows, so `onPaid` fires then (the page refreshes behind the modal) and Continue only closes. */
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { Building2, Check, Copy, CreditCard, Download, Landmark, Lock, Smartphone, Wallet } from 'lucide-react';
import { Button, Modal } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDate, formatDateTime, formatINR } from '@/lib/format';
import { EASE, prefersReducedMotion } from '@/lib/motion';
import { payoutOf, type DebitNoteView, type InitiateResult, type Leg, type Method, type PaymentResult } from '@/lib/paymentTypes';
import { downloadReceipt } from '@/lib/receipt';
import { useWorkflowRun } from '@/lib/workflow';
import type { StepDef } from '@/lib/caseTypes';
import { toast } from '@/store/toast';
import { Confetti, ProcessingRing, ResultMark } from './PaymentMarks';

export interface PaymentModalProps {
  open: boolean;
  onClose: () => void;
  leg: Leg;
  notes: DebitNoteView[];
  /** Who receives the money: APA for the premium (leg 1), the broker for its payout (leg 2). */
  payeeLabel: string;
  /** Recording a cheque or demand draft (kept for completeness; the premium is normally paid online). */
  manual?: boolean;
  /** The customer's UPI ID, pre-filled when known. */
  defaultPhone?: string | null;
  onPaid?: (result: PaymentResult) => void;
  /** The read-only "payment issued" variant: the broker pays an approved claim settlement to the policyholder (docs/08 §1). */
  claimSettlement?: ClaimSettlementTarget;
}

export interface ClaimSettlementTarget {
  claimId: string;
  policyId: string;
  assessed: number;
  excess: number;
  salvage: number;
  net: number;
  customerName: string;
}

type Stage = 'details' | 'processing' | 'success' | 'failure';

const METHODS: { id: Method; label: string; hint: string; Icon: typeof Smartphone }[] = [
  { id: 'upi', label: 'UPI', hint: 'Approve in your UPI app (GPay, PhonePe, Paytm, BHIM)', Icon: Smartphone },
  { id: 'net_banking', label: 'Net banking', hint: 'Pay on your bank’s own page', Icon: Landmark },
  { id: 'card', label: 'Card', hint: 'Debit or credit card, on the secure gateway page', Icon: CreditCard },
  { id: 'bank_transfer', label: 'Bank transfer (NEFT/RTGS)', hint: 'Reference generated', Icon: Building2 },
];
/** Which methods each payment offers: the customer pays APA online; APA pays a payout or a claim by transfer (or UPI for a claim). */
const METHODS_FOR = (leg: ModalLeg): Method[] => (leg === 'customer_to_insurer' ? ['upi', 'net_banking', 'card'] : leg === 'insurer_to_broker' ? ['bank_transfer'] : ['bank_transfer', 'upi']);

/** The modal's four-item checklist, each item ticking as its WF-08 steps complete. */
type ModalLeg = Leg | 'claim_settlement';

const CHECKLIST: { label: (leg: ModalLeg) => string; steps: string[] }[] = [
  { label: () => 'Payment initiated', steps: ['initiate'] },
  { label: () => 'Awaiting confirmation', steps: ['gateway'] },
  { label: () => 'Confirming with gateway', steps: ['confirm'] },
  { label: (leg) => (leg === 'customer_to_insurer' ? 'Updating your policy' : leg === 'claim_settlement' ? 'Closing the claim' : 'Recording the broker’s payout'), steps: ['receipt', 'post_core', 'reconcile', 'update'] },
];

const fade = { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 }, transition: { duration: 0.18, ease: EASE.out } };

export function PaymentModal(props: PaymentModalProps) {
  // A fresh instance per opening, so no stage leaks from one payment into the next.
  const [key, setKey] = useState(0);
  const wasOpen = useRef(false);
  useEffect(() => {
    if (props.open && !wasOpen.current) setKey((k) => k + 1);
    wasOpen.current = props.open;
  }, [props.open]);
  return <PaymentModalInner key={key} {...props} />;
}

function PaymentModalInner({ open, onClose, leg, notes, payeeLabel, manual = false, defaultPhone, onPaid, claimSettlement: cs }: PaymentModalProps) {
  const insurer = leg === 'insurer_to_broker';
  const noteAmount = useMemo(() => notes.reduce((s, n) => s + (insurer ? payoutOf(n) : n.grossAmount), 0), [notes, insurer]);
  const amount = cs ? cs.net : noteAmount;
  const [stage, setStage] = useState<Stage>('details');
  const [method, setMethod] = useState<Method | null>(manual ? 'manual' : cs || insurer ? 'bank_transfer' : 'upi');
  const [phone, setPhone] = useState(defaultPhone ?? '');
  const [manualRef, setManualRef] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [run, setRun] = useState<{ requestId: string | null; paymentId: string; steps: StepDef[] } | null>(null);
  const [lockHeight, setLockHeight] = useState<number | null>(null);
  const body = useRef<HTMLDivElement>(null);
  const live = useWorkflowRun(run?.requestId ?? null, run?.steps ?? []);
  const result = (live.result ?? null) as PaymentResult | null;
  const paidOnce = useRef(false);

  const bankRef = useMemo(() => (cs ? `APA-${cs.claimId}` : `${insurer ? 'NEFT-APA-PAYOUT' : 'NEFT-APA'}-${(notes[0]?.id ?? '').split('-').pop() ?? ''}`), [insurer, notes, cs]);

  // Stage changes come only from the server's terminal events.
  useEffect(() => {
    if (stage !== 'processing') return;
    if (live.status === 'completed' && result) {
      setStage('success');
      if (!paidOnce.current) {
        paidOnce.current = true;
        onPaid?.(result);
      }
    } else if (live.status === 'failed') {
      setStage('failure');
    }
  }, [live.status, result, stage, onPaid]);

  const pay = async () => {
    if (!method) return;
    setError(null);
    setBusy(true);
    try {
      const detail = method === 'upi' ? { vpa: phone.trim() } : method === 'bank_transfer' ? { reference: bankRef, bank: 'HDFC Bank' }
        : method === 'net_banking' ? { bank: 'State Bank of India' } : method === 'manual' ? { reference: manualRef, kind: 'cheque' } : {};
      const r = cs
        ? await api.post<InitiateResult>(`/claims/${encodeURIComponent(cs.claimId)}/settle`, { method, methodDetail: detail })
        : await api.post<InitiateResult>('/payments/initiate', { debitNoteIds: notes.map((n) => n.id), leg, method, methodDetail: detail, amount });
      // Hold the modal at the size it is now, so the processing body replaces it without a jump.
      setLockHeight(body.current?.offsetHeight ?? null);
      setRun({ requestId: r.requestId, paymentId: r.paymentId, steps: r.steps });
      setStage('processing');
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The payment could not be started. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const restart = (keepMethod: boolean) => {
    setRun(null);
    setLockHeight(null);
    setError(null);
    if (!keepMethod) setMethod(manual ? 'manual' : null);
    setStage('details');
  };

  const title = stage === 'details' ? (cs ? 'Issue the claim payment' : insurer ? 'Pay the broker’s payout' : manual ? 'Record a cheque or demand draft' : 'Pay your premium to ACMA Insurance')
    : stage === 'processing' ? 'Processing payment' : stage === 'success' ? (cs ? 'Payment issued' : 'Payment complete') : 'Payment not completed';
  const dismissible = stage !== 'processing' && !busy;
  const status = stage === 'processing' ? (live.steps.find((s) => s.status === 'running')?.label ?? 'Starting the payment')
    : stage === 'success' ? `Payment successful, ${formatINR(result?.amount ?? amount)}` : stage === 'failure' ? `Payment failed. ${live.error?.message ?? ''}` : '';

  const footer = stage === 'details' ? (
    <>
      <Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button>
      <Button onClick={() => void pay()} loading={busy} disabled={!method || (method === 'manual' && !manualRef.trim()) || (method === 'upi' && !cs && !phone.includes('@')) || amount <= 0}
        leftIcon={<Lock size={16} />} data-autofocus>
        {manual ? `Record ${formatINR(amount)}` : cs ? `Issue ${formatINR(amount)}` : `Pay ${formatINR(amount)}`}
      </Button>
    </>
  ) : stage === 'processing' ? (
    <Button variant="outline" disabled>Cancel</Button>
  ) : stage === 'success' ? (
    <>
      {result?.receiptNo && (
        <Button variant="outline" leftIcon={<Download size={16} />}
          onClick={() => void downloadReceipt(result.paymentId, result.receiptNo).catch((e: unknown) => toast.error('Receipt not downloaded', e instanceof Error ? e.message : 'Try again.'))}>
          Download receipt
        </Button>
      )}
      <Button onClick={onClose}>Continue</Button>
    </>
  ) : (
    <>
      <Button variant="outline" onClick={() => restart(false)}>Use another method</Button>
      <Button onClick={() => restart(true)}>Try again</Button>
    </>
  );

  return (
    <Modal open={open} onClose={onClose} title={title} dismissible={dismissible} footer={footer} size="md">
      <p className="sr-only" aria-live="polite" role="status">{status}</p>
      <div ref={body} style={{ minHeight: stage === 'details' ? undefined : lockHeight ?? 420 }} className="relative flex flex-col">
        <AnimatePresence mode="wait" initial={false}>
          {stage === 'details' && (
            <motion.div key="details" {...fade}>
              {cs ? <ClaimAdvice cs={cs} payeeLabel={payeeLabel} /> : <Details notes={notes} insurer={insurer} manual={manual} payeeLabel={payeeLabel} amount={amount} />}
              {manual ? (
                <label className="mt-5 block text-small">
                  <span className="mb-1 block font-medium text-fg">Receipt or cheque reference</span>
                  <input value={manualRef} onChange={(e) => setManualRef(e.target.value)} placeholder="e.g. CHQ 004512"
                    className="h-11 w-full rounded-input border border-border-strong bg-surface px-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring" />
                  <span className="mt-1 block text-caption text-fg-subtle">Recorded against the debit note and printed on the receipt.</span>
                </label>
              ) : (
                <MethodPicker method={method} onChange={setMethod} phone={phone} onPhone={setPhone} bankRef={bankRef} insurer={insurer} allowed={METHODS_FOR(cs ? 'claim_settlement' : leg)} payout={!!cs || insurer} />
              )}
              {error && <p role="alert" className="mt-4 rounded-input bg-danger-soft px-3 py-2 text-small text-danger">{error}</p>}
            </motion.div>
          )}
          {stage === 'processing' && (
            <motion.div key="processing" {...fade} className="flex flex-1 flex-col items-center justify-center py-4 text-center">
              <Processing leg={cs ? 'claim_settlement' : leg} live={live} method={method} phone={phone} />
            </motion.div>
          )}
          {stage === 'success' && result && (
            <motion.div key="success" {...fade} className="relative flex flex-1 flex-col items-center justify-center py-4 text-center">
              <Success result={result} leg={cs ? 'claim_settlement' : leg} />
            </motion.div>
          )}
          {stage === 'failure' && (
            <motion.div key="failure" {...fade} className="flex flex-1 flex-col items-center justify-center py-4 text-center">
              <Failure message={live.error?.message ?? 'The payment did not go through. No money has been taken.'} paymentId={run?.paymentId ?? null} />
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </Modal>
  );
}

// ---------------------------------------------------------------------------------------------------------------------
// Stage 1: details
// ---------------------------------------------------------------------------------------------------------------------

function Row({ label, value, strong, muted }: { label: string; value: string; strong?: boolean; muted?: boolean }) {
  return (
    <div className={cn('flex items-baseline justify-between gap-4 py-1', strong && 'pt-2 text-body font-semibold text-fg', muted && 'text-fg-muted')}>
      <span className={strong ? '' : 'text-small text-fg-muted'}>{label}</span>
      <span className={cn('tabular whitespace-nowrap', strong ? 'text-h3' : 'text-small text-fg')}>{value}</span>
    </div>
  );
}

function Details({ notes, insurer, manual, payeeLabel, amount }: { notes: DebitNoteView[]; insurer: boolean; manual: boolean; payeeLabel: string; amount: number }) {
  const n = notes[0];
  if (!n) return null;
  return (
    <div>
      <p className="text-caption font-semibold uppercase tracking-wide text-fg-subtle">{manual ? 'Received on behalf of' : 'Payable to'}</p>
      <p className="mt-0.5 flex items-center gap-2 text-h3 font-semibold text-fg"><Building2 size={18} className="text-fg-subtle" aria-hidden="true" />{payeeLabel}</p>

      {insurer ? (
        <div className="mt-4">
          <p className="text-small text-fg-muted">Payout on {notes.length} polic{notes.length === 1 ? 'y' : 'ies'} whose premium APA has received</p>
          <ul className="mt-1 max-h-32 divide-y divide-border overflow-y-auto rounded-input border border-border">
            {notes.map((x) => (
              <li key={x.id} className="flex items-center justify-between gap-3 px-3 py-2 text-small">
                <span className="min-w-0 truncate"><span className="font-mono text-fg">{x.policyId}</span> <span className="text-fg-subtle">· {x.customerName ?? x.subject}</span></span>
                <span className="tabular shrink-0 text-fg">{formatINR(payoutOf(x))}</span>
              </li>
            ))}
          </ul>
          <div className="mt-3 border-t border-border pt-2">
            <Row label="Premium received by APA" value={formatINR(notes.reduce((s, x) => s + x.grossAmount, 0))} />
            <div className="mt-1 border-t border-border"><Row label="Payout to the broker" value={formatINR(amount)} strong /></div>
          </div>
        </div>
      ) : (
        <div className="mt-4">
          <dl className="grid grid-cols-[auto,1fr] gap-x-6 gap-y-1 text-small">
            <dt className="text-fg-subtle">{manual ? 'Debit note' : 'Premium invoice'}</dt><dd className="font-mono text-fg">{n.id}</dd>
            <dt className="text-fg-subtle">Policy</dt><dd className="text-fg">{n.policyId}{n.subject ? ` · ${n.subject}` : ''}</dd>
            {n.periodFrom && <><dt className="text-fg-subtle">Period</dt><dd className="text-fg">{formatDate(n.periodFrom)} – {formatDate(n.periodTo)}</dd></>}
            <dt className="text-fg-subtle">Due</dt><dd className={cn(n.status === 'overdue' ? 'font-semibold text-danger' : 'text-fg')}>{formatDate(n.paymentLink?.dueDate ?? n.dueDate)}</dd>
          </dl>
          <Breakdown note={n} amount={amount} />
          {!manual && <p className="mt-2 flex items-start gap-1.5 text-caption text-fg-subtle"><Lock size={12} className="mt-0.5 shrink-0" aria-hidden="true" />
            You pay ACMA Insurance directly through its payment gateway. Your broker never holds your money (Insurance Act, section 64VB).</p>}
        </div>
      )}
    </div>
  );
}

function Breakdown({ note, amount }: { note: DebitNoteView; amount: number }) {
  const b = note.breakdown;
  if (!b || b.basicPremium === undefined) return <div className="mt-3 border-t border-border pt-2"><Row label="Total" value={formatINR(amount)} strong /></div>;
  const motor = b.idv !== undefined;
  const loadings = (b.loadings ?? []).reduce((s, l) => s + l.amount, 0);
  const addons = (b.extras ?? []).filter((e) => e.kind !== 'liability');
  const liability = (b.extras ?? []).filter((e) => e.kind === 'liability');
  return (
    <div className="mt-3 border-t border-border pt-2">
      {(!motor || b.basicPremium > 0) && <Row label={motor ? 'Own damage premium' : 'Basic premium'} value={formatINR(b.basicPremium)} />}
      {loadings !== 0 && <Row label={loadings < 0 ? 'Discounts' : `Loadings (${b.loadings?.length ?? 0})`} value={formatINR(loadings)} />}
      {b.ncd && b.ncd.amount > 0 && <Row label={motor ? 'No Claim Bonus' : 'No-claim discount'} value={`− ${formatINR(b.ncd.amount)}`} />}
      {addons.length > 0 && <Row label={`${motor ? 'Add-ons' : 'Riders'} (${addons.length})`} value={formatINR(addons.reduce((s, e) => s + e.amount, 0))} />}
      {liability.map((e) => <Row key={e.key} label={e.label} value={formatINR(e.amount)} />)}
      {b.subtotal !== undefined && <Row label="Net premium" value={formatINR(b.subtotal)} />}
      {(b.levies ?? []).map((l) => <Row key={l.key} label={l.label} value={formatINR(l.amount)} />)}
      <div className="mt-1 border-t border-border"><Row label="Total" value={formatINR(amount)} strong /></div>
    </div>
  );
}

function ClaimAdvice({ cs, payeeLabel }: { cs: ClaimSettlementTarget; payeeLabel: string }) {
  return (
    <div>
      <p className="text-caption font-semibold uppercase tracking-wide text-fg-subtle">Payable to the policyholder</p>
      <p className="mt-0.5 flex items-center gap-2 text-h3 font-semibold text-fg"><Building2 size={18} className="text-fg-subtle" aria-hidden="true" />{payeeLabel}</p>
      <dl className="mt-4 grid grid-cols-[auto,1fr] gap-x-6 gap-y-1 text-small">
        <dt className="text-fg-subtle">Claim</dt><dd className="font-mono text-fg">{cs.claimId}</dd>
        <dt className="text-fg-subtle">Policy</dt><dd className="text-fg">{cs.policyId}</dd>
        <dt className="text-fg-subtle">Approved by</dt><dd className="text-fg">ACMA Insurance, paid through Savanna Brokers Ltd</dd>
      </dl>
      <div className="mt-3 border-t border-border pt-2">
        <Row label="Assessed loss" value={formatINR(cs.assessed)} />
        <Row label="Less depreciation and deductible" value={`− ${formatINR(cs.excess)}`} />
        {cs.salvage > 0 && <Row label="Less salvage retained" value={`− ${formatINR(cs.salvage)}`} />}
        <div className="mt-1 border-t border-border"><Row label="Net settlement" value={formatINR(cs.net)} strong /></div>
      </div>
      <p className="mt-2 text-caption text-fg-subtle">The approved figure is fixed and cannot be changed here (MP-CLM-02).</p>
    </div>
  );
}

function MethodPicker({ method, onChange, phone, onPhone, bankRef, insurer, allowed, payout = false }: {
  method: Method | null; onChange: (m: Method) => void; phone: string; onPhone: (v: string) => void; bankRef: string; insurer: boolean;
  /** the methods this payment offers */
  allowed: Method[];
  /** money going out (a payout or a claim) */
  payout?: boolean;
}) {
  const name = useId();
  const [copied, setCopied] = useState(false);
  return (
    <fieldset className="mt-5">
      <legend className="mb-2 text-small font-semibold text-fg">{payout ? 'Pay out by' : 'Pay with'}</legend>
      <div className="space-y-2">
        {METHODS.filter((m) => allowed.includes(m.id)).map(({ id, label, hint, Icon }) => {
          const on = method === id;
          return (
            <div key={id} className={cn('rounded-card border-2 transition-colors duration-150', on ? 'border-primary bg-primary-soft' : 'border-border hover:border-border-strong')}>
              <label className="flex min-h-[52px] cursor-pointer items-center gap-3 px-3 py-2">
                <input type="radio" name={name} value={id} checked={on} onChange={() => onChange(id)} className="h-4 w-4 accent-[var(--primary)]" />
                <Icon size={18} className={on ? 'text-primary-text' : 'text-fg-subtle'} aria-hidden="true" />
                <span className="flex-1">
                  <span className="block text-body font-medium text-fg">{label}</span>
                  <span className="block text-caption text-fg-subtle">
                    {id === 'upi' && phone ? phone : id === 'bank_transfer' ? `Reference ${bankRef}` : hint}
                  </span>
                </span>
              </label>
              <AnimatePresence initial={false}>
                {on && (
                  <motion.div initial={{ opacity: 0, transform: 'translateY(-4px)' }} animate={{ opacity: 1, transform: 'translateY(0px)' }}
                    exit={{ opacity: 0, transition: { duration: 0.1 } }} transition={{ duration: 0.18, ease: EASE.out }} className="px-3 pb-3 pl-10">
                    {id === 'upi' && (
                      <label className="block text-small">
                        <span className="mb-1 block text-fg-muted">{payout ? 'Policyholder’s UPI ID' : 'Your UPI ID'}</span>
                        <input value={phone} onChange={(e) => onPhone(e.target.value)} inputMode="email" autoComplete="off" placeholder="name@okhdfcbank"
                          className="h-11 w-full max-w-xs rounded-input border border-border-strong bg-surface px-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring" />
                        <span className="mt-1 block text-caption text-fg-subtle">{payout ? 'The money is sent to this UPI ID.' : 'A collect request from ACMA Insurance goes to your UPI app. Approve it with your UPI PIN.'}</span>
                      </label>
                    )}
                    {id === 'net_banking' && (
                      <p className="flex items-start gap-2 text-small text-fg-muted"><Lock size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
                        You are taken to your bank’s secure page to approve the payment to ACMA Insurance.</p>
                    )}
                    {id === 'bank_transfer' && (
                      <div className="text-small">
                        <p className="text-fg-muted">{insurer ? 'APA pays the broker’s registered account. Transfer reference:' : 'Quote this reference on the transfer:'}</p>
                        <div className="mt-1 flex items-center gap-2">
                          <code className="rounded-input bg-surface px-2 py-1 font-mono text-fg">{bankRef}</code>
                          <button type="button" aria-label="Copy the reference"
                            onClick={() => { void navigator.clipboard?.writeText(bankRef).then(() => { setCopied(true); window.setTimeout(() => setCopied(false), 1400); }); }}
                            className="grid h-11 w-11 place-items-center rounded-input text-fg-subtle hover:bg-surface-2 hover:text-fg focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
                            {copied ? <Check size={16} className="text-ok" /> : <Copy size={16} />}
                          </button>
                        </div>
                        <p className="mt-1 text-caption text-fg-subtle">Bank transfers are matched when the statement arrives, so reconciliation shows them as pending first.</p>
                      </div>
                    )}
                    {id === 'card' && (
                      <p className="flex items-start gap-2 text-small text-fg-muted"><Lock size={14} className="mt-0.5 shrink-0" aria-hidden="true" />
                        Card details are entered on APA’s secure gateway page (with your bank’s OTP) and are never stored by ACMA One Hub.</p>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          );
        })}
      </div>
    </fieldset>
  );
}

// ---------------------------------------------------------------------------------------------------------------------
// Stage 2: processing
// ---------------------------------------------------------------------------------------------------------------------

function Processing({ leg, live, method, phone }: { leg: ModalLeg; live: ReturnType<typeof useWorkflowRun>; method: Method | null; phone: string }) {
  const running = live.steps.find((s) => s.status === 'running');
  const pin = live.items.upi_approve?.status === 'waiting' && method === 'upi';
  const label = pin ? 'Open your UPI app and approve the request with your UPI PIN' : running?.detail && running.id === 'confirm' ? running.detail
    : running?.label ?? (live.status === 'connecting' ? 'Starting the payment' : 'Finishing up');
  const items = CHECKLIST.map((c) => {
    const st = c.steps.map((id) => live.steps.find((s) => s.id === id)?.status ?? 'pending');
    const done = st.every((s) => s === 'done');
    const active = !done && st.some((s) => s === 'running' || s === 'done');
    return { label: c.label(leg), done, active };
  });
  return (
    <>
      <div className="relative">
        <ProcessingRing />
        <AnimatePresence>
          {pin && (
            <motion.div initial={{ opacity: 0, transform: 'translateY(6px) scale(0.9)' }} animate={{ opacity: 1, transform: 'translateY(0px) scale(1)' }}
              exit={{ opacity: 0 }} transition={{ duration: 0.22, ease: EASE.out }} className="absolute inset-0 grid place-items-center" aria-hidden="true">
              <PhoneArt />
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      <div className="mt-5 h-12 w-full max-w-sm">
        <AnimatePresence mode="wait" initial={false}>
          <motion.p key={label} initial={{ opacity: 0, transform: 'translateY(4px)' }} animate={{ opacity: 1, transform: 'translateY(0px)' }}
            exit={{ opacity: 0, transition: { duration: 0.1 } }} transition={{ duration: 0.2, ease: EASE.out }} className="text-body font-medium text-fg">
            {label}{pin && phone ? <span className="block text-small font-normal text-fg-subtle">Sent to {phone}</span> : null}
          </motion.p>
        </AnimatePresence>
      </div>
      <ul className="mt-4 w-full max-w-xs space-y-2.5 text-left">
        {items.map((it, i) => (
          <li key={it.label} className="flex items-center gap-3 text-small">
            <span className={cn('grid h-5 w-5 shrink-0 place-items-center rounded-full border-2 transition-colors duration-200',
              it.done ? 'border-ok bg-ok text-surface' : it.active ? 'border-primary' : 'border-border-strong')}
              style={{ transitionDelay: it.done ? `${i * 50}ms` : undefined }}>
              {it.done ? <Check size={12} strokeWidth={3.5} aria-hidden="true" /> : it.active ? <span className="h-2 w-2 animate-pulse rounded-full bg-primary motion-reduce:animate-none" /> : null}
            </span>
            <span className={it.done ? 'text-fg' : it.active ? 'font-medium text-fg' : 'text-fg-subtle'}>{it.label}</span>
          </li>
        ))}
      </ul>
      <p className="mt-6 flex items-center gap-1.5 text-caption text-fg-subtle"><Lock size={12} aria-hidden="true" />Please keep this window open</p>
    </>
  );
}

function PhoneArt() {
  return (
    <svg width="38" height="56" viewBox="0 0 38 56" fill="none">
      <rect x="1.5" y="1.5" width="35" height="53" rx="7" className="fill-surface stroke-fg" strokeWidth="2.5" />
      <rect x="6" y="9" width="26" height="30" rx="2" className="fill-ok-soft" />
      <text x="19" y="27" textAnchor="middle" fontSize="8" fontWeight="700" className="fill-ok">PIN</text>
      <circle cx="19" cy="47" r="2.6" className="fill-fg-subtle" />
    </svg>
  );
}

// ---------------------------------------------------------------------------------------------------------------------
// Stages 3 and 4
// ---------------------------------------------------------------------------------------------------------------------

function Success({ result, leg }: { result: PaymentResult & { claimId?: string | null }; leg: ModalLeg }) {
  const [shown, setShown] = useState(prefersReducedMotion());
  const text = useRef<HTMLDivElement>(null);
  const receipt = useRef<HTMLDListElement>(null);
  useLayoutEffect(() => {
    if (!shown) return;
    const reduce = prefersReducedMotion();
    const els = [text.current, receipt.current];
    els.forEach((el, i) => {
      if (!el) return;
      el.animate(reduce ? [{ opacity: 0 }, { opacity: 1 }] : [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'translateY(0)' }],
        { duration: reduce ? 160 : 240, delay: i * 120, easing: 'cubic-bezier(0.33, 1, 0.68, 1)', fill: 'both' });
    });
  }, [shown]);
  const customer = leg === 'customer_to_insurer';
  return (
    <>
      <div className="relative">
        <Confetti fire={customer && shown} />
        <ResultMark kind="success" onSettled={() => setShown(true)} />
      </div>
      <div ref={text} className="mt-5" style={{ opacity: 0 }}>
        <p className="text-[20px] font-semibold leading-7 text-fg">{leg === 'claim_settlement' ? 'Payment issued' : 'Payment successful'}</p>
        <p className="tabular mt-1 text-[28px] font-semibold leading-9 text-fg">{formatINR(result.amount)}</p>
      </div>
      <dl ref={receipt} style={{ opacity: 0 }}
        className="mt-5 grid w-full max-w-sm grid-cols-[auto,1fr] gap-x-6 gap-y-1.5 rounded-card border border-border bg-surface-2 p-4 text-left text-small">
        <dt className="text-fg-subtle">{leg === 'claim_settlement' ? 'Advice' : 'Receipt'}</dt><dd className="font-mono text-fg">{result.receiptNo}</dd>
        <dt className="text-fg-subtle">Method</dt><dd className="text-fg">{result.methodLabel} · <span className="font-mono">{result.gatewayRef}</span></dd>
        <dt className="text-fg-subtle">Paid at</dt><dd className="text-fg">{formatDateTime(result.paidAt)}</dd>
        {leg === 'claim_settlement' ? (
          <><dt className="text-fg-subtle">Claim</dt><dd className="text-fg">{result.claimId}<span className="font-semibold text-ok"> · now Settled</span></dd></>
        ) : customer ? (
          <><dt className="text-fg-subtle">Policy</dt><dd className="text-fg">{result.policyId}{result.activated.length ? <span className="font-semibold text-ok"> · now Active</span> : null}</dd></>
        ) : (
          <><dt className="text-fg-subtle">Applied to</dt><dd className="text-fg">{result.debitNoteIds.join(', ')}</dd>
            <dt className="text-fg-subtle">Done</dt><dd className="text-fg">The broker has been paid; the debit note{result.debitNoteIds.length === 1 ? ' is' : 's are'} settled</dd></>
        )}
      </dl>
    </>
  );
}

function Failure({ message, paymentId }: { message: string; paymentId: string | null }) {
  const [shown, setShown] = useState(prefersReducedMotion());
  const text = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (!shown || !text.current) return;
    const reduce = prefersReducedMotion();
    text.current.animate(reduce ? [{ opacity: 0 }, { opacity: 1 }] : [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'translateY(0)' }],
      { duration: reduce ? 160 : 240, easing: 'cubic-bezier(0.33, 1, 0.68, 1)', fill: 'both' });
  }, [shown]);
  return (
    <>
      <ResultMark kind="failure" onSettled={() => setShown(true)} />
      <div ref={text} className="mt-5 max-w-sm" style={{ opacity: 0 }}>
        <p className="text-[20px] font-semibold leading-7 text-fg">Payment failed</p>
        <p className="mt-2 text-body text-fg-muted">{message}</p>
        {paymentId && <p className="mt-6 flex items-center justify-center gap-1.5 text-caption text-fg-subtle"><Wallet size={12} aria-hidden="true" />Reference {paymentId}: quote this if you contact APA or your broker.</p>}
      </div>
    </>
  );
}

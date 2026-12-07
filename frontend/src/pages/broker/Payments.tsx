import { useCallback, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ChartCard, StackedWeekly } from '@/components/charts/ChartKit';
import { AlertTriangle, CheckCircle2, Download, FilePlus2, HandCoins, Receipt, Send } from 'lucide-react';
import { Badge, Button, Card, EmptyState, KpiCard, Modal, StatusPill, Switch, TabPanel, Tabs, Table, type Column } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDate, formatINR, formatINRCompact } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { LEG_LABEL, payoutOf, type DebitNoteView, type PaymentView, type Reconciliation } from '@/lib/paymentTypes';
import { downloadReceipt } from '@/lib/receipt';
import { useApi } from '@/lib/useApi';
import { useChartTheme } from '@/theme/ThemeProvider';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

const TAB_IDS = ['premiums', 'payouts', 'reconciliation', 'receipts'] as const;
type TabId = (typeof TAB_IDS)[number];

const awaitingCustomer = (n: DebitNoteView) => n.customerLeg?.status !== 'paid' && n.status !== 'draft' && n.policyStatus !== 'pending_issue';
const premiumReceived = (n: DebitNoteView) => n.customerLeg?.status === 'paid';

/** Broker payments (docs/05 §8), on the Indian model: the customer pays APA directly through APA's payment link (the broker
 *  forwards it), and APA decides and pays the broker's payout on each premium it receives. The broker sees both: what its
 *  customers owe APA, and the payouts APA has set and paid. */
export default function BrokerPayments() {
  const ref = useEntrance<HTMLDivElement>();
  const [params, setParams] = useSearchParams();
  const raw = params.get('tab') ?? '';
  const tab = (TAB_IDS as readonly string[]).includes(raw) ? (raw as TabId) : raw === 'settle' ? 'payouts' : 'premiums';
  const setTab = (t: string) => { params.set('tab', t); setParams(params, { replace: true }); };
  const notes = useApi<DebitNoteView[]>('/debit-notes');
  const payments = useApi<PaymentView[]>('/payments');
  const recon = useApi<Reconciliation>('/payments/reconciliation');
  const demo = useApi<{ injectPaymentFailure: boolean }>('/payments/demo');

  const all = notes.data ?? [];
  const toCollect = all.filter(awaitingCustomer);
  const received = all.filter(premiumReceived);
  const payoutsDue = received.filter((n) => n.brokerPayout?.status !== 'paid');
  const receipts = (payments.data ?? []).filter((p) => p.status === 'confirmed' && p.leg !== 'adjustment');

  const refresh = useCallback(() => { void notes.refetch(); void payments.refetch(); void recon.refetch(); }, [notes, payments, recon]);

  const toggleFailure = async (v: boolean) => {
    try {
      await api.put('/payments/demo', { injectPaymentFailure: v });
      await demo.refetch();
      toast.info(v ? 'Payment failure on' : 'Payment failure off', v ? 'The first attempt on each debit note will fail; the retry goes through.' : 'Payments go through normally.');
    } catch (e) {
      toast.error('Not changed', e instanceof ApiError ? e.message : 'Please try again.');
    }
  };

  return (
    <div ref={ref}>
      <PageHeader title="Payments" subtitle="Your customers pay ACMA Insurance directly. APA pays you a payout on every premium it receives."
        actions={<div className="rounded-input border border-dashed border-border-strong px-3" title="Demo instrumentation">
          <Switch checked={!!demo.data?.injectPaymentFailure} onChange={(v) => void toggleFailure(v)} label="Demo: simulate a payment failure" /></div>} />
      <Tabs label="Payment sections" value={tab} onChange={setTab} className="mb-5"
        items={[{ id: 'premiums', label: 'Customer premiums', count: toCollect.length }, { id: 'payouts', label: 'Payouts from APA', count: payoutsDue.length },
                { id: 'reconciliation', label: 'Reconciliation', count: (recon.data?.counts.pending ?? 0) + (recon.data?.counts.exception ?? 0) },
                { id: 'receipts', label: 'Receipts' }]} />
      <TabPanel id="premiums" value={tab}><Premiums notes={toCollect} received={received} loading={notes.loading && !notes.data} error={notes.error} onRetry={refresh} /></TabPanel>
      <TabPanel id="payouts" value={tab}><BrokerPayouts notes={received} loading={notes.loading && !notes.data} /></TabPanel>
      <TabPanel id="reconciliation" value={tab}><ReconciliationTab data={recon.data} error={recon.error} notes={all} onChanged={refresh} /></TabPanel>
      <TabPanel id="receipts" value={tab}><Receipts rows={receipts} loading={payments.loading && !payments.data} /></TabPanel>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------------------

function Premiums({ notes, received, loading, error, onRetry }: { notes: DebitNoteView[]; received: DebitNoteView[]; loading: boolean; error: string | null; onRetry: () => void }) {
  const outstanding = notes.reduce((s, n) => s + n.grossAmount, 0);
  const overdue = notes.filter((n) => n.status === 'overdue');
  const cols: Column<DebitNoteView>[] = [
    { key: 'dn', header: 'Debit note', render: (n) => <span className="whitespace-nowrap font-mono text-small">{n.id}</span> },
    { key: 'policy', header: 'Policy', render: (n) => <span>{n.policyId}<span className="block text-caption text-fg-subtle">{n.subject}</span></span> },
    { key: 'insured', header: 'Insured', render: (n) => n.customerName, hideOnMobile: true },
    { key: 'due', header: 'Due', render: (n) => <span className={cn(n.status === 'overdue' && 'font-semibold text-danger')}>{formatDate(n.paymentLink?.dueDate ?? n.dueDate)}</span> },
    { key: 'status', header: 'Status', render: (n) => <StatusPill status={n.status} label={!n.paymentLink && n.status !== 'overdue' ? 'APA link not forwarded' : undefined} />, hideOnMobile: true },
    { key: 'amount', header: 'Premium (with GST)', numeric: true, render: (n) => formatINR(n.grossAmount) },
    { key: 'act', header: '', render: (n) => (
      <div className="flex justify-end gap-2">
        {!n.paymentLink && n.caseId && <Link to={`/broker/submissions/${n.caseId}`}><Button size="sm" variant="outline" leftIcon={<Send size={14} />}>Forward APA's link</Button></Link>}
        {n.inFlightPaymentId && <Badge tone="info" dot>Customer paying now</Badge>}
      </div>
    ) },
  ];
  return (
    <>
      <div className="mb-4 grid gap-4 sm:grid-cols-3">
        <KpiCard label="Customers yet to pay APA" value={outstanding} format={formatINRCompact} secondary={`${notes.length} debit note${notes.length === 1 ? '' : 's'}`} />
        <KpiCard label="Overdue" value={overdue.reduce((s, n) => s + n.grossAmount, 0)} format={formatINRCompact} secondary={`${overdue.length} past the due date`} emphasis={overdue.length > 0} />
        <KpiCard label="Received by APA" value={received.reduce((s, n) => s + n.grossAmount, 0)} format={formatINRCompact} secondary={`${received.length} premium${received.length === 1 ? '' : 's'} paid`} />
      </div>
      <Card padded={false}>
        {error ? <EmptyState title="We couldn't load the debit notes" body={error} action={<Button variant="outline" onClick={onRetry}>Try again</Button>} /> : (
          <Table columns={cols} rows={notes} rowKey={(n) => n.id} loading={loading} mobileTitle={(n) => n.id} caption="Debit notes awaiting the customer's premium to APA"
            empty={<EmptyState icon={<CheckCircle2 size={22} />} title="Nothing outstanding" body="Every issued policy has been paid for by its customer." />} />
        )}
      </Card>
      <p className="mt-3 text-caption text-fg-subtle">The premium is paid to ACMA Insurance, not to you (Insurance Act, section 64VB). You forward APA's payment link at gate 7.</p>
    </>
  );
}

// ---------------------------------------------------------------------------------------------------------------------

function BrokerPayouts({ notes, loading }: { notes: DebitNoteView[]; loading: boolean }) {
  const paid = notes.filter((n) => n.brokerPayout?.status === 'paid');
  const decided = notes.filter((n) => n.brokerPayout?.status === 'decided');
  const pending = notes.filter((n) => !n.brokerPayout || n.brokerPayout.status === 'pending');
  const sum = (xs: DebitNoteView[]) => xs.reduce((s, n) => s + payoutOf(n), 0);
  const cols: Column<DebitNoteView>[] = [
    { key: 'policy', header: 'Policy', render: (n) => <span>{n.policyId}<span className="block text-caption text-fg-subtle">{n.customerName} · {n.subject}</span></span> },
    { key: 'premium', header: 'Premium APA received', numeric: true, render: (n) => formatINR(n.grossAmount), hideOnMobile: true },
    { key: 'payout', header: 'Your payout', numeric: true, render: (n) => (
      <span className="whitespace-nowrap"><strong>{formatINR(payoutOf(n))}</strong>
        <span className="block text-caption text-fg-subtle">{n.brokerPayout?.status === 'pending' || !n.brokerPayout ? 'Suggested; APA decides' : n.brokerPayout.amount !== n.brokerPayout.suggested ? `Set by APA (suggested ${formatINR(n.brokerPayout.suggested)})` : 'Set by APA'}</span></span>
    ) },
    { key: 'status', header: 'Status', render: (n) => {
      const s = n.brokerPayout?.status ?? 'pending';
      return <Badge tone={s === 'paid' ? 'ok' : s === 'decided' ? 'info' : 'neutral'} dot>{s === 'paid' ? `Paid ${formatDate(n.brokerPayout?.paidAt)}` : s === 'decided' ? `Set · due ${formatDate(n.brokerPayout?.dueDate)}` : 'Awaiting APA'}</Badge>;
    } },
    { key: 'note', header: 'APA note', render: (n) => <span className="text-small text-fg-muted">{n.brokerPayout?.note ?? '—'}</span>, hideOnMobile: true },
  ];
  return (
    <>
      <div className="mb-4 grid gap-4 sm:grid-cols-3">
        <KpiCard label="Paid to you" value={sum(paid)} format={formatINRCompact} secondary={`${paid.length} polic${paid.length === 1 ? 'y' : 'ies'}`} />
        <KpiCard label="Set by APA, to be paid" value={sum(decided)} format={formatINRCompact} secondary={`${decided.length} polic${decided.length === 1 ? 'y' : 'ies'}`} />
        <KpiCard label="Awaiting APA's decision" value={sum(pending)} format={formatINRCompact} secondary="Suggested figures; APA may change them" />
      </div>
      <Card padded={false} title="Payouts on premiums APA has received" subtitle="APA sets each payout from the premium it received, then pays it by bank transfer.">
        <Table columns={cols} rows={notes} rowKey={(n) => n.id} loading={loading} mobileTitle={(n) => n.policyId} caption="Broker payouts"
          empty={<EmptyState icon={<HandCoins size={22} />} title="No payouts yet" body="A payout appears here once a customer has paid APA." />} />
      </Card>
    </>
  );
}

// ---------------------------------------------------------------------------------------------------------------------

/** Reconciliation of confirmed payments. The insurer (who holds the premium) can also record refunds and adjustments. */
export function ReconciliationTab({ data, error, notes, onChanged, canAdjust = false }: {
  data: Reconciliation | null; error: string | null; notes: DebitNoteView[]; onChanged: () => void; canAdjust?: boolean;
}) {
  const c = useChartTheme();
  const [resolving, setResolving] = useState<PaymentView | null>(null);
  const [action, setAction] = useState<'match' | 'duplicate' | 'query'>('match');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [adjust, setAdjust] = useState(false);
  if (error) return <Card><EmptyState title="We couldn't load reconciliation" body={error} action={<Button variant="outline" onClick={onChanged}>Try again</Button>} /></Card>;
  if (!data) return <Card><p className="text-small text-fg-subtle">Loading…</p></Card>;

  const resolve = async () => {
    if (!resolving) return;
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/payments/${resolving.id}/resolve-exception`, { action, note });
      toast.success('Resolved', `${resolving.id}: ${action === 'match' ? 'matched' : action === 'duplicate' ? 'marked as duplicate' : 'query raised'}.`);
      setResolving(null);
      onChanged();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'That did not save. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const cols: Column<PaymentView>[] = [
    { key: 'pay', header: 'Payment', render: (p) => <span className="whitespace-nowrap font-mono text-small">{p.id}<span className="block font-sans text-caption text-fg-subtle">{p.receiptNo}</span></span> },
    { key: 'leg', header: 'Leg', render: (p) => LEG_LABEL[p.leg], hideOnMobile: true },
    { key: 'method', header: 'Method', render: (p) => p.methodLabel, hideOnMobile: true },
    { key: 'why', header: 'Reason', className: 'min-w-[220px]', render: (p) => <span className="text-small text-fg-muted">{p.reconciliation?.exceptionReason ?? '—'}</span> },
    { key: 'status', header: 'Status', render: (p) => <StatusPill status={p.reconciliation?.status} label={p.reconciliation?.status === 'pending' ? 'Pending match' : undefined} /> },
    { key: 'amount', header: 'Amount', numeric: true, render: (p) => formatINR(p.amount) },
    { key: 'act', header: '', render: (p) => <Button size="sm" variant="outline" onClick={() => { setResolving(p); setAction('match'); setNote(''); setErr(null); }}>Resolve</Button> },
  ];
  const trend = data.trend.map((t) => ({ ...t, week: t.date }));
  return (
    <>
      <div className="mb-4 grid gap-4 sm:grid-cols-3">
        <KpiCard label="Matched" value={data.counts.matched} secondary="Reconciled to a debit note" />
        <KpiCard label="Pending match" value={data.counts.pending} secondary="Awaiting the bank statement" />
        <KpiCard label="Exceptions" value={data.counts.exception} secondary={`${data.counts.failed} failed attempts (no money moved)`} emphasis={data.counts.exception > 0} />
      </div>
      <div className="grid gap-5 2xl:grid-cols-[minmax(0,1fr),360px]">
        <Card padded={false} className="min-w-0" title="Unmatched transactions"
          actions={canAdjust ? <Button size="sm" variant="outline" leftIcon={<FilePlus2 size={14} />} onClick={() => setAdjust(true)}>Record adjustment</Button> : undefined}>
          <Table columns={cols} rows={data.unmatched} rowKey={(p) => p.id} mobileTitle={(p) => p.id} caption="Unmatched transactions"
            empty={<EmptyState icon={<CheckCircle2 size={22} />} title="All reconciled" body="Every confirmed payment is matched to its debit note." />} />
        </Card>
        <ChartCard title="Last 14 days" subtitle="Confirmed payments by reconciliation status" className="min-w-0"
          table={<Table caption="Reconciliation by day" rowKey={(t) => t.date} rows={data.trend} columns={[{ key: 'd', header: 'Day', render: (t) => formatDate(t.date) },
            { key: 'm', header: 'Matched', numeric: true, render: (t) => t.matched }, { key: 'p', header: 'Pending or exception', numeric: true, render: (t) => t.pending }]} />}>
          <StackedWeekly data={trend} period="day" height={200}
            series={[{ key: 'matched', label: 'Matched', color: 1, fill: c.status.good }, { key: 'pending', label: 'Pending or exception', color: 2, fill: c.status.warning }]} />
        </ChartCard>
      </div>

      <Modal open={!!resolving} onClose={() => !busy && setResolving(null)} dismissible={!busy} size="sm" title={`Resolve ${resolving?.id ?? ''}`}
        description={resolving ? `${formatINR(resolving.amount)} · ${resolving.methodLabel} · ${resolving.reconciliation?.exceptionReason ?? ''}` : undefined}
        footer={<><Button variant="outline" onClick={() => setResolving(null)} disabled={busy}>Cancel</Button><Button loading={busy} disabled={note.trim().length < 3} onClick={() => void resolve()}>Save</Button></>}>
        <fieldset className="space-y-2">
          <legend className="mb-1 text-small font-semibold text-fg">What should happen?</legend>
          {([['match', 'Match manually', 'You found the matching statement line.'], ['duplicate', 'Mark as duplicate', 'The same money was recorded twice.'],
             ['query', 'Raise a query', 'Keep it open and ask the bank or the payer.']] as const).map(([id, label, hint]) => (
            <label key={id} className={cn('flex min-h-[44px] cursor-pointer items-start gap-3 rounded-input border p-3', action === id ? 'border-primary bg-primary-soft' : 'border-border')}>
              <input type="radio" name="resolve" checked={action === id} onChange={() => setAction(id)} className="mt-1 accent-[var(--primary)]" />
              <span><span className="block font-medium text-fg">{label}</span><span className="text-caption text-fg-subtle">{hint}</span></span>
            </label>
          ))}
        </fieldset>
        <label className="mt-3 block text-small"><span className="mb-1 block font-medium text-fg">Note (recorded in the audit trail)</span>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} className="w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring" /></label>
        {err && <p role="alert" className="mt-2 text-small text-danger">{err}</p>}
      </Modal>
      {canAdjust && <AdjustmentModal open={adjust} onClose={() => setAdjust(false)} notes={notes} onSaved={onChanged} />}
    </>
  );
}

function AdjustmentModal({ open, onClose, notes, onSaved }: { open: boolean; onClose: () => void; notes: DebitNoteView[]; onSaved: () => void }) {
  const [dn, setDn] = useState('');
  const [kind, setKind] = useState<'refund' | 'reversal' | 'partial'>('refund');
  const [amount, setAmount] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const save = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api.post('/payments/adjustments', { debitNoteId: dn, kind, amount: Number(amount.replace(/[^\d]/g, '')), note });
      toast.success('Adjustment recorded', `${kind} on ${dn}`);
      onSaved();
      onClose();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'That did not save. Please try again.');
    } finally {
      setBusy(false);
    }
  };
  const field = 'h-11 w-full rounded-input border border-border-strong bg-surface px-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring';
  return (
    <Modal open={open} onClose={() => !busy && onClose()} dismissible={!busy} size="sm" title="Record an adjustment" description="A refund, reversal or part payment against a debit note."
      footer={<><Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button><Button loading={busy} disabled={!dn || !amount || note.trim().length < 3} onClick={() => void save()}>Record</Button></>}>
      <div className="space-y-3 text-small">
        <label className="block"><span className="mb-1 block font-medium text-fg">Debit note</span>
          <select value={dn} onChange={(e) => setDn(e.target.value)} className={field}><option value="">Choose…</option>
            {notes.map((n) => <option key={n.id} value={n.id}>{n.id} · {n.customerName} · {formatINR(n.grossAmount)}</option>)}</select></label>
        <label className="block"><span className="mb-1 block font-medium text-fg">Kind</span>
          <select value={kind} onChange={(e) => setKind(e.target.value as typeof kind)} className={field}>
            <option value="refund">Refund</option><option value="reversal">Reversal</option><option value="partial">Part payment</option></select></label>
        <label className="block"><span className="mb-1 block font-medium text-fg">Amount (₹)</span>
          <input value={amount} onChange={(e) => setAmount(e.target.value)} inputMode="numeric" className={field} /></label>
        <label className="block"><span className="mb-1 block font-medium text-fg">Why</span>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} className="w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring" /></label>
        {err && <p role="alert" className="text-danger">{err}</p>}
      </div>
    </Modal>
  );
}

// ---------------------------------------------------------------------------------------------------------------------

export function Receipts({ rows, loading }: { rows: PaymentView[]; loading: boolean }) {
  const cols: Column<PaymentView>[] = [
    { key: 'receipt', header: 'Receipt', render: (p) => <span className="whitespace-nowrap font-mono text-small">{p.receiptNo}</span> },
    { key: 'date', header: 'Date', render: (p) => formatDate(p.confirmedAt) },
    { key: 'leg', header: 'Leg', render: (p) => <span>{LEG_LABEL[p.leg]}<span className="block text-caption text-fg-subtle">{p.payerLabel} → {p.payeeLabel}</span></span> },
    { key: 'method', header: 'Method', render: (p) => p.methodLabel, hideOnMobile: true },
    { key: 'recon', header: 'Reconciliation', render: (p) => <StatusPill status={p.reconciliation?.status} />, hideOnMobile: true },
    { key: 'amount', header: 'Amount', numeric: true, render: (p) => formatINR(p.amount) },
    { key: 'pdf', header: '', render: (p) => p.hasReceipt ? (
      <Button size="sm" variant="ghost" leftIcon={<Download size={14} />} aria-label={`Download receipt ${p.receiptNo}`}
        onClick={() => void downloadReceipt(p.id, p.receiptNo).catch(() => toast.error('Receipt not downloaded', 'Please try again.'))}>PDF</Button>
    ) : null },
  ];
  return (
    <Card padded={false}>
      <Table columns={cols} rows={rows} rowKey={(p) => p.id} loading={loading} mobileTitle={(p) => p.receiptNo} caption="Receipts"
        empty={<EmptyState icon={<Receipt size={22} />} title="No receipts yet" body="Premium receipts and payout advices appear here." />} />
      {rows.some((p) => p.reconciliation?.status === 'exception') && (
        <p className="flex items-center gap-2 border-t border-border px-5 py-3 text-small text-warn"><AlertTriangle size={14} aria-hidden="true" />Some receipts are held for reconciliation.</p>
      )}
    </Card>
  );
}

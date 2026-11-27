import { useCallback, useMemo, useState } from 'react';
import { CheckCircle2, Download, HandCoins, Inbox, Wallet } from 'lucide-react';
import { PaymentModal } from '@/components/payment/PaymentModal';
import { Badge, Button, Card, EmptyState, KpiCard, StatusPill, TabPanel, Tabs, Table, type Column } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDate, formatDateTime, formatKES, formatKESCompact } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { payoutOf, type DebitNoteView, type PaymentView, type Reconciliation } from '@/lib/paymentTypes';
import { downloadReceipt } from '@/lib/receipt';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { ReconciliationTab } from '../broker/Payments';
import { PageHeader } from '../common/PageHeader';

/** The insurer's money (docs/11), on the Indian model: customers pay the premium to APA directly; APA decides each broker's
 *  payout from the premium it received and pays it. Here the underwriter sees what each customer paid, sets the payout
 *  (pre-filled with the rule book's suggestion, MP-COMM-01 / LF-COMM-01) and pays the broker by bank transfer. */
export default function Settlements() {
  const ref = useEntrance<HTMLDivElement>();
  const [tab, setTab] = useState('payouts');
  const notes = useApi<DebitNoteView[]>('/debit-notes');
  const pays = useApi<PaymentView[]>('/payments');
  const recon = useApi<Reconciliation>('/payments/reconciliation');
  const refresh = useCallback(() => { void notes.refetch(); void pays.refetch(); void recon.refetch(); }, [notes, pays, recon]);

  const all = (notes.data ?? []).filter((n) => n.status !== 'draft');
  const received = all.filter((n) => n.customerLeg?.status === 'paid');
  const toPay = received.filter((n) => n.brokerPayout?.status !== 'paid');
  const awaiting = all.filter((n) => n.customerLeg?.status !== 'paid');
  const premiums = (pays.data ?? []).filter((p) => p.leg === 'customer_to_insurer' && p.status === 'confirmed');
  const payouts = (pays.data ?? []).filter((p) => p.leg === 'insurer_to_broker' && p.status === 'confirmed');

  return (
    <div ref={ref}>
      <PageHeader title="Premiums and payouts" subtitle="Customers pay APA directly. Set each broker's payout from the premium received, then pay it." />
      <div data-enter className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Premium received" value={premiums.reduce((s, p) => s + p.amount, 0)} format={formatKESCompact} secondary={`${premiums.length} customer payment${premiums.length === 1 ? '' : 's'}, with GST`} />
        <KpiCard label="Payouts to pay" value={toPay.reduce((s, n) => s + payoutOf(n), 0)} format={formatKESCompact} secondary={`${toPay.length} polic${toPay.length === 1 ? 'y' : 'ies'}`} emphasis={toPay.length > 0} />
        <KpiCard label="Payouts paid" value={payouts.reduce((s, p) => s + p.amount, 0)} format={formatKESCompact} secondary={`${payouts.length} transfer${payouts.length === 1 ? '' : 's'}`} />
        <KpiCard label="Customers yet to pay" value={awaiting.reduce((s, n) => s + n.grossAmount, 0)} format={formatKESCompact} secondary={`${awaiting.filter((n) => n.status === 'overdue').length} overdue`} />
      </div>
      <Tabs label="Sections" value={tab} onChange={setTab} className="mb-4"
        items={[{ id: 'payouts', label: 'Decide and pay payouts', count: toPay.length }, { id: 'received', label: 'Premiums received', count: premiums.length },
                { id: 'awaiting', label: 'Awaiting the customer', count: awaiting.length }, { id: 'paid', label: 'Payouts paid' }, { id: 'reconciliation', label: 'Reconciliation' }]} />
      {notes.error && <Card className="mb-4"><EmptyState title="We couldn't load the debit notes" body={notes.error} action={<Button variant="outline" onClick={refresh}>Try again</Button>} /></Card>}
      <TabPanel id="payouts" value={tab}><Payouts notes={toPay} loading={notes.loading && !notes.data} onDone={refresh} /></TabPanel>
      <TabPanel id="received" value={tab}><PremiumsReceived rows={premiums} notes={all} loading={pays.loading && !pays.data} /></TabPanel>
      <TabPanel id="awaiting" value={tab}><Awaiting notes={awaiting} loading={notes.loading && !notes.data} /></TabPanel>
      <TabPanel id="paid" value={tab}><PayoutsPaid rows={payouts} loading={pays.loading && !pays.data} /></TabPanel>
      <TabPanel id="reconciliation" value={tab}><ReconciliationTab data={recon.data} error={recon.error} notes={all} onChanged={refresh} canAdjust /></TabPanel>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------------------------------

function Payouts({ notes, loading, onDone }: { notes: DebitNoteView[]; loading: boolean; onDone: () => void }) {
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState<string | null>(null);
  const [preparing, setPreparing] = useState(false);
  const [paying, setPaying] = useState<DebitNoteView[] | null>(null);
  const shown = (n: DebitNoteView) => amounts[n.id] ?? String(payoutOf(n));
  const asNumber = (n: DebitNoteView) => Number(shown(n).replace(/[^\d]/g, '') || 0);
  const chosen = useMemo(() => notes.filter((n) => selected.has(n.id)), [notes, selected]);
  const total = chosen.reduce((s, n) => s + asNumber(n), 0);

  const decide = async (n: DebitNoteView, quiet = false) => {
    setSaving(n.id);
    try {
      await api.post(`/debit-notes/${encodeURIComponent(n.id)}/payout`, { amount: asNumber(n), note: null });
      if (!quiet) toast.success('Payout set', `${n.policyId}: ${formatKES(asNumber(n))}. The broker is told.`);
      return true;
    } catch (e) {
      toast.error('Payout not set', e instanceof ApiError ? e.message : 'Please try again.');
      return false;
    } finally {
      setSaving(null);
    }
  };

  // Paying fixes the payouts first: any amount still a suggestion, or edited, is set as decided before the transfer starts.
  const startPay = async () => {
    const brokers = new Set(chosen.map((n) => n.brokerName));
    if (brokers.size > 1) { toast.error('One broker at a time', 'A payout transfer goes to one broker. Select that broker’s policies only.'); return; }
    setPreparing(true);
    try {
      const fresh: DebitNoteView[] = [];
      for (const n of chosen) {
        const changed = n.brokerPayout?.status !== 'decided' || asNumber(n) !== payoutOf(n);
        if (changed && !(await decide(n, true))) return;
        fresh.push(await api.get<DebitNoteView>(`/debit-notes/${encodeURIComponent(n.id)}`));
      }
      setPaying(fresh);
    } catch (e) {
      toast.error('Could not prepare the payout', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setPreparing(false);
    }
  };

  const field = 'h-9 w-28 rounded-input border border-border-strong bg-surface px-2 text-right tabular text-small text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring';
  const cols: Column<DebitNoteView>[] = [
    { key: 'policy', header: 'Policy', render: (n) => <span>{n.policyId}<span className="block text-caption text-fg-subtle">{n.customerName} · {n.brokerName}</span></span> },
    { key: 'paid', header: 'Customer paid APA', numeric: true, render: (n) => (
      <span className="whitespace-nowrap">{formatKES(n.grossAmount)}<span className="block text-caption text-fg-subtle">{formatDate(n.customerLeg?.paidAt)} · GST {formatKES(n.gst ?? 0)}</span></span>
    ) },
    { key: 'base', header: 'Premium ex GST', numeric: true, render: (n) => formatKES(n.premiumExGst ?? n.grossAmount), hideOnMobile: true },
    { key: 'sugg', header: 'Suggested', numeric: true, render: (n) => <span className="text-fg-muted">{formatKES(n.brokerPayout?.suggested ?? n.commission)}</span>, hideOnMobile: true },
    { key: 'payout', header: 'Payout to broker', render: (n) => (
      <div className="flex items-center justify-end gap-2">
        <label className="sr-only" htmlFor={`po-${n.id}`}>Payout for {n.policyId}</label>
        <input id={`po-${n.id}`} className={field} inputMode="numeric" value={shown(n)} onChange={(e) => setAmounts((a) => ({ ...a, [n.id]: e.target.value }))} />
        <Button size="sm" variant="outline" loading={saving === n.id} onClick={() => void decide(n).then((ok) => ok && onDone())}>Set</Button>
      </div>
    ) },
    { key: 'status', header: 'Status', render: (n) => n.brokerPayout?.status === 'decided'
      ? <Badge tone="info" dot>Set · due {formatDate(n.brokerPayout.dueDate)}</Badge> : <Badge tone="warn" dot>To decide</Badge> },
  ];
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr),320px]">
      <Card padded={false} className="min-w-0" title="Premiums received, payout not yet paid" subtitle="The payout is never charged on GST and cannot exceed the premium excluding GST.">
        <Table columns={cols} rows={notes} rowKey={(n) => n.id} loading={loading} selectable selected={selected} onSelectedChange={setSelected}
          mobileTitle={(n) => n.policyId} caption="Payouts to decide and pay"
          empty={<EmptyState icon={<CheckCircle2 size={22} />} title="Nothing to pay" body="Every premium received has had its payout paid." />} />
      </Card>
      <Card title="Pay the broker" className="h-fit xl:sticky xl:top-[88px]">
        <p className="text-small text-fg-muted">{chosen.length} polic{chosen.length === 1 ? 'y' : 'ies'} selected</p>
        <dl className="mt-3 space-y-1.5 text-small">
          <div className="flex justify-between gap-3"><dt className="text-fg-muted">Premium received</dt><dd className="tabular text-fg">{formatKES(chosen.reduce((s, n) => s + n.grossAmount, 0))}</dd></div>
          <div className="flex justify-between gap-3 border-t border-border pt-2 text-body font-semibold"><dt>Payout</dt><dd className="tabular">{formatKES(total)}</dd></div>
        </dl>
        <Button className="mt-5" fullWidth size="lg" disabled={chosen.length === 0 || total <= 0} loading={preparing} leftIcon={<Wallet size={18} />} onClick={() => void startPay()}>
          {chosen.length ? `Pay ${formatKES(total)}` : 'Select policies'}
        </Button>
        <p className="mt-2 text-caption text-fg-subtle">Paying sets each selected payout at the amount shown, then transfers it by NEFT/RTGS to the broker's registered account.</p>
      </Card>
      <PaymentModal open={!!paying} onClose={() => setPaying(null)} leg="insurer_to_broker" notes={paying ?? []} payeeLabel={paying?.[0]?.brokerName ?? 'the broker'}
        onPaid={() => { setSelected(new Set()); setAmounts({}); onDone(); }} />
    </div>
  );
}

function PremiumsReceived({ rows, notes, loading }: { rows: PaymentView[]; notes: DebitNoteView[]; loading: boolean }) {
  const byId = new Map(notes.map((n) => [n.id, n]));
  const cols: Column<PaymentView>[] = [
    { key: 'rcp', header: 'Receipt', render: (p) => <span className="whitespace-nowrap font-mono text-small">{p.receiptNo}<span className="block font-sans text-caption text-fg-subtle">{p.id}</span></span> },
    { key: 'from', header: 'Customer', render: (p) => <span>{p.payerLabel}<span className="block text-caption text-fg-subtle">{p.policyId} · via {byId.get(p.debitNoteIds[0] ?? '')?.brokerName ?? 'broker'}</span></span> },
    { key: 'method', header: 'Method', render: (p) => <span>{p.methodLabel}<span className="block text-caption text-fg-subtle">{formatDateTime(p.confirmedAt)}</span></span>, hideOnMobile: true },
    { key: 'recon', header: 'Reconciliation', render: (p) => <StatusPill status={p.reconciliation?.status} />, hideOnMobile: true },
    { key: 'payout', header: 'Broker payout', render: (p) => {
      const n = byId.get(p.debitNoteIds[0] ?? '');
      const s = n?.brokerPayout?.status ?? 'pending';
      return <Badge tone={s === 'paid' ? 'ok' : s === 'decided' ? 'info' : 'warn'} dot>{s === 'paid' ? `Paid ${formatKES(payoutOf(n!))}` : s === 'decided' ? `Set ${formatKES(payoutOf(n!))}` : 'To decide'}</Badge>;
    } },
    { key: 'amount', header: 'Received', numeric: true, render: (p) => <strong>{formatKES(p.amount)}</strong> },
    { key: 'pdf', header: '', render: (p) => p.hasReceipt ? <Button size="sm" variant="ghost" leftIcon={<Download size={14} />} aria-label={`Download receipt ${p.receiptNo}`}
      onClick={() => void downloadReceipt(p.id, p.receiptNo).catch(() => toast.error('Receipt not downloaded', 'Please try again.'))}>PDF</Button> : null },
  ];
  return (
    <Card padded={false}>
      <Table columns={cols} rows={rows} rowKey={(p) => p.id} loading={loading} mobileTitle={(p) => p.receiptNo ?? p.id} caption="Premiums received from customers"
        empty={<EmptyState icon={<Inbox size={22} />} title="No premiums received yet" body="When a customer pays through APA's link, it appears here." />} />
    </Card>
  );
}

function Awaiting({ notes, loading }: { notes: DebitNoteView[]; loading: boolean }) {
  const cols: Column<DebitNoteView>[] = [
    { key: 'dn', header: 'Debit note', render: (n) => <span className="whitespace-nowrap font-mono text-small">{n.id}</span> },
    { key: 'policy', header: 'Policy', render: (n) => <span>{n.policyId}<span className="block text-caption text-fg-subtle">{n.customerName} · {n.brokerName}</span></span> },
    { key: 'link', header: 'Payment link', render: (n) => n.paymentLink ? <Badge tone="info" dot>Forwarded {formatDate(n.paymentLink.sentAt)}</Badge> : <Badge tone="neutral">With the broker</Badge>, hideOnMobile: true },
    { key: 'due', header: 'Due', render: (n) => <span className={cn(n.status === 'overdue' && 'font-semibold text-danger')}>{formatDate(n.dueDate)}</span> },
    { key: 'amount', header: 'Premium (with GST)', numeric: true, render: (n) => formatKES(n.grossAmount) },
  ];
  return (
    <Card padded={false}>
      <Table columns={cols} rows={notes} rowKey={(n) => n.id} loading={loading} mobileTitle={(n) => n.id} caption="Awaiting the customer's premium"
        empty={<EmptyState icon={<CheckCircle2 size={22} />} title="Nothing outstanding" body="Every issued policy has been paid for." />} />
      <p className="border-t border-border px-5 py-3 text-caption text-fg-subtle">No risk is assumed until the premium is received (Insurance Act, section 64VB): these policies go active the moment the customer pays.</p>
    </Card>
  );
}

function PayoutsPaid({ rows, loading }: { rows: PaymentView[]; loading: boolean }) {
  const cols: Column<PaymentView>[] = [
    { key: 'adv', header: 'Advice', render: (p) => <span className="whitespace-nowrap font-mono text-small">{p.receiptNo}<span className="block font-sans text-caption text-fg-subtle">{p.id}</span></span> },
    { key: 'to', header: 'Paid to', render: (p) => p.payeeLabel },
    { key: 'policies', header: 'Policies', render: (p) => <span className="text-small">{(p.payouts ?? []).map((x) => x.policyId).join(', ') || p.debitNoteIds.join(', ')}</span>, hideOnMobile: true },
    { key: 'when', header: 'Paid', render: (p) => <span>{p.methodLabel}<span className="block text-caption text-fg-subtle">{formatDateTime(p.confirmedAt)}</span></span>, hideOnMobile: true },
    { key: 'amount', header: 'Amount', numeric: true, render: (p) => <strong>{formatKES(p.amount)}</strong> },
    { key: 'pdf', header: '', render: (p) => <Button size="sm" variant="ghost" leftIcon={<Download size={14} />} aria-label={`Download advice ${p.receiptNo}`}
      onClick={() => void downloadReceipt(p.id, p.receiptNo).catch(() => toast.error('Advice not downloaded', 'Please try again.'))}>PDF</Button> },
  ];
  return (
    <Card padded={false}>
      <Table columns={cols} rows={rows} rowKey={(p) => p.id} loading={loading} mobileTitle={(p) => p.receiptNo ?? p.id} caption="Payouts paid"
        empty={<EmptyState icon={<HandCoins size={22} />} title="No payouts paid yet" />} />
    </Card>
  );
}

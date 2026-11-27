import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, CreditCard, Download, Landmark, Lock, Receipt, Smartphone, Wallet } from 'lucide-react';
import { PaymentModal } from '@/components/payment/PaymentModal';
import { Button, Card, EmptyState, Skeleton, StatusPill, Table, type Column } from '@/components/ui';
import { cn } from '@/lib/cn';
import { formatDate, formatKES } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { DebitNoteView, PaymentView } from '@/lib/paymentTypes';
import { downloadReceipt } from '@/lib/receipt';
import { useApi } from '@/lib/useApi';
import { useAuth } from '@/store/auth';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

export const isDue = (n: DebitNoteView) => n.customerLeg?.status !== 'paid' && !!n.paymentLink;

/** The customer's money page (docs/06 §7): what is due now (paid to ACMA Insurance directly, through the link the broker
 *  forwarded, and the card says so), the receipts, and the ways to pay. `?pay=DN-…` (the notification's deep link) opens
 *  the payment modal directly. */
export default function CustomerPayments() {
  const ref = useEntrance<HTMLDivElement>();
  const user = useAuth((s) => s.user);
  const notes = useApi<DebitNoteView[]>('/debit-notes');
  const history = useApi<PaymentView[]>('/payments');
  const [params, setParams] = useSearchParams();
  const [paying, setPaying] = useState<DebitNoteView | null>(null);
  const [flipped, setFlipped] = useState<string | null>(null);
  const due = useMemo(() => (notes.data ?? []).filter(isDue), [notes.data]);
  const broker = user?.broker?.name ?? 'your broker';

  // Deep link: open the modal for the note in ?pay=, once the notes have loaded.
  const want = params.get('pay');
  useEffect(() => {
    if (!want || !notes.data) return;
    const n = notes.data.find((x) => x.id === want);
    if (n && isDue(n)) setPaying(n);
    else if (n) toast.info('Already paid', `${n.id} has been paid. Your receipt is below.`);
    params.delete('pay');
    setParams(params, { replace: true });
  }, [want, notes.data, params, setParams]);

  const { refetch: refetchNotes } = notes;
  const { refetch: refetchHistory } = history;
  const onPaid = useCallback(() => {
    if (paying) setFlipped(paying.id);
    void refetchNotes();
    void refetchHistory();
  }, [paying, refetchNotes, refetchHistory]);

  const paid = (history.data ?? []).filter((p) => p.status === 'confirmed');
  const cols: Column<PaymentView>[] = [
    { key: 'date', header: 'Date', render: (p) => formatDate(p.confirmedAt) },
    { key: 'receipt', header: 'Receipt', render: (p) => <span className="whitespace-nowrap font-mono text-small">{p.receiptNo}</span> },
    { key: 'policy', header: 'Policy', render: (p) => <span>{p.policyId}{p.subject ? <span className="text-fg-subtle"> · {p.subject}</span> : null}</span>, hideOnMobile: true },
    { key: 'method', header: 'Method', render: (p) => p.methodLabel },
    { key: 'amount', header: 'Amount', numeric: true, render: (p) => formatKES(p.amount) },
    { key: 'pdf', header: '', render: (p) => p.hasReceipt ? (
      <Button size="sm" variant="ghost" leftIcon={<Download size={14} />} aria-label={`Download receipt ${p.receiptNo}`}
        onClick={() => void downloadReceipt(p.id, p.receiptNo).catch(() => toast.error('Receipt not downloaded', 'Please try again.'))}>PDF</Button>
    ) : null },
  ];

  return (
    <div ref={ref} className="mx-auto max-w-4xl">
      <PageHeader title="Payments" subtitle={`You pay your premium to ACMA Insurance directly, through the payment link ${broker} sends you.`} />

      <section data-enter aria-labelledby="due-h" className="mb-6">
        <h2 id="due-h" className="mb-3 text-h3 font-semibold text-fg">Due now</h2>
        {notes.loading && !notes.data ? <Skeleton className="h-36" /> : notes.error ? (
          <Card><EmptyState title="We couldn't load what is due" body={notes.error} action={<Button variant="outline" onClick={() => void notes.refetch()}>Try again</Button>} /></Card>
        ) : due.length === 0 ? (
          <Card className={cn('border-ok bg-ok-soft', flipped && 'flip-pulse')}>
            <p className="flex items-center gap-3 text-fg"><CheckCircle2 size={22} className="shrink-0 text-ok" aria-hidden="true" />
              <span><strong className="block">Nothing to pay</strong><span className="text-small text-fg-muted">Your premiums are up to date.</span></span></p>
          </Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {due.map((n) => (
              <Card key={n.id} className={cn('flex flex-col', n.status === 'overdue' ? 'border-danger' : 'border-warn')}>
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-small text-fg-subtle">{n.product === 'LIFE' ? 'Life premium' : 'Motor premium'}</p>
                    <p className="truncate font-semibold text-fg">{n.subject ?? n.policyId}</p>
                    <p className="text-caption text-fg-subtle">Policy {n.policyId} · {n.id}</p>
                  </div>
                  <StatusPill status={n.status === 'overdue' ? 'overdue' : 'awaiting_payment'} label={n.status === 'overdue' ? 'Overdue' : 'Due'} />
                </div>
                <p className="tabular mt-4 text-h1 font-semibold text-fg">{formatKES(n.grossAmount)}</p>
                <p className={cn('text-small', n.status === 'overdue' ? 'font-semibold text-danger' : 'text-fg-muted')}>
                  Due by {formatDate(n.paymentLink?.dueDate ?? n.dueDate)}</p>
                <p className="mt-1 text-caption text-fg-subtle">Payable to ACMA Insurance · includes GST {formatKES(n.breakdown?.levies?.reduce((s, l) => s + l.amount, 0) ?? 0)} · link from {n.brokerName ?? broker}</p>
                {n.paymentLink?.message && <p className="mt-2 rounded-input bg-surface-2 px-3 py-2 text-small text-fg-muted">“{n.paymentLink.message}”</p>}
                <div className="mt-4 flex-1" />
                <Button size="lg" fullWidth leftIcon={<Wallet size={18} />} onClick={() => setPaying(n)}>Pay now</Button>
              </Card>
            ))}
          </div>
        )}
      </section>

      <Card data-enter title="Payment history" subtitle="Every receipt, ready to download." padded={false} className="mb-6">
        <Table columns={cols} rows={paid} rowKey={(p) => p.id} loading={history.loading && !history.data} mobileTitle={(p) => p.receiptNo}
          empty={<EmptyState icon={<Receipt size={22} />} title="No payments yet" body="Your receipts appear here after you pay." />} caption="Payment history" />
      </Card>

      <Card data-enter title="Ways to pay APA" subtitle="Nothing you enter is stored by ACMA One Hub beyond a masked UPI ID or a reference.">
        <ul className="grid gap-4 sm:grid-cols-3">
          <li className="rounded-card border border-border p-4"><Smartphone size={20} className="text-primary-text" aria-hidden="true" />
            <p className="mt-2 font-semibold text-fg">UPI</p><p className="text-small text-fg-muted">Enter your UPI ID; a collect request from ACMA Insurance goes to your UPI app. Approve it with your UPI PIN.</p></li>
          <li className="rounded-card border border-border p-4"><Landmark size={20} className="text-primary-text" aria-hidden="true" />
            <p className="mt-2 font-semibold text-fg">Net banking</p><p className="text-small text-fg-muted">You approve the payment on your bank’s own secure page.</p></li>
          <li className="rounded-card border border-border p-4"><CreditCard size={20} className="text-primary-text" aria-hidden="true" />
            <p className="mt-2 font-semibold text-fg">Card</p><p className="flex items-start gap-1 text-small text-fg-muted"><Lock size={12} className="mt-1 shrink-0" aria-hidden="true" />Entered on the gateway’s secure page; never stored here.</p></li>
        </ul>
        <p className="mt-4 text-small text-fg-subtle">Questions about a payment? <Link to="/customer/messages" className="font-medium text-primary-text underline-offset-2 hover:underline">Message {broker}</Link>.</p>
      </Card>

      <PaymentModal open={!!paying} onClose={() => setPaying(null)} leg="customer_to_insurer" notes={paying ? [paying] : []}
        payeeLabel="ACMA Insurance" onPaid={onPaid} />
    </div>
  );
}

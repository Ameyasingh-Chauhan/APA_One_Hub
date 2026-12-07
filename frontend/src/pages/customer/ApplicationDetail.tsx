import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, FileText, FileUp, MessageSquareReply, Wallet, XCircle } from 'lucide-react';
import { ProductBadge } from '@/components/cases/CaseBits';
import { Tracker } from '@/components/customer/Tracker';
import { DocThumb } from '@/components/documents/DocThumb';
import { MessageThread } from '@/components/messages/MessageThread';
import { PaymentModal } from '@/components/payment/PaymentModal';
import { DocViewer } from '@/components/policy/PolicyDocs';
import { QuoteOptions } from '@/components/quote/QuoteOptions';
import { Badge, Button, Card, CopyRef, EmptyState, Modal, Skeleton, Spinner, TabPanel, Tabs, Timeline, type TimelineItem } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { CustomerCaseView } from '@/lib/caseTypes';
import { formatDate, formatINR, formatRelative } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { DebitNoteView } from '@/lib/paymentTypes';
import type { PolicyDocLink } from '@/lib/policyTypes';
import type { Quote } from '@/lib/quoteTypes';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

type View = CustomerCaseView & {
  steps: { key: string; label: string }[];
  timeline: { at: string; label: string }[];
  request: { items: { key: string; label: string }[]; comment: string | null } | null;
  quote: (Quote & { options: Quote['options'] }) | null;
  policyId: string | null;
  paymentRequest: { debitNoteId: string; policyId: string; amount: number; dueDate: string; message: string | null; sentAt: string; status: 'due' | 'paid'; narration: string | null } | null;
};

const TABS = [{ id: 'overview', label: 'Overview' }, { id: 'messages', label: 'Messages' }, { id: 'activity', label: 'Activity' }];

/** One sentence per step: who has it and what happens next (docs/06 §11). */
const NEXT: Record<string, string> = {
  submitted: 'Your broker has your application and will look at it shortly.',
  broker_review: 'Your broker is checking your documents. If anything is missing, they will ask you here.',
  with_insurer: 'APA, the insurer, is reviewing your application. Your broker will send you their quote.',
  your_quote: 'Your quote is ready below. Choose an option to go ahead; the price will not change once you accept.',
  issuing: 'APA is preparing your policy documents. You will be asked to pay when they are ready.',
  payment: 'Your policy is ready. Pay the premium to ACMA Insurance through the link your broker sent, and it becomes active straight away.',
  active: 'Your policy is active. Its documents are in My policies.',
};

/** One application, from the customer's side: where it is in plain steps, what is being asked of them, the insurer's quote to
 *  read and accept or decline (gate 5b), and the conversation with their broker. Nothing internal is shown. */
export default function ApplicationDetail() {
  const { id = '' } = useParams();
  const detail = useApi<View>(id ? `/cases/${encodeURIComponent(id)}` : null);
  const ref = useEntrance<HTMLDivElement>();
  const [tab, setTab] = useState('overview');
  const [choice, setChoice] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<'accept' | 'decline' | null>(null);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [writing, setWriting] = useState(false);
  const asked = useRef<string | null>(null);
  const [debitNote, setDebitNote] = useState<PolicyDocLink | null>(null);
  const [payNote, setPayNote] = useState<DebitNoteView | null>(null);
  const [opening, setOpening] = useState(false);
  const [justPaid, setJustPaid] = useState(false);
  const { refetch } = detail;
  const d = detail.data;
  const q = d?.quote ?? null;
  const open = q?.status === 'sent_to_customer';

  // The plain-language version of the quote is written the first time the customer opens it (and kept).
  const quoteId = q?.id;
  const hasWords = !!q?.explanation;
  useEffect(() => {
    if (!quoteId || hasWords || asked.current === quoteId) return;
    asked.current = quoteId;
    setWriting(true);
    api.post(`/quotes/${quoteId}/explain`).then(() => refetch()).catch(() => undefined).finally(() => setWriting(false));
  }, [quoteId, hasWords, refetch]);
  useEffect(() => { if (q && !choice) setChoice(q.options.find((o) => o.recommended)?.id ?? q.options[0]?.id ?? null); }, [q, choice]);

  const decide = useCallback(async (decision: 'approve' | 'reject') => {
    if (!q) return;
    setBusy(true);
    setError(null);
    try {
      await api.post(`/quotes/${q.id}/decide`, { decision, optionId: decision === 'approve' ? choice : undefined, comment: reason.trim() || null });
      setConfirm(null);
      toast.success(decision === 'approve' ? 'You accepted the quote' : 'Your broker has been told', decision === 'approve' ? 'We are now setting up your policy.' : 'They will get back to you.');
      await refetch();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'That did not go through. Please try again.');
    } finally {
      setBusy(false);
    }
  }, [q, choice, reason, refetch]);

  const openPay = async (noteId: string) => {
    setOpening(true);
    try {
      setPayNote(await api.get<DebitNoteView>(`/debit-notes/${encodeURIComponent(noteId)}`));
    } catch (e) {
      toast.error('Could not open the payment', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setOpening(false);
    }
  };

  if (detail.error && !d) {
    return <Card className="mx-auto max-w-lg"><EmptyState icon={<XCircle size={22} />} title="We couldn't open that application" body={detail.error}
      action={<Link to="/customer/applications"><Button variant="outline" leftIcon={<ArrowLeft size={16} />}>My applications</Button></Link>} /></Card>;
  }
  if (!d) return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-24" /><Skeleton className="h-64" /></div>;

  const chosen = q?.options.find((o) => o.id === choice);
  const accepted = q?.customerDecision?.optionId ? q.options.find((o) => o.id === q.customerDecision?.optionId) : null;
  return (
    <div ref={ref}>
      <div data-enter className="mb-4"><Link to="/customer/applications" className="inline-flex items-center gap-1 text-small text-fg-subtle hover:text-fg"><ArrowLeft size={14} aria-hidden="true" />My applications</Link></div>
      <PageHeader title={d.subject ?? 'Your application'} subtitle={<span className="flex flex-wrap items-center gap-x-3 gap-y-1"><CopyRef value={d.id} /><ProductBadge product={d.product} /><span>{d.businessType === 'renewal' ? 'Renewal' : 'New cover'} · with {d.broker?.name ?? 'your broker'}</span></span>} />
      <Card data-enter className="mb-5">
        <Tracker steps={d.steps.map((s) => ({ key: s.key, label: s.label, at: s.key === d.step.key ? (d.timeline[d.timeline.length - 1]?.at ?? null) : null }))}
          current={d.step.key === 'active' ? d.steps.length : Math.max(0, d.step.index)} closed={d.step.key === 'active'} />
        <div className="mt-4 rounded-input border-l-4 border-primary bg-primary-soft px-3 py-2" aria-live="polite">
          <p className="text-caption font-semibold uppercase tracking-wide text-fg-muted">What happens next</p>
          <p className="text-small text-fg">{d.request ? `${d.broker?.name ?? 'Your broker'} needs more from you: see below.` : NEXT[d.step.key] ?? 'Your broker is handling it.'}</p>
        </div>
      </Card>

      {d.request && (
        <div data-enter role="status" className="mb-5 rounded-card border border-warn bg-warn-soft p-4">
          <p className="flex items-center gap-2 font-semibold text-fg"><FileUp size={18} aria-hidden="true" />{d.broker?.name ?? 'Your broker'} needs more from you</p>
          {d.request.comment && <p className="mt-1 text-small text-fg-muted">“{d.request.comment}”</p>}
          {d.request.items.length > 0 && <ul className="mt-2 list-disc pl-5 text-small text-fg">{d.request.items.map((i) => <li key={i.key}>{i.label}</li>)}</ul>}
          <RequestReply caseId={d.id} hasItems={d.request.items.length > 0} onDone={() => void detail.refetch()} />
        </div>
      )}

      {d.paymentRequest && (
        <Card data-enter className={`mb-5 ${d.paymentRequest.status === 'paid' ? 'border-ok' : 'border-warn'} ${justPaid ? 'flip-pulse' : ''}`}
          title={d.paymentRequest.status === 'paid' ? 'Your premium is paid' : 'Your premium is due'} subtitle={`Policy ${d.paymentRequest.policyId}`}
          actions={<Badge tone={d.paymentRequest.status === 'paid' ? 'ok' : 'warn'} dot>{d.paymentRequest.status === 'paid' ? 'Paid' : 'Awaiting payment'}</Badge>}>
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="tabular text-h1 font-semibold text-fg">{formatINR(d.paymentRequest.amount)}</p>
              {d.paymentRequest.status === 'paid'
                ? <p className="mt-1 flex items-center gap-1.5 text-small font-medium text-ok"><CheckCircle2 size={16} aria-hidden="true" />Paid. Your policy is active and its documents are in My policies.</p>
                : <p className="mt-1 text-small text-fg-muted">Pay ACMA Insurance directly by <strong className="text-fg">{formatDate(d.paymentRequest.dueDate)}</strong> and your policy becomes active. {d.broker?.name ?? 'Your broker'} sent you APA's payment link.</p>}
              {d.paymentRequest.message && <p className="mt-2 rounded-input bg-surface-2 px-3 py-2 text-small text-fg-muted">From your broker: “{d.paymentRequest.message}”</p>}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" leftIcon={<FileText size={16} />}
                onClick={() => setDebitNote({ kind: 'debit_note', label: 'Premium invoice', url: `/api/policies/${d.paymentRequest?.policyId}/documents/debit_note`, generatedAt: null })}>View the premium invoice</Button>
              {d.paymentRequest.status === 'paid'
                ? <Link to="/customer/policies"><Button leftIcon={<FileText size={16} />}>My policies</Button></Link>
                : <Button size="lg" leftIcon={<Wallet size={18} />} loading={opening} onClick={() => void openPay(d.paymentRequest?.debitNoteId ?? '')}>Pay {formatINR(d.paymentRequest.amount)}</Button>}
            </div>
          </div>
          <p className="mt-3 flex items-center gap-2 text-caption text-fg-subtle"><Wallet size={14} aria-hidden="true" />Your policy documents appear in My policies as soon as the premium is paid.</p>
        </Card>
      )}

      {q && (
        <Card data-enter className="mb-5" title={open ? 'Your quote from ACMA Insurance' : accepted ? 'The quote you accepted' : 'Your quote'}
          subtitle={open ? `Choose one option. Valid until ${formatDate(q.validUntil)}.` : q.status === 'customer_declined' ? 'You declined this quote.' : undefined}>
          {q.coveringNote && <p className="mb-3 rounded-input bg-surface-2 px-3 py-2 text-small text-fg-muted">From your broker: “{q.coveringNote}”</p>}
          {writing && !q.explanation && <p className="mb-3 flex items-center gap-2 text-small text-fg-muted"><Spinner size={14} />Putting it in plain words…</p>}
          <QuoteOptions quote={q} product={d.product} words={q.explanation} selectable={open} selectedId={choice} onSelect={setChoice} />
          {q.explanation && <div className="mt-4 space-y-1 text-small text-fg-muted"><p>{q.explanation.comparison}</p><p>{q.explanation.statutoryNote}</p></div>}
          {open && (
            <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-border pt-4">
              <Button size="lg" variant="success" leftIcon={<CheckCircle2 size={18} />} disabled={!chosen} onClick={() => { setError(null); setConfirm('accept'); }}>Accept {chosen ? chosen.name : 'an option'}</Button>
              <Button size="lg" variant="danger" onClick={() => { setError(null); setReason(''); setConfirm('decline'); }}>I do not want this quote</Button>
              <p className="text-small text-fg-subtle">{q.explanation?.nextStep ?? 'When you accept, your application is registered with the insurer and your policy is prepared.'}</p>
            </div>
          )}
          {accepted && <p className="mt-4 flex items-center gap-2 text-small font-medium text-ok"><CheckCircle2 size={16} aria-hidden="true" />You accepted {accepted.name} for {formatINR(accepted.breakdown.totalPayable)}{q.customerDecision?.at ? ` on ${formatDate(q.customerDecision.at)}` : ''}. {d.step.key === 'issuing' && 'Your policy is being prepared.'}</p>}
        </Card>
      )}

      {!d.request && !q && (
        <Card data-enter className="mb-5"><p className="flex items-center gap-2 text-small text-fg-muted">
          <Badge tone="info" dot>{d.step.label}</Badge>
          {d.step.key === 'broker_review' ? 'Your broker is checking your documents. We will tell you if anything is needed.'
            : d.step.key === 'with_insurer' ? 'Your broker has sent your application to the insurer, who is looking at it now.'
              : d.step.key === 'issuing' ? 'Your policy is being prepared. The insurer is checking the documents.' : 'We will tell you when something needs you.'}</p></Card>
      )}

      <Tabs label="Application sections" value={tab} onChange={setTab} items={TABS} className="mb-4" />
      <TabPanel id="overview" value={tab}>
        <Card title="Your documents" className="mb-5" actions={d.canAddDocuments && <Link to={`/customer/buy?case=${d.id}`}><Button size="sm" variant="outline" leftIcon={<FileUp size={14} />}>Add more</Button></Link>}>
          {d.documents.length === 0 ? <p className="text-small text-fg-subtle">No documents yet.</p> : (
            <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {d.documents.map((doc) => (
                <li key={doc.id} className="flex min-w-0 items-center gap-3 rounded-input border border-border p-2">
                  <DocThumb docId={doc.id} className="h-14 w-11 shrink-0 rounded border border-border object-cover" alt="" />
                  <span className="min-w-0"><span className="block truncate text-small font-medium text-fg">{doc.label}</span>
                    <span className="block truncate text-caption text-fg-subtle">{doc.originalFilename} · {formatRelative(doc.uploadedAt)}</span></span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Your application"><dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
          <div><dt className="text-caption text-fg-subtle">Insurance</dt><dd>{d.product === 'LIFE' ? 'Life' : 'Motor'}</dd></div>
          <div><dt className="text-caption text-fg-subtle">Reference</dt><dd className="font-mono text-small">{d.id}</dd></div>
          <div><dt className="text-caption text-fg-subtle">Documents sent</dt><dd>{d.documents.length}</dd></div>
          <div><dt className="text-caption text-fg-subtle">Where it is</dt><dd>{d.step.label}</dd></div>
        </dl></Card>
      </TabPanel>
      <TabPanel id="messages" value={tab}>
        <Card title={`Messages with ${d.broker?.name ?? 'your broker'}`}><MessageThread caseId={d.id} channel="customer" placeholder="Ask your broker a question…" emptyText="No messages yet. Ask anything about your application." /></Card>
      </TabPanel>
      <TabPanel id="activity" value={tab}>
        <Card title="What has happened"><Timeline items={[...d.timeline].reverse().map((t, i): TimelineItem => ({ id: `${t.at}-${i}`, at: t.at, title: t.label, tone: 'neutral' }))} /></Card>
      </TabPanel>

      <DocViewer doc={debitNote} onClose={() => setDebitNote(null)} />
      <PaymentModal open={!!payNote} onClose={() => setPayNote(null)} leg="customer_to_insurer" notes={payNote ? [payNote] : []}
        payeeLabel="ACMA Insurance"
        onPaid={() => { setJustPaid(true); void refetch(); }} />
      <Modal open={confirm === 'accept'} onClose={() => !busy && setConfirm(null)} dismissible={!busy} size="sm" title={chosen ? `Accept ${chosen.name}?` : 'Accept this quote?'}
        footer={<><Button variant="outline" onClick={() => setConfirm(null)} disabled={busy}>Not yet</Button><Button variant="success" loading={busy} onClick={() => void decide('approve')}>Yes, accept</Button></>}>
        <div className="space-y-2 text-small text-fg-muted">
          {chosen && <p>You are choosing <strong className="text-fg">{chosen.name}</strong> for <strong className="text-fg">{formatINR(chosen.breakdown.totalPayable)}</strong>
            {chosen.breakdown.instalment && chosen.breakdown.instalment.periodsPerYear > 1 ? <> ({formatINR(chosen.breakdown.instalment.amount)} {chosen.breakdown.instalment.frequency.replace('_', '-')})</> : null}. The price will not change after you accept.</p>}
          <p>Your application is then registered with the insurer and your policy is prepared. You pay your broker once it is ready.</p>
          {error && <p role="alert" className="text-danger">{error}</p>}
        </div>
      </Modal>
      <Modal open={confirm === 'decline'} onClose={() => !busy && setConfirm(null)} dismissible={!busy} size="sm" title="Decline this quote?"
        footer={<><Button variant="outline" onClick={() => setConfirm(null)} disabled={busy}>Go back</Button><Button variant="danger" loading={busy} disabled={reason.trim().length < 3} onClick={() => void decide('reject')}>Tell my broker</Button></>}>
        <label className="block text-small"><span className="mb-1 block font-medium text-fg">What would make it right?</span>
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} className="w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none" /></label>
        <p className="mt-2 text-caption text-fg-subtle">Your broker reads this and can ask the insurer for another quote.</p>
        {error && <p role="alert" className="mt-2 text-small text-danger">{error}</p>}
      </Modal>
      <p className="sr-only" aria-live="polite">{d.quote ? `Updated ${formatRelative(d.quote.sentAt ?? '')}` : ''}</p>
    </div>
  );
}


/** Answer the broker's request: upload what was asked for, or (for a detail like the year of manufacture) simply reply in words. */
function RequestReply({ caseId, hasItems, onDone }: { caseId: string; hasItems: boolean; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const send = async () => {
    setSending(true);
    setErr(null);
    try {
      await api.post(`/cases/${caseId}/reply`, { message: text.trim() });
      toast.success('Sent to your broker', 'Your application is back with them.');
      setOpen(false);
      setText('');
      onDone();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setSending(false);
    }
  };
  return (
    <div className="mt-3">
      <div className="flex flex-wrap gap-2">
        <Link to={`/customer/buy?case=${caseId}`}><Button leftIcon={<FileUp size={16} />}>{hasItems ? 'Upload them now' : 'Upload a document'}</Button></Link>
        {!open && <Button variant="outline" leftIcon={<MessageSquareReply size={16} />} onClick={() => setOpen(true)}>Answer without a document</Button>}
      </div>
      {open && (
        <div className="mt-3 rounded-input border border-border bg-surface p-3">
          <label htmlFor="req-reply" className="text-small font-medium text-fg">Your answer for the broker</label>
          <textarea id="req-reply" rows={3} value={text} onChange={(e) => setText(e.target.value)} maxLength={4000}
            placeholder="For example: the vehicle was manufactured in 2026."
            className="mt-1.5 w-full rounded-input border border-border bg-surface px-3 py-2 text-small text-fg placeholder:text-fg-subtle" />
          {err && <p role="alert" className="mt-1 text-small text-danger">{err}</p>}
          <div className="mt-2 flex gap-2">
            <Button size="sm" loading={sending} disabled={text.trim().length < 2} onClick={() => void send()}>Send to my broker</Button>
            <Button size="sm" variant="ghost" onClick={() => { setOpen(false); setErr(null); }}>Cancel</Button>
          </div>
        </div>
      )}
    </div>
  );
}

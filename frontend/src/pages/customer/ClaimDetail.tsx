import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, Download, FileUp, MessageSquare, XCircle } from 'lucide-react';
import { ClaimChecklist } from '@/components/claims/ClaimBits';
import { MessageThread } from '@/components/messages/MessageThread';
import { Button, Card, CopyRef, EmptyState, Modal, Skeleton, Stepper, TabPanel, Tabs, Timeline, type TimelineItem } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { ClaimView } from '@/lib/claimTypes';
import { formatDate, formatKES } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { downloadReceipt } from '@/lib/receipt';
import { useApi } from '@/lib/useApi';
import { useAuth } from '@/store/auth';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

const WHAT: Record<string, string> = {
  received: 'We have your claim and are registering it.',
  documents: 'We need a few documents before your claim can be assessed.',
  assessing: 'Your broker is assessing the claim against your policy.',
  decision: 'APA, your insurer, is deciding the claim. Most decisions take under 3 working days.',
  settled: 'Your claim has been paid.',
};
const TABS = [{ id: 'overview', label: 'Overview' }, { id: 'messages', label: 'Messages' }, { id: 'activity', label: 'Activity' }];

/** One claim, from the customer's side (docs/06 §6): the plain tracker, an orange card when documents are needed (an upload for each),
 *  the settlement as a simple sum on approval, or the documented reason in full on repudiation with a way to query it. */
export default function CustomerClaimDetail() {
  const { id = '' } = useParams();
  const ref = useEntrance<HTMLDivElement>();
  const broker = useAuth((s) => s.user?.broker?.name) ?? 'your broker';
  const detail = useApi<ClaimView>(id ? `/claims/${encodeURIComponent(id)}` : null);
  const [tab, setTab] = useState('overview');
  const [query, setQuery] = useState(false);
  const c = detail.data;
  const { refetch } = detail;

  if (detail.error && !c) {
    return <Card className="mx-auto max-w-lg"><EmptyState icon={<XCircle size={22} />} title="We couldn't open that claim" body={detail.error}
      action={<Link to="/customer/claims"><Button variant="outline" leftIcon={<ArrowLeft size={16} />}>My claims</Button></Link>} /></Card>;
  }
  if (!c) return <div className="mx-auto max-w-3xl space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-24" /><Skeleton className="h-64" /></div>;
  const s = c.settlement;
  const uploadable = ['intimated', 'registered', 'awaiting_documents', 'under_assessment'].includes(c.status);
  const asked = c.requiredDocuments.filter((d) => c.requestedItems.includes(d.key) && d.status !== 'present');
  const repudiated = c.status === 'repudiated';

  return (
    <div ref={ref} className="mx-auto max-w-3xl">
      <div data-enter className="mb-4"><Link to="/customer/claims" className="inline-flex items-center gap-1 text-small text-fg-subtle hover:text-fg"><ArrowLeft size={14} aria-hidden="true" />My claims</Link></div>
      <PageHeader title={`${c.claimTypeLabel} · ${c.policy.subject ?? c.policyId}`} subtitle={<span className="flex flex-wrap items-center gap-x-3"><CopyRef value={c.id} /><span>{formatDate(c.incidentDate)} · {c.incidentLocation}</span></span>} />

      {!repudiated && (
        <Card data-enter className="mb-5">
          <Stepper steps={c.steps.map((x) => ({ id: x.key, label: x.label }))} current={c.status === 'settled' ? c.steps.length : Math.max(0, c.step.index)} />
          <p className="mt-4 text-small text-fg-muted" aria-live="polite">{WHAT[c.step.key] ?? ''}</p>
        </Card>
      )}

      {c.status === 'awaiting_documents' && (
        <section data-enter aria-label="Action required" className="mb-5 rounded-card border border-warn bg-warn-soft p-5">
          <p className="flex items-center gap-2 font-semibold text-fg"><FileUp size={18} aria-hidden="true" />Your claim needs {asked.length === 1 ? 'one more document' : `${asked.length || 'some'} documents`}</p>
          {c.requestComment && <p className="mt-1 text-small text-fg-muted">From {broker}: “{c.requestComment}”</p>}
          <div className="mt-3"><ClaimChecklist claim={{ ...c, requiredDocuments: c.requiredDocuments.filter((d) => d.status !== 'present') }} canUpload onChanged={() => void refetch()} highlight={c.requestedItems} /></div>
          <p className="mt-2 text-caption text-fg-subtle">As soon as everything is in, the claim goes back to {broker} for assessment.</p>
        </section>
      )}

      {s && ['approved', 'settled'].includes(c.status) && (
        <Card data-enter className={`mb-5 border-ok ${c.status === 'settled' ? '' : ''}`} title={c.status === 'settled' ? 'Your claim has been paid' : 'Your claim is approved'}
          subtitle={c.status === 'settled' ? `Paid ${formatDate(c.payment?.confirmedAt ?? null)}` : `Expected payment by ${formatDate(s.expectedPaymentDate ?? null)}`}>
          <dl className="space-y-1.5 text-body">
            <div className="flex justify-between gap-4"><dt className="text-fg-muted">Assessed</dt><dd className="tabular text-fg">{formatKES(s.assessedAmount)}</dd></div>
            <div className="flex justify-between gap-4"><dt className="text-fg-muted">Less depreciation on parts and the compulsory deductible</dt><dd className="tabular text-fg">− {formatKES(s.excess)}</dd></div>
            {s.salvage > 0 && <div className="flex justify-between gap-4"><dt className="text-fg-muted">Less salvage you keep</dt><dd className="tabular text-fg">− {formatKES(s.salvage)}</dd></div>}
            <div className="flex justify-between gap-4 border-t border-border pt-2 font-semibold"><dt className="text-fg">You receive</dt><dd className="tabular text-h2 text-ok">{formatKES(s.netPayable)}</dd></div>
          </dl>
          {s.plainLanguage && <p className="mt-3 text-small text-fg-muted">{s.plainLanguage}</p>}
          {c.status === 'settled' && c.payment?.receiptNo && (
            <Button className="mt-4" variant="outline" leftIcon={<Download size={16} />}
              onClick={() => void downloadReceipt(c.payment!.id, c.payment!.receiptNo).catch(() => toast.error('Not downloaded', 'Please try again.'))}>Payment advice</Button>
          )}
          {c.status === 'approved' && <p className="mt-3 flex items-center gap-2 text-caption text-fg-subtle"><CheckCircle2 size={14} className="text-ok" aria-hidden="true" />Paid to you through {broker}.</p>}
        </Card>
      )}

      {repudiated && c.repudiation && (
        <Card data-enter className="mb-5 border-danger" title="APA has declined this claim" subtitle={`Decided ${formatDate(c.repudiation.at)}`}>
          <p className="text-body text-fg">{c.repudiation.reason}</p>
          <p className="mt-2 text-caption text-fg-subtle">This is the documented reason for the decision. If you think it is wrong, tell {broker}: they will take it up with APA.</p>
          <Button className="mt-4" variant="outline" leftIcon={<MessageSquare size={16} />} onClick={() => setQuery(true)}>Query this decision</Button>
        </Card>
      )}

      <Tabs label="Claim sections" value={tab} onChange={setTab} items={TABS} className="mb-4" />
      <TabPanel id="overview" value={tab}>
        <div className="space-y-5">
          <Card title="Documents">
            <ClaimChecklist claim={c} canUpload={uploadable} onChanged={() => void refetch()} highlight={c.requestedItems} />
          </Card>
          <Card title="What you told us">
            <dl className="grid gap-x-8 gap-y-3 text-small sm:grid-cols-2">
              <div><dt className="text-caption text-fg-subtle">When</dt><dd>{formatDate(c.incidentDate)}{c.incidentTime ? `, ${c.incidentTime}` : ''}</dd></div>
              <div><dt className="text-caption text-fg-subtle">Where</dt><dd>{c.incidentLocation}</dd></div>
              <div className="sm:col-span-2"><dt className="text-caption text-fg-subtle">What happened</dt><dd>{c.description}</dd></div>
              <div><dt className="text-caption text-fg-subtle">Your estimate</dt><dd className="tabular">{formatKES(c.estimatedLoss)}</dd></div>
              <div><dt className="text-caption text-fg-subtle">Policy</dt><dd>{c.policyId}</dd></div>
            </dl>
          </Card>
        </div>
      </TabPanel>
      <TabPanel id="messages" value={tab}>
        <Card title={`Messages with ${broker}`}><MessageThread caseId={c.id} basePath={`/claims/${encodeURIComponent(c.id)}`} channel="customer" placeholder="Ask your broker about this claim…" emptyText="No messages yet." /></Card>
      </TabPanel>
      <TabPanel id="activity" value={tab}>
        <Card title="What has happened"><Timeline items={[...c.timeline].reverse().map((t, i): TimelineItem => ({ id: `${t.at}-${i}`, at: t.at, title: t.label, tone: 'neutral' }))} /></Card>
      </TabPanel>

      <QueryModal open={query} claimId={c.id} broker={broker} onClose={() => setQuery(false)} onSent={() => { setQuery(false); setTab('messages'); }} />
    </div>
  );
}

function QueryModal({ open, claimId, broker, onClose, onSent }: { open: boolean; claimId: string; broker: string; onClose: () => void; onSent: () => void }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const send = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/claims/${encodeURIComponent(claimId)}/messages`, { body: text.trim(), channel: 'customer', kind: 'decision_query' });
      toast.success('Sent to your broker', 'They will reply in Messages.');
      setText('');
      onSent();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Not sent. Please try again.');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={open} onClose={() => !busy && onClose()} dismissible={!busy} size="sm" title="Query this decision" description={`Your message goes to ${broker}.`}
      footer={<><Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button><Button loading={busy} disabled={text.trim().length < 5} onClick={() => void send()}>Send</Button></>}>
      <label className="block text-small"><span className="mb-1 block font-medium text-fg">What do you disagree with?</span>
        <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} className="w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring" /></label>
      {err && <p role="alert" className="mt-2 text-small text-danger">{err}</p>}
    </Modal>
  );
}

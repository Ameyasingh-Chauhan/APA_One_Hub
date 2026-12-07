import { useState } from 'react';
import { CheckCircle2, Clock, Send } from 'lucide-react';
import { HitlGate, type ModifySpec } from '@/components/hitl/HitlGate';
import { Badge, Button, Card, Skeleton } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { GateResult, GatesView } from '@/lib/gateTypes';
import { formatDate, formatINR } from '@/lib/format';
import { POLICY_STATUS, type PolicyDocLink, type PolicyView } from '@/lib/policyTypes';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { DocList, DocViewer } from './PolicyDocs';

export function PolicyStatusBadge({ status }: { status: string }) {
  const s = POLICY_STATUS[status] ?? { label: status.replace(/_/g, ' '), tone: 'neutral' as const };
  return <Badge tone={s.tone} dot>{s.label}</Badge>;
}

/** The issued policy, read-only: figures, documents, the debit note. Used by the insurer and the broker once it is issued. */
export function PolicyCard({ caseId, internal = true, refreshKey = '' }: { caseId: string; internal?: boolean; refreshKey?: string }) {
  const pol = useApi<PolicyView | null>(`/cases/${encodeURIComponent(caseId)}/policy?k=${refreshKey}`);
  const [doc, setDoc] = useState<PolicyDocLink | null>(null);
  const p = pol.data;
  if (pol.error) return null;
  if (pol.loading && !p) return <Skeleton className="h-40" />;
  if (!p || p.status === 'pending_issue') return null;
  return (
    <Card title={`Policy ${p.id}`} subtitle={`${p.subject ?? ''} · issued ${p.issuedAt ? formatDate(p.issuedAt) : ''}`} actions={<PolicyStatusBadge status={p.status} />}>
      <dl className="grid gap-3 sm:grid-cols-4">
        <div><dt className="text-caption text-fg-subtle">Premium (paid to APA)</dt><dd className="tabular text-h3 font-semibold">{formatINR(p.grossPremium)}</dd></div>
        {internal && <div><dt className="text-caption text-fg-subtle">{p.debitNote?.brokerPayout?.status === 'pending' || !p.debitNote?.brokerPayout ? 'Suggested broker payout' : 'Broker payout (set by APA)'}</dt>
          <dd className="tabular text-h3 font-semibold">{formatINR(p.debitNote?.brokerPayout?.amount ?? p.commission ?? 0)}</dd></div>}
        {internal && <div><dt className="text-caption text-fg-subtle">APA's share</dt><dd className="tabular text-h3 font-semibold">{formatINR(p.debitNote?.netAmount ?? p.netToInsurer ?? 0)}</dd></div>}
        <div><dt className="text-caption text-fg-subtle">Period</dt><dd className="text-small font-medium">{formatDate(p.periodFrom)} to {formatDate(p.periodTo)}</dd></div>
      </dl>
      {p.debitNote && <p className="mt-3 text-small text-fg-muted">Debit note <span className="font-mono text-fg">{p.debitNote.id}</span>: {p.debitNote.narration}. The customer pays by {formatDate(p.debitNote.dueDate)}.</p>}
      <h3 className="mb-2 mt-4 text-small font-semibold text-fg">Documents</h3>
      <DocList docs={p.documents} onOpen={setDoc} />
      <DocViewer doc={doc} onClose={() => setDoc(null)} />
    </Card>
  );
}

/** Gate 7 · Modify: the due date and a short message that goes with the payment request. */
function PaymentTerms({ caseId, policy, onSaved, onDone }: { caseId: string; policy: PolicyView; onSaved: () => void; onDone: () => void }) {
  const [due, setDue] = useState(policy.debitNote?.dueDate ?? '');
  const [message, setMessage] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const save = async () => {
    setBusy(true);
    setError(null);
    const changes = [
      ...(due && due !== policy.debitNote?.dueDate ? [{ path: 'dueDate', before: policy.debitNote?.dueDate, after: due, reason: reason.trim() }] : []),
      ...(message.trim() ? [{ path: 'message', before: null, after: message.trim(), reason: reason.trim() }] : []),
    ];
    try {
      await api.post(`/cases/${caseId}/gates/7/modify`, { changes });
      toast.success('Recorded', 'The payment request will go out with these terms.');
      onSaved();
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'That was not saved.');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-4">
      <label className="block"><span className="mb-1 block text-small font-medium">Customer pays by</span>
        <input type="date" value={due} min={new Date().toISOString().slice(0, 10)} onChange={(e) => setDue(e.target.value)} className="h-11 w-full rounded-input border border-border-strong bg-surface px-3" /></label>
      <label className="block"><span className="mb-1 block text-small font-medium">A message with the request (optional)</span>
        <textarea value={message} rows={3} maxLength={500} onChange={(e) => setMessage(e.target.value)} className="w-full rounded-input border border-border-strong bg-surface px-3 py-2 text-small" placeholder="e.g. Thank you for choosing us." /></label>
      <label className="block"><span className="mb-1 block text-small font-medium">Why? (required)</span>
        <input value={reason} onChange={(e) => setReason(e.target.value)} className="h-11 w-full rounded-input border border-border-strong bg-surface px-3" /></label>
      {error && <p role="alert" className="text-small text-danger">{error}</p>}
      <div className="flex gap-2"><Button onClick={() => void save()} loading={busy} disabled={!reason.trim()}>Save</Button><Button variant="outline" onClick={onDone}>Cancel</Button></div>
    </div>
  );
}

/** Gate 7: the broker forwards APA's payment link (created when the underwriter issued the policy) to the customer, who pays APA directly. */
export function PaymentLinkSection({ caseId, gates, onChanged, onDecided }: { caseId: string; gates: GatesView; onChanged: () => void; onDecided: (r: GateResult) => void }) {
  const g7 = gates.gates.find((g) => g.stage === 7);
  const pol = useApi<PolicyView | null>(`/cases/${encodeURIComponent(caseId)}/policy?k=${g7?.status ?? ''}`);
  const p = pol.data;
  if (!p) return pol.loading ? <Skeleton className="h-32" /> : null;
  const sent = p.debitNote?.paymentLink;
  const modify: ModifySpec = { title: 'Payment terms', label: 'Change terms', render: (close) => <PaymentTerms caseId={caseId} policy={p} onSaved={() => { void pol.refetch(); onChanged(); }} onDone={close} /> };
  return (
    <div className="space-y-4">
      <PolicyCard caseId={caseId} refreshKey={g7?.status ?? ''} />
      {sent ? (
        <Card><p className="flex items-start gap-2 text-small text-fg"><CheckCircle2 size={18} className="mt-0.5 shrink-0 text-ok" aria-hidden="true" />
          APA's payment link for {formatINR(sent.amount)} was forwarded on {formatDate(sent.sentAt)}. The customer pays APA directly by {formatDate(sent.dueDate)}, and the policy becomes active when they do. APA then sets and pays your payout.</p></Card>
      ) : g7 && g7.open ? (
        <HitlGate caseId={caseId} gate={g7} modify={modify} onDecided={onDecided} onChanged={onChanged}
          summary={<div className="space-y-2 text-small text-fg-muted">
            <p className="flex items-start gap-2"><Clock size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
              APA issued the policy with its own payment link. The customer will pay APA <strong className="text-fg">{formatINR(p.grossPremium)}</strong> (with GST) by <strong className="text-fg">{formatDate(p.debitNote?.dueDate)}</strong>, as on debit note {p.debitNoteId}.</p>
            <p>The money goes straight to APA, not to you (Insurance Act, section 64VB). Once APA receives it, APA sets your payout (suggested {formatINR(p.commission ?? 0)}) and pays it to you.</p></div>}
          approveLabel="Forward APA's payment link" rejectLabel="Hold it back" rejectPrompt="Why is the payment link being held back?"
          approveConfirm={{ title: "Forward APA's payment link", noteLabel: 'A message for the customer (optional)', confirm: 'Send it',
            body: <div className="space-y-3"><p>This sends the customer ACMA Insurance's payment link for {formatINR(p.grossPremium)}, due by {formatDate(p.debitNote?.dueDate)}.</p>
              <div className="rounded-input border border-border bg-surface-2 p-3"><p className="text-caption font-semibold uppercase tracking-wide text-fg-subtle">SMS</p>
                <p className="mt-1">ACMA Insurance: your policy {p.id} is ready. Pay {formatINR(p.grossPremium)} to APA by {formatDate(p.debitNote?.dueDate)} to activate it.</p></div></div> }} />
      ) : (
        <Card><p className="flex items-center gap-2 text-small text-fg-muted"><Send size={15} aria-hidden="true" />The payment link is not open yet.</p></Card>
      )}
    </div>
  );
}

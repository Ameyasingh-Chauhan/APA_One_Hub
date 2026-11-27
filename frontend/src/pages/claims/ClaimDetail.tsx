import { useCallback, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Bot, CheckCircle2, Download, FileSearch, Gavel, Pencil, Play, Send, Wallet, XCircle } from 'lucide-react';
import { ClaimChecklist, ClaimSla, SettlementCalculator, SignalBanners, ValidityStrips } from '@/components/claims/ClaimBits';
import { HitlGate } from '@/components/hitl/HitlGate';
import { MessageThread } from '@/components/messages/MessageThread';
import { PaymentModal } from '@/components/payment/PaymentModal';
import { ProcessRunner } from '@/components/process/ProcessRunner';
import { Badge, Button, Card, CopyRef, EmptyState, Modal, Skeleton, StatusPill, Stepper, TabPanel, Tabs, Timeline, type TimelineItem } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { StepDef } from '@/lib/caseTypes';
import type { ClaimView, ValidityStrip } from '@/lib/claimTypes';
import { cn } from '@/lib/cn';
import { formatDate, formatDateTime, formatKES } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { downloadReceipt } from '@/lib/receipt';
import { useApi } from '@/lib/useApi';
import { usePersona } from '@/store/auth';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

/** The internal tracker (docs/05 §7): Received → Validated → Documents → Assessment → Decision → Settlement. */
const TRACK = [{ id: 'received', label: 'Received' }, { id: 'validated', label: 'Validated' }, { id: 'documents', label: 'Documents' },
  { id: 'assessment', label: 'Assessment' }, { id: 'decision', label: 'Decision' }, { id: 'settlement', label: 'Settlement' }];
const TRACK_INDEX: Record<string, number> = { intimated: 0, registered: 1, awaiting_documents: 2, under_assessment: 3, lodged: 4, awaiting_checker: 4,
  approved: 5, repudiated: 4, settled: 6 };
const REC_LABEL: Record<string, string> = { appears_payable: 'Appears payable', request_information: 'Request information', refer_to_assessor: 'Refer to the assessor',
  refer_to_senior: 'Refer to a senior officer', grounds_to_decline: 'Grounds to decline (for a person to consider)' };
const TABS = [{ id: 'overview', label: 'Overview' }, { id: 'messages', label: 'Messages' }, { id: 'activity', label: 'Activity' }];

/** One claim, for the broker and the insurer (and the admin acting as either). Every action the server allows is shown; nothing else. */
export default function ClaimDetail({ mode }: { mode: 'broker' | 'underwriter' }) {
  const { id = '' } = useParams();
  const persona = usePersona();
  const ref = useEntrance<HTMLDivElement>();
  const detail = useApi<ClaimView>(id ? `/claims/${encodeURIComponent(id)}` : null);
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') ?? 'overview';
  const setTab = (t: string) => { params.set('tab', t); setParams(params, { replace: true }); };
  const [assessRun, setAssessRun] = useState<{ requestId: string; steps: StepDef[] } | null>(null);
  const [requesting, setRequesting] = useState(false);
  const [lodging, setLodging] = useState(false);
  const [settling, setSettling] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const { refetch } = detail;
  const c = detail.data;
  const reload = useCallback(async () => { await refetch(); }, [refetch]);
  const base = mode === 'underwriter' ? '/underwriter/claims' : '/broker/claims';
  const isBroker = mode === 'broker' && (persona === 'broker' || persona === 'admin');

  if (detail.error && !c) {
    return <Card className="mx-auto max-w-lg"><EmptyState icon={<XCircle size={22} />} title="We couldn't open that claim" body={detail.error}
      action={<Link to={base}><Button variant="outline" leftIcon={<ArrowLeft size={16} />}>All claims</Button></Link>} /></Card>;
  }
  if (!c) return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-24" /><Skeleton className="h-64" /></div>;

  const runAssessment = async () => {
    setBusy('assess');
    try {
      const r = await api.post<{ requestId: string; steps: StepDef[] }>(`/claims/${encodeURIComponent(c.id)}/assess`);
      setAssessRun(r);
    } catch (e) {
      toast.error('Assessment not started', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBusy(null);
    }
  };
  const editAssessment = async (patch: Record<string, unknown>) => {
    setBusy('edit');
    try {
      await api.patch(`/claims/${encodeURIComponent(c.id)}/assessment`, patch);
      toast.success('Recalculated');
      await reload();
    } catch (e) {
      toast.error('Not saved', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBusy(null);
    }
  };

  const strips: ValidityStrip[] = (c.policyValidation.checks ?? []) as ValidityStrip[];
  const track = TRACK_INDEX[c.status] ?? 0;
  const s = c.settlement;
  const v = c.validity;
  const ver = s?.verification;
  const assessing = assessRun !== null;

  return (
    <div ref={ref}>
      <div data-enter className="mb-4"><Link to={base} className="inline-flex items-center gap-1 text-small text-fg-subtle hover:text-fg"><ArrowLeft size={14} aria-hidden="true" />All claims</Link></div>
      <PageHeader title={`${c.claimTypeLabel} · ${c.policy.subject ?? c.policyId}`}
        subtitle={<span className="flex flex-wrap items-center gap-x-3 gap-y-1"><CopyRef value={c.id} /><span>{c.customerName}</span>
          <span>Policy {c.policyId}</span>{c.coreRef && <span className="font-mono text-caption">{c.coreRef}</span>}</span>}
        actions={<div className="flex items-center gap-2"><StatusPill status={c.status} /><ClaimSla sla={c.sla} /></div>} />

      <Card data-enter className="mb-5"><Stepper steps={TRACK} current={Math.min(track, TRACK.length)} /></Card>
      {(c.signals ?? []).length > 0 && <div data-enter className="mb-5"><SignalBanners signals={c.signals ?? []} /></div>}

      <Tabs label="Claim sections" value={tab} onChange={setTab} items={TABS} className="mb-4" />
      <TabPanel id="overview" value={tab}>
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr),360px]">
          <div className="min-w-0 space-y-5">
            {c.status === 'repudiated' && c.repudiation && (
              <Card className="border-danger"><p className="flex items-center gap-2 font-semibold text-danger"><XCircle size={18} aria-hidden="true" />Repudiated by APA on {formatDate(c.repudiation.at)}</p>
                <p className="mt-1 text-small text-fg">{c.repudiation.reason}</p><p className="mt-1 text-caption text-fg-subtle">Communicated in writing to the policyholder (MP-CLM-06).</p></Card>
            )}

            <Card title="Assessment" subtitle={c.assessment ? `${c.assessment.assessorName} · ${c.assessment.reportRef}` : 'Reads the documents, checks the cover and computes the settlement'}
              actions={isBroker && c.status === 'under_assessment' && !assessing && (
                <Button size="sm" variant={c.assessment ? 'outline' : 'primary'} loading={busy === 'assess'} leftIcon={<Play size={14} />} onClick={() => void runAssessment()}>
                  {c.assessment ? 'Run again' : 'Run assessment'}</Button>)}>
              {assessRun && (
                <ProcessRunner requestId={assessRun.requestId} title="Claim assessment" steps={assessRun.steps}
                  onCompleted={() => { void reload().then(() => window.setTimeout(() => setAssessRun(null), 1200)); }} onRetry={() => void runAssessment()} className="mb-4" />
              )}
              {!c.assessment && !assessRun && (
                <p className="text-small text-fg-muted">{c.status === 'awaiting_documents' ? 'The assessment can run once the required documents are in.'
                  : c.status === 'under_assessment' ? (isBroker ? 'Every required document is in. Run the assessment.' : 'The broker has not run the assessment yet.') : 'No assessment on file.'}</p>
              )}
              {c.assessment && (
                <div className="space-y-4">
                  <AssessmentEditor c={c} editable={isBroker && c.status === 'under_assessment'} busy={busy === 'edit'} onSave={(p) => void editAssessment(p)} />
                  {v && (
                    <div className="rounded-card border border-border p-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="flex items-center gap-2 text-small font-semibold text-fg"><Bot size={16} aria-hidden="true" />Cover analysis</p>
                        <span className="flex items-center gap-2"><Badge tone={v.recommendation === 'appears_payable' ? 'ok' : v.recommendation === 'grounds_to_decline' ? 'danger' : 'warn'}>
                          {REC_LABEL[v.recommendation] ?? v.recommendation}</Badge>{v.source === 'fallback' && <Badge tone="neutral">Portal checks · AI unavailable</Badge>}</span>
                      </div>
                      <p className="mt-2 text-small text-fg">{v.overallAssessment}</p>
                      <p className="mt-1 text-caption text-fg-subtle">{v.recommendationReasoning} This is analysis for a person; it decides nothing.</p>
                      {v.checks.length > 0 && <ul className="mt-3 grid gap-2 sm:grid-cols-2">{v.checks.map((k) => (
                        <li key={k.label} className="flex items-start gap-2 text-caption">{k.ok ? <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-ok" aria-hidden="true" /> : <XCircle size={14} className="mt-0.5 shrink-0 text-danger" aria-hidden="true" />}
                          <span><span className="font-semibold text-fg">{k.label}</span> <span className="text-fg-muted">{k.detail}</span></span></li>))}</ul>}
                      {v.inconsistencies.length > 0 && <div className="mt-3 rounded-input bg-warn-soft p-3 text-caption"><p className="font-semibold text-fg">Inconsistencies</p>
                        <ul className="mt-1 list-disc pl-4 text-fg-muted">{v.inconsistencies.map((i) => <li key={i.item}>{i.item}: intimated {i.intimated ?? '—'}, document {i.document ?? '—'}. {i.note}</li>)}</ul></div>}
                    </div>
                  )}
                  {(c.documentReadings ?? []).some((r) => r.discrepancies.length > 0) && (
                    <div className="rounded-card border border-warn bg-warn-soft p-3 text-caption"><p className="flex items-center gap-2 font-semibold text-fg"><FileSearch size={14} aria-hidden="true" />What the documents say that differs from the intimation</p>
                      <ul className="mt-1 list-disc pl-4 text-fg-muted">{(c.documentReadings ?? []).flatMap((r) => r.discrepancies.map((d) => <li key={r.documentId + d.field}>{r.filename}: {d.field} reads {d.documentValue ?? '—'} (claim says {d.claimValue ?? '—'}). {d.note}</li>))}</ul></div>
                  )}
                </div>
              )}
            </Card>

            {s && (
              <Card title="Settlement" subtitle="Assessed − depreciation on parts − compulsory deductible − salvage, from the rule book"
                actions={ver && <Badge tone={ver.status === 'verified' ? 'ok' : ver.status === 'differs' ? 'danger' : 'neutral'} dot>
                  {ver.status === 'verified' ? 'Independently checked' : ver.status === 'differs' ? 'Check differs' : ver.status === 'stale' ? 'Changed since check' : 'Not checked'}</Badge>}>
                <SettlementCalculator s={s} editable={isBroker && c.status === 'under_assessment'} busy={busy === 'edit'} onEdit={(p) => void editAssessment(p)} />
                {ver && (
                  <details className="mt-4 rounded-input border border-border p-3 text-small">
                    <summary className="cursor-pointer font-medium text-fg">Why this amount?</summary>
                    <p className="mt-2 text-fg-muted">{ver.summary}</p>
                    {ver.lines && ver.lines.length > 0 && (
                      <table className="mt-2 w-full text-caption"><thead><tr className="text-left text-fg-subtle"><th className="py-1">Line</th><th className="text-right">Engine</th><th className="text-right">Model</th><th className="text-right">Agreed</th></tr></thead>
                        <tbody>{ver.lines.map((l) => <tr key={l.line} className="border-t border-border"><td className="py-1">{l.label}</td><td className="tabular text-right">{formatKES(l.engine)}</td>
                          <td className="tabular text-right">{l.model === null ? '—' : formatKES(l.model)}</td><td className="text-right">{l.agreed ? 'Yes' : <span className="font-semibold text-danger">No</span>}</td></tr>)}</tbody></table>
                    )}
                    {(ver.rationale ?? []).length > 0 && <ol className="mt-2 list-decimal space-y-1 pl-5 text-caption text-fg-muted">{(ver.rationale ?? []).map((r) => <li key={r.step}><span className="text-fg">{r.claim}</span> {r.working} <span className="font-mono">{r.ruleIds.join(', ')}</span></li>)}</ol>}
                    {s.plainLanguage && <p className="mt-2 rounded-input bg-surface-2 p-2 text-caption text-fg">What the customer reads: “{s.plainLanguage}”</p>}
                  </details>
                )}
              </Card>
            )}

            {isBroker && c.status === 'under_assessment' && s && !assessing && (
              <Card className="border-primary" title="Lodge with APA" subtitle="Hand the claim file and your recommendation to the insurer. APA decides at gate 8.">
                <Button leftIcon={<Send size={16} />} onClick={() => setLodging(true)}>Lodge with APA</Button>
              </Card>
            )}

            {c.gate && ['lodged', 'awaiting_checker', 'approved', 'settled', 'repudiated'].includes(c.status) && (
              <HitlGate caseId={c.id} gate={c.gate} decisionPath={`/claims/${encodeURIComponent(c.id)}/gates/8/decision`}
                approveLabel={c.gate.phase === 'checker' ? 'Give the second approval' : s ? `Approve ${formatKES(s.netPayable)}` : 'Approve'} rejectLabel="Repudiate"
                rejectPrompt="The reason is sent to the policyholder in writing (MP-CLM-06). State it plainly."
                readOnlyNote={mode === 'broker' ? 'APA decides this claim at gate 8. You are told the moment they do.' : undefined}
                summary={c.recommendation && <p className="text-small text-fg-muted">The broker recommends <strong className="text-fg">{c.recommendation.recommendation === 'settle' ? `settling at ${formatKES(s?.netPayable ?? 0)}` : 'repudiation'}</strong>{c.recommendation.comment ? `: “${c.recommendation.comment}”` : '.'}</p>}
                modify={mode === 'underwriter' && s ? { title: 'Adjust the settlement', label: 'Modify', render: (close) => <SettlementModify c={c} onDone={() => { close(); void reload(); }} /> } : undefined}
                onDecided={() => void reload()} onChanged={() => void reload()} />
            )}

            {c.status === 'approved' && s && (
              <Card className="border-ok" title="Settlement approved" subtitle={`Expected payment by ${formatDate(s.expectedPaymentDate)}`}
                actions={isBroker && <Button leftIcon={<Wallet size={16} />} onClick={() => setSettling(true)}>Settle {formatKES(s.netPayable)}</Button>}>
                <p className="text-small text-fg-muted">{isBroker ? 'Issue the payment to the policyholder. The claim closes when it is confirmed.' : 'The broker issues the payment to the policyholder.'}</p>
              </Card>
            )}
            {c.status === 'settled' && c.payment && (
              <Card className="border-ok" title="Settled" subtitle={`${formatKES(c.payment.amount)} paid ${formatDateTime(c.payment.confirmedAt)} · ${c.payment.methodLabel}`}
                actions={c.payment.receiptNo && <Button variant="outline" leftIcon={<Download size={16} />} onClick={() => void downloadReceipt(c.payment!.id, c.payment!.receiptNo).catch(() => toast.error('Not downloaded', 'Please try again.'))}>Payment advice</Button>}>
                <p className="text-small text-fg-muted">Advice {c.payment.receiptNo}. The policyholder has been told.</p>
              </Card>
            )}
          </div>

          <div className="space-y-5">
            <Card title="Incident">
              <dl className="space-y-2 text-small">
                <div><dt className="text-caption text-fg-subtle">When</dt><dd className="text-fg">{formatDate(c.incidentDate)}{c.incidentTime ? `, ${c.incidentTime}` : ''}</dd></div>
                <div><dt className="text-caption text-fg-subtle">Where</dt><dd className="text-fg">{c.incidentLocation}</dd></div>
                <div><dt className="text-caption text-fg-subtle">What happened</dt><dd className="text-fg">{c.description}</dd></div>
                <div><dt className="text-caption text-fg-subtle">Estimated loss</dt><dd className="tabular text-fg">{formatKES(c.estimatedLoss)}</dd></div>
              </dl>
            </Card>
            <Card title="Policy validation" subtitle={`${String(c.policy.coverType ?? '').replace(/_/g, ' ')} · IDV ${formatKES(c.policy.sumInsured)}`}>
              {strips.length ? <ValidityStrips checks={strips} compact /> : <p className="text-small text-fg-subtle">Not checked yet.</p>}
              {c.policyValidation.excessApplicable !== undefined && <p className="mt-2 text-caption text-fg-subtle">Deductions on the estimate (depreciation and deductible): about {formatKES(c.policyValidation.excessApplicable)}</p>}
            </Card>
            <Card title="Documents" subtitle="Against the claim checklist"
              actions={isBroker && ['registered', 'under_assessment', 'awaiting_documents'].includes(c.status) && <Button size="sm" variant="outline" onClick={() => setRequesting(true)}>Request documents</Button>}>
              <ClaimChecklist claim={c} canUpload={isBroker && ['intimated', 'registered', 'awaiting_documents', 'under_assessment'].includes(c.status)}
                onChanged={() => void reload()} highlight={c.requestedItems} />
              {c.status === 'awaiting_documents' && c.requestedItems.length > 0 && <p className="mt-2 text-caption text-warn">Waiting for the customer: {c.requiredDocuments.filter((d) => c.requestedItems.includes(d.key)).map((d) => d.label).join(', ')}</p>}
            </Card>
          </div>
        </div>
      </TabPanel>
      <TabPanel id="messages" value={tab}>
        <div className="grid gap-5 lg:grid-cols-2">
          {mode === 'broker' && <Card title="With the customer"><MessageThread caseId={c.id} basePath={`/claims/${encodeURIComponent(c.id)}`} channel="customer" placeholder="Write to the customer…" emptyText="No messages with the customer yet." /></Card>}
          <Card title={mode === 'broker' ? 'With APA' : 'With the broker'}><MessageThread caseId={c.id} basePath={`/claims/${encodeURIComponent(c.id)}`} channel="insurer" placeholder="Write a message…" emptyText="No messages yet." /></Card>
        </div>
      </TabPanel>
      <TabPanel id="activity" value={tab}>
        <Card title="What has happened"><Timeline items={[...c.timeline].reverse().map((t, i): TimelineItem => ({ id: `${t.at}-${i}`, at: t.at, title: t.label, tone: 'neutral' }))} /></Card>
      </TabPanel>

      <RequestDocsModal open={requesting} c={c} onClose={() => setRequesting(false)} onDone={() => { setRequesting(false); void reload(); }} />
      <LodgeModal open={lodging} c={c} onClose={() => setLodging(false)} onDone={() => { setLodging(false); void reload(); }} />
      {s && <PaymentModal open={settling} onClose={() => setSettling(false)} leg="customer_to_insurer" notes={[]} payeeLabel={c.customerName ?? 'The policyholder'}
        claimSettlement={{ claimId: c.id, policyId: c.policyId, assessed: s.assessedAmount, excess: s.excess, salvage: s.salvage, net: s.netPayable, customerName: c.customerName ?? '' }}
        onPaid={() => void reload()} />}
    </div>
  );
}

function AssessmentEditor({ c, editable, busy, onSave }: { c: ClaimView; editable: boolean; busy: boolean; onSave: (p: Record<string, unknown>) => void }) {
  const a = c.assessment!;
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(a.assessorName);
  const [notes, setNotes] = useState(a.notes);
  const field = 'w-full rounded-input border border-border-strong bg-surface px-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring';
  return (
    <div className="rounded-card border border-border p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-small font-semibold text-fg">{a.assessorName}{a.edited && <span className="ml-2 font-normal text-fg-subtle">(edited)</span>}</p>
          <p className="tabular text-h3 font-semibold text-fg">{formatKES(a.assessedAmount)}</p>
          {a.quotationAmount ? <p className="text-caption text-fg-subtle">Quotation {formatKES(a.quotationAmount)}</p> : null}
        </div>
        <div className="flex items-center gap-2">
          {a.source === 'simulated_assessor' && <Badge tone="neutral">Simulated assessor report (demo)</Badge>}
          {editable && !editing && <Button size="sm" variant="ghost" leftIcon={<Pencil size={14} />} onClick={() => setEditing(true)}>Edit</Button>}
        </div>
      </div>
      {editing ? (
        <div className="mt-3 space-y-3 text-small">
          <label className="block"><span className="mb-1 block font-medium text-fg">Assessor</span><input className={cn(field, 'h-10')} value={name} onChange={(e) => setName(e.target.value)} /></label>
          <label className="block"><span className="mb-1 block font-medium text-fg">Notes</span><textarea rows={3} className={cn(field, 'py-2')} value={notes} onChange={(e) => setNotes(e.target.value)} /></label>
          <p className="text-caption text-fg-subtle">Change the assessed amount and the salvage in the settlement card below.</p>
          <div className="flex justify-end gap-2"><Button size="sm" variant="outline" onClick={() => setEditing(false)} disabled={busy}>Cancel</Button>
            <Button size="sm" loading={busy} onClick={() => { onSave({ assessorName: name, notes }); setEditing(false); }}>Save</Button></div>
        </div>
      ) : <p className="mt-2 text-small text-fg-muted">{a.notes}</p>}
    </div>
  );
}

function RequestDocsModal({ open, c, onClose, onDone }: { open: boolean; c: ClaimView; onClose: () => void; onDone: () => void }) {
  const [items, setItems] = useState<string[]>([]);
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const send = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/claims/${encodeURIComponent(c.id)}/request-documents`, { items, message });
      toast.success('Request sent', 'The customer has been notified.');
      setItems([]);
      setMessage('');
      onDone();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Not sent. Please try again.');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={open} onClose={() => !busy && onClose()} dismissible={!busy} size="sm" title="Request documents" description="Ask for everything at once: one precise request beats three vague ones."
      footer={<><Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button><Button loading={busy} disabled={!items.length} onClick={() => void send()}>Send to the customer</Button></>}>
      <fieldset className="space-y-2">
        <legend className="mb-1 text-small font-semibold text-fg">What is needed</legend>
        {c.requiredDocuments.map((d) => (
          <label key={d.key} className="flex min-h-[44px] cursor-pointer items-center gap-3 rounded-input border border-border px-3">
            <input type="checkbox" checked={items.includes(d.key)} onChange={(e) => setItems((x) => (e.target.checked ? [...x, d.key] : x.filter((k) => k !== d.key)))} className="h-4 w-4 accent-[var(--primary)]" />
            <span className="flex-1 text-small text-fg">{d.label}</span>
            <Badge tone={d.status === 'present' ? 'ok' : 'warn'}>{d.status === 'present' ? 'On file' : 'Missing'}</Badge>
          </label>
        ))}
      </fieldset>
      <label className="mt-3 block text-small"><span className="mb-1 block font-medium text-fg">Message (optional)</span>
        <textarea rows={2} value={message} onChange={(e) => setMessage(e.target.value)} className="w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring" /></label>
      {err && <p role="alert" className="mt-2 text-small text-danger">{err}</p>}
    </Modal>
  );
}

function LodgeModal({ open, c, onClose, onDone }: { open: boolean; c: ClaimView; onClose: () => void; onDone: () => void }) {
  const [rec, setRec] = useState<'settle' | 'repudiate'>('settle');
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/claims/${encodeURIComponent(c.id)}/lodge`, { recommendation: rec, comment });
      toast.success('Lodged with APA', 'The underwriter has been notified.');
      onDone();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Not lodged. Please try again.');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={open} onClose={() => !busy && onClose()} dismissible={!busy} size="sm" title="Lodge the claim with APA"
      footer={<><Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button><Button loading={busy} leftIcon={<Gavel size={16} />} disabled={rec === 'repudiate' && comment.trim().length < 5} onClick={() => void go()}>Lodge</Button></>}>
      <fieldset className="space-y-2">
        <legend className="mb-1 text-small font-semibold text-fg">Your recommendation</legend>
        {([['settle', `Settle at ${formatKES(c.settlement?.netPayable ?? 0)}`, 'The claim is covered and the figure is right.'], ['repudiate', 'Repudiate', 'There are grounds to decline. Say what they are.']] as const).map(([id, label, hint]) => (
          <label key={id} className={cn('flex min-h-[44px] cursor-pointer items-start gap-3 rounded-input border p-3', rec === id ? 'border-primary bg-primary-soft' : 'border-border')}>
            <input type="radio" name="rec" checked={rec === id} onChange={() => setRec(id)} className="mt-1 accent-[var(--primary)]" />
            <span><span className="block font-medium text-fg">{label}</span><span className="text-caption text-fg-subtle">{hint}</span></span>
          </label>
        ))}
      </fieldset>
      <label className="mt-3 block text-small"><span className="mb-1 block font-medium text-fg">Note to APA{rec === 'repudiate' ? '' : ' (optional)'}</span>
        <textarea rows={2} value={comment} onChange={(e) => setComment(e.target.value)} className="w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring" /></label>
      {err && <p role="alert" className="mt-2 text-small text-danger">{err}</p>}
    </Modal>
  );
}

function SettlementModify({ c, onDone }: { c: ClaimView; onDone: () => void }) {
  const s = c.settlement!;
  const [vals, setVals] = useState({ assessedAmount: String(s.assessedAmount), excess: String(s.excess), salvage: String(s.salvage) });
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const num = (x: string) => Number(x.replace(/[^\d]/g, ''));
  const changes = (Object.keys(vals) as (keyof typeof vals)[]).filter((k) => num(vals[k]) !== (s[k] as number)).map((k) => ({ path: k, after: num(vals[k]), reason }));
  const save = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/claims/${encodeURIComponent(c.id)}/gates/8/modify`, { changes });
      toast.success('Settlement adjusted', 'The change and its reason are recorded on gate 8.');
      onDone();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Not saved. Please try again.');
    } finally {
      setBusy(false);
    }
  };
  const field = 'h-11 w-full rounded-input border border-border-strong bg-surface px-3 text-right tabular text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring';
  return (
    <div className="space-y-4 text-small">
      {([['assessedAmount', 'Assessed loss'], ['excess', 'Depreciation and deductible'], ['salvage', 'Salvage retained']] as const).map(([k, label]) => (
        <label key={k} className="block"><span className="mb-1 block font-medium text-fg">{label} (₹)</span>
          <input className={field} inputMode="numeric" value={vals[k]} onChange={(e) => setVals((x) => ({ ...x, [k]: e.target.value }))} /></label>
      ))}
      <label className="block"><span className="mb-1 block font-medium text-fg">Reason (recorded with the change)</span>
        <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} className="w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring" /></label>
      <p className="text-caption text-fg-subtle">The net payable is recalculated by the engine (MP-CLM-02, MP-CLM-03). Overriding the deductions replaces the rule-book figure.</p>
      {err && <p role="alert" className="text-danger">{err}</p>}
      <div className="flex justify-end"><Button loading={busy} disabled={!changes.length || reason.trim().length < 3} onClick={() => void save()}>Save the adjustment</Button></div>
    </div>
  );
}

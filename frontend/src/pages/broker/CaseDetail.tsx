import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Check, CheckCircle2, CircleDashed, Eye, FileSearch, MessageSquareWarning, RefreshCw, XCircle } from 'lucide-react';
import { BusinessTypeBadge, ProductBadge, SlaChip } from '@/components/cases/CaseBits';
import { FallbackBanner } from '@/components/cases/ExtractedFields';
import { ExtractionResult } from '@/components/cases/ExtractionResult';
import { DocThumb } from '@/components/documents/DocThumb';
import { DocViewer } from '@/components/documents/DocViewer';
import { CaseFlowDiagram } from '@/components/hitl/CaseFlowDiagram';
import { MessageThread } from '@/components/messages/MessageThread';
import { PaymentLinkSection, PolicyCard } from '@/components/policy/PolicyCard';
import { PolicyIssue } from '@/components/policy/PolicyIssue';
import { CorePush } from '@/components/quote/CorePush';
import { QuoteTab } from '@/components/quote/QuoteTab';
import { GateSummary } from '@/components/hitl/GateSummary';
import { HitlGate, type ModifySpec } from '@/components/hitl/HitlGate';
import { ProcessRunner } from '@/components/process/ProcessRunner';
import { FieldPanel } from '@/components/review/FieldPanel';
import { OcrReview } from '@/components/review/OcrReview';
import { ProposalPanel } from '@/components/proposal/ProposalPanel';
import { Badge, Button, Card, ConfidenceChip, CopyRef, EmptyState, Skeleton, StatusPill, TabPanel, Tabs, Timeline, type TimelineItem } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { CaseDetailData, DocRecord, Primitive, StartedRun } from '@/lib/caseTypes';
import type { GateResult, GatesView } from '@/lib/gateTypes';
import { CATEGORY_LABEL, docLabel } from '@/lib/docs';
import { formatDate, formatINR, formatRelative, humanize } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';

const BASE_TABS = [{ id: 'overview', label: 'Overview' }, { id: 'review', label: 'Review' }, { id: 'proposal', label: 'Proposal form' }, { id: 'quote', label: 'Quote' },
  { id: 'documents', label: 'Documents' }, { id: 'messages', label: 'Messages' }, { id: 'activity', label: 'Activity' }];
// Before the proposal stage there is no proposal form to show.
const PRE_PROPOSAL = ['draft', 'submitted_to_broker', 'extracting', 'ocr_review', 'awaiting_customer_docs'];
const QUOTING = ['quote_review', 'awaiting_customer_quote', 'pushing_to_core', 'core_error', 'generating_policy'];
// Statuses in which the extracted data is being checked (and may be changed).
const REVIEWING = ['ocr_review', 'proposal_review'];
const EXTRACTABLE = ['draft', 'submitted_to_broker', 'awaiting_customer_docs', 'ocr_review'];

export default function CaseDetail() {
  const { id = '' } = useParams();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const detail = useApi<CaseDetailData>(id ? `/cases/${encodeURIComponent(id)}` : null);
  const gatesApi = useApi<GatesView>(id ? `/cases/${encodeURIComponent(id)}/gates` : null);
  const asked = params.get('tab') === 'data' ? 'review' : params.get('tab');
  // While the data is being checked, that is the tab to be on.
  const TABS = BASE_TABS.filter((t) => (t.id !== 'quote' || (detail.data?.quotes.length ?? 0) > 0)
    && (t.id !== 'proposal' || (!!detail.data?.extraction && !PRE_PROPOSAL.includes(detail.data.case.status))));
  const tab = TABS.some((t) => t.id === asked) ? (asked as string)
    : detail.data?.case.status === 'proposal_review' && detail.data.extraction ? 'proposal'
    : detail.data && REVIEWING.includes(detail.data.case.status) && detail.data.extraction ? 'review'
      : detail.data && QUOTING.includes(detail.data.case.status) && detail.data.quotes.length > 0 ? 'quote' : 'overview';
  const [thread, setThread] = useState<'customer' | 'insurer'>('customer');
  const [run, setRun] = useState<StartedRun | null>(null);
  const [viewing, setViewing] = useState<DocRecord | null>(null);
  const [starting, setStarting] = useState(false);
  const ref = useEntrance<HTMLDivElement>();
  const { refetch: refetchCase } = detail;
  const { refetch: refetchGates } = gatesApi;
  const refetch = useCallback(async () => { await Promise.all([refetchCase(), refetchGates()]); }, [refetchCase, refetchGates]);
  const d = detail.data;

  // A gate has just been decided: refresh, and if it was intake, show the reading that approving it started.
  const decided = (r: GateResult) => {
    if (r.run) setRun(r.run);
    toast.success(r.decision === 'approve' ? 'Approved' : 'Sent back', `${r.gates.gates.find((g) => g.stage === r.stage)?.name ?? 'Gate'} ${r.decision === 'approve' ? 'approved' : 'rejected'}`);
    void refetch();
  };

  // A reload mid-extraction: reattach to the run that is still going.
  useEffect(() => {
    if (run || !d || d.case.status !== 'extracting') return;
    const live = d.runs.find((r) => r.workflowId === 'WF-02' && (r.status === 'running' || r.status === 'queued'));
    if (!live) return;
    api.get<{ id: string; correlationId: string; steps: StartedRun['steps'] }>(`/workflows/runs/${live.id}`)
      .then((r) => setRun({ requestId: r.id, correlationId: r.correlationId, steps: r.steps })).catch(() => undefined);
  }, [d, run]);

  const extract = useCallback(async (force = false) => {
    setStarting(true);
    try {
      setRun(await api.post<StartedRun>(`/cases/${encodeURIComponent(id)}/extract`, { force }));
      setParams({ tab: 'overview' }, { replace: true });
    } catch (e) {
      toast.error('Could not start extraction', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setStarting(false);
    }
  }, [id, setParams]);

  const retryRun = async () => {
    if (!run) return;
    try {
      setRun(await api.post<StartedRun>(`/workflows/runs/${run.requestId}/retry`));
    } catch (e) {
      toast.error('Could not retry', e instanceof ApiError ? e.message : 'Please try again.');
    }
  };

  if (detail.error && !d) {
    return (
      <Card className="mx-auto max-w-lg">
        <EmptyState icon={<XCircle size={22} />} title="We couldn't open that case" body={detail.error}
          action={<Link to="/broker/submissions"><Button variant="outline" leftIcon={<ArrowLeft size={16} />}>Back to submissions</Button></Link>} />
      </Card>
    );
  }
  if (!d) {
    return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-24" /><Skeleton className="h-64" /></div>;
  }
  const c = d.case;
  const ex = d.extraction;
  const v = c.validation;
  const canExtract = EXTRACTABLE.includes(c.status);

  return (
    <div ref={ref}>
      <div data-enter className="mb-4"><Link to="/broker/submissions" className="inline-flex items-center gap-1 text-small text-fg-subtle hover:text-fg"><ArrowLeft size={14} aria-hidden="true" />Submissions</Link></div>
      <header data-enter className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3"><h1 className="text-h1 font-semibold">{d.customer.fullName}</h1><ProductBadge product={c.product} /><BusinessTypeBadge type={c.businessType} /><StatusPill status={c.status} /><SlaChip sla={d.sla} /></div>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 text-small text-fg-subtle"><CopyRef value={c.id} />{c.product === 'LIFE' ? (c.renewalOfPolicyId ? <span>· renews <span className="font-mono">{c.renewalOfPolicyId}</span></span> : null) : c.vehicle.registrationNo && <span>· {String(c.vehicle.registrationNo)}</span>}<span>· updated {formatRelative(c.updatedAt)}</span></p>
        </div>
        {canExtract && !run && (
          <Button onClick={() => void extract(false)} loading={starting} leftIcon={ex ? <RefreshCw size={16} /> : <FileSearch size={16} />}>{ex ? 'Re-run extraction' : 'Extract data'}</Button>
        )}
      </header>

      {gatesApi.data && <Card data-enter className="mb-5"><CaseFlowDiagram view={gatesApi.data} /></Card>}

      {c.status === 'proposal_review' && c.referral && (
        <div role="status" className="mb-5 rounded-card border border-warn bg-warn-soft p-4 text-small">
          <p className="flex items-center gap-2 font-semibold text-fg"><MessageSquareWarning size={16} aria-hidden="true" />The underwriter needs something before they can decide</p>
          <p className="mt-1 text-fg-muted">{c.referral.comment}</p>
          <p className="mt-2"><button type="button" className="font-semibold text-primary-text underline" onClick={() => { setThread('insurer'); setParams({ tab: 'messages' }, { replace: true }); }}>Answer in Messages</button>, then approve the proposal again.</p>
        </div>
      )}
      {c.status === 'uw_rejected' && (
        <div role="alert" className="mb-5 rounded-card border border-danger bg-danger-soft p-4 text-small">
          <p className="flex items-center gap-2 font-semibold text-fg"><XCircle size={16} className="text-danger" aria-hidden="true" />Declined by the underwriter</p>
          <p className="mt-1 text-fg-muted">{(c.gates?.['4'] as { comment?: string } | undefined)?.comment ?? 'No reason was recorded.'}</p>
        </div>
      )}
      <div className="mb-5 empty:hidden"><CorePush data={d} onChanged={() => void refetch()} /></div>
      {c.status === 'generating_policy' && <div className="mb-5"><PolicyIssue data={d} onChanged={() => void refetch()} /></div>}
      {c.status === 'issuance_review' && <Card className="mb-5"><p className="text-small text-fg-muted">The insurer has the policy {c.policyId ? <span className="font-mono text-fg">{c.policyId}</span> : null} drafted and is checking the documents. You will have them, and the debit note, as soon as it is issued.</p></Card>}

      {run && (
        <div className="mb-5">
          <ProcessRunner requestId={run.requestId} title="Reading your documents" steps={run.steps} onCompleted={() => void refetch()}
            onRetry={() => void retryRun()} onContinueManually={() => { setRun(null); void refetch(); }}
            renderResult={(result) => (
              <ExtractionResult result={result} retrying={starting} onRetryAi={() => void extract(false)}
                actions={<><Button onClick={() => { setRun(null); setParams({ tab: 'data' }); }}>View extracted data</Button><Button variant="outline" onClick={() => setRun(null)}>Close</Button></>} />
            )} />
        </div>
      )}

      <Tabs label="Case sections" value={tab} onChange={(t) => setParams({ tab: t }, { replace: true })} className="mb-5"
        items={TABS.map((t) => (t.id === 'documents' ? { ...t, count: d.documents.filter((x) => !x.superseded).length } : t))} />

      <TabPanel id="overview" value={tab}>
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            <Card title={c.product === 'LIFE' ? 'Life assured and plan' : 'Insured and vehicle'}>
              <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
                {((c.product === 'LIFE'
                  ? [['Life assured', d.customer.fullName], ['KRA PIN', d.customer.kraPin], ['Phone', d.customer.phone], ['National ID', d.customer.nationalId],
                    ['Plan', c.life?.planType ? humanize(String(c.life.planType)) : null], ['Sum assured', c.life?.sumAssured ? formatINR(Number(c.life.sumAssured)) : null],
                    ['Term (years)', c.life?.termYears ?? null], ['Premium frequency', c.life?.premiumFrequency ? humanize(String(c.life.premiumFrequency)) : null]]
                  : [['Insured', d.customer.fullName], ['KRA PIN', d.customer.kraPin], ['Phone', d.customer.phone], ['Registration', c.vehicle.registrationNo],
                    ['Vehicle', [c.vehicle.make, c.vehicle.model].filter(Boolean).join(' ') || null], ['Year', c.vehicle.yearOfManufacture], ['Chassis', c.vehicle.chassisNo], ['Engine', c.vehicle.engineNo]]
                ) as [string, Primitive | undefined][]).map(([k, val]) => (
                  <div key={k}><dt className="text-caption text-fg-subtle">{k}</dt><dd className="text-body text-fg">{val === null || val === undefined || val === '' ? '—' : String(val)}</dd></div>
                ))}
              </dl>
            </Card>
            <Card title="Cover requested">
              <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
                <div><dt className="text-caption text-fg-subtle">Cover</dt><dd>{c.requestedCover.type ? humanize(c.requestedCover.type) : '—'}</dd></div>
                <div><dt className="text-caption text-fg-subtle">Sum insured</dt><dd className="tabular">{c.requestedCover.sumInsured ? formatINR(c.requestedCover.sumInsured) : '—'}</dd></div>
                <div><dt className="text-caption text-fg-subtle">Period</dt><dd>{c.requestedCover.periodFrom ? `${formatDate(c.requestedCover.periodFrom)} to ${formatDate(c.requestedCover.periodTo)}` : '—'}</dd></div>
                <div><dt className="text-caption text-fg-subtle">Extras</dt><dd>{c.requestedCover.extras.length ? c.requestedCover.extras.map(humanize).join(', ') : 'None'}</dd></div>
              </dl>
            </Card>
            <Card title="Validation" subtitle={v ? `${Math.round(v.completeness * 100)}% complete` : 'Run extraction to validate'}>
              {!v ? <p className="text-small text-fg-subtle">Nothing to validate until the documents have been read.</p> : (
                <>
                  <ul className="grid gap-2 sm:grid-cols-2" aria-label="Validation checks">
                    {v.businessRules.filter((r) => r.severity !== 'info' || r.pass).map((r) => (
                      <li key={r.rule + r.label} className="flex items-start gap-2 text-small">
                        {r.pass === true ? <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-ok" aria-label="Passed" /> : r.pass === false ? <XCircle size={16} className={r.severity === 'blocker' ? 'mt-0.5 shrink-0 text-danger' : 'mt-0.5 shrink-0 text-warn'} aria-label="Failed" /> : <CircleDashed size={16} className="mt-0.5 shrink-0 text-fg-subtle" aria-label="Not applicable" />}
                        <span><span className="text-fg">{r.label}</span>{r.detail && <span className="block text-caption text-fg-subtle">{r.detail}</span>}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-4 flex items-center gap-2 border-t border-border pt-3 text-small text-fg-muted">
                    <Badge tone={v.duplicateCheck.duplicateFound ? 'danger' : 'ok'} dot>Duplicate check</Badge>{v.duplicateCheck.note}
                  </p>
                </>
              )}
            </Card>
          </div>
          <div className="space-y-4">
            <Card title="Documents" subtitle="Required checklist">
              <ul className="space-y-2.5">
                {c.checklist.map((i) => (
                  <li key={i.key} className="flex items-start gap-2.5 text-small">
                    {i.status === 'present' ? <Check size={16} className="mt-0.5 shrink-0 text-ok" strokeWidth={3} aria-label="Present" /> : i.status === 'missing' ? <XCircle size={16} className="mt-0.5 shrink-0 text-danger" aria-label="Missing" /> : <CircleDashed size={16} className="mt-0.5 shrink-0 text-fg-subtle" aria-label="Optional" />}
                    <span className={i.status === 'present' ? 'text-fg' : 'text-fg-muted'}>{i.label}</span>
                  </li>
                ))}
              </ul>
            </Card>
            {v && v.blockers.length > 0 && (
              <Card title="Needs attention">
                <ul className="space-y-2">{v.blockers.map((b) => <li key={b} className="rounded-input border border-warn bg-warn-soft px-3 py-2 text-small text-fg">{b}</li>)}</ul>
              </Card>
            )}
            <Card title="Workflow runs">
              {d.runs.length === 0 ? <p className="text-small text-fg-subtle">None yet.</p> : (
                <ul className="space-y-2">
                  {d.runs.map((r) => (
                    <li key={r.id} className="flex items-center justify-between gap-2 text-small">
                      <span className="min-w-0"><span className="block truncate text-fg">{r.workflowName}</span><span className="font-mono text-caption text-fg-subtle">{r.id}</span></span>
                      <StatusPill status={r.status} />
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        </div>
      </TabPanel>

      <TabPanel id="documents" value={tab}>
        {d.documents.filter((x) => !x.superseded).length === 0 ? (
          <Card><EmptyState title="No documents yet" body="Upload documents to start." action={<Link to={`/broker/new-submission?case=${c.id}`}><Button>Upload documents</Button></Link>} /></Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {d.documents.filter((x) => !x.superseded).map((doc) => (
              <Card key={doc.id}>
                <div className="flex gap-3">
                  <DocThumb docId={doc.id} className="h-28 w-20 shrink-0" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold text-fg" title={doc.originalFilename}>{doc.originalFilename}</p>
                    <p className="mt-1 flex flex-wrap items-center gap-2 text-small text-fg-muted">{docLabel(doc.classifiedAs)}{doc.classificationConfidence !== null && <ConfidenceChip value={doc.classificationConfidence} />}</p>
                    <p className="mt-1 text-caption text-fg-subtle">{doc.pageCount} page{doc.pageCount === 1 ? '' : 's'} · {(doc.sizeBytes / 1024).toFixed(0)} KB{doc.legibility ? ` · ${doc.legibility} legibility` : ''}</p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {doc.extractionStatus === 'extracted' && <Badge tone="ok" dot>{doc.extraction?.fieldCount} fields read</Badge>}
                      {doc.extractionStatus === 'fallback' && <Badge tone="warn" dot>Fallback mode</Badge>}
                      {doc.classificationSource === 'fallback' && <Badge tone="warn">Classified from name</Badge>}
                    </div>
                  </div>
                </div>
                {(doc.documentIssue || doc.filenameConflict || doc.completenessIssue) && (
                  <p className="mt-3 rounded-input border border-warn bg-warn-soft px-3 py-2 text-caption text-fg">{doc.documentIssue ?? doc.filenameConflict ?? doc.completenessIssue}</p>
                )}
                <Button className="mt-3" size="sm" variant="outline" leftIcon={<Eye size={14} />} onClick={() => setViewing(doc)}>View</Button>
              </Card>
            ))}
          </div>
        )}
      </TabPanel>

      <TabPanel id="review" value={tab}>
        {!ex ? (
          <Card><EmptyState icon={<FileSearch size={22} />} title="Nothing extracted yet" body="Run extraction to read the documents and see every field with its confidence."
            action={canExtract ? <Button onClick={() => void extract(false)} loading={starting}>Extract data</Button> : undefined} /></Card>
        ) : (
          <div className="space-y-4">
            <FallbackBanner extraction={ex} onRetry={canExtract ? () => void extract(false) : undefined} retrying={starting} />
            <OcrReview data={d} onChanged={() => void refetch()} readOnly={!REVIEWING.includes(c.status)} />
            {!REVIEWING.includes(c.status) && <p className="text-caption text-fg-subtle">The data is read-only now: it can be changed during OCR review and proposal review.</p>}
          </div>
        )}
      </TabPanel>

      <TabPanel id="proposal" value={tab}>
        {tab === 'proposal' && <ProposalPanel caseId={c.id} mode="broker" onChanged={() => void refetch()}
          onViewDoc={(docId) => { const doc = d.documents.find((x) => x.id === docId); if (doc) setViewing(doc); }} />}
      </TabPanel>

      <TabPanel id="quote" value={tab}><QuoteTab data={d} onChanged={() => void refetch()} /></TabPanel>

      <TabPanel id="messages" value={tab}>
        <Card title="Messages" subtitle="Your conversations about this case"
          actions={<div role="tablist" aria-label="Conversation" className="flex gap-1">{([['customer', 'Customer'], ['insurer', 'Insurer']] as const).map(([id, name]) => (
            <button key={id} type="button" role="tab" aria-selected={thread === id} onClick={() => setThread(id)}
              className={`h-8 rounded-full px-3 text-small font-medium ${thread === id ? 'bg-fg text-surface' : 'text-fg-muted hover:bg-surface-2'}`}>{name}</button>))}</div>}>
          <MessageThread key={thread} caseId={c.id} channel={thread} placeholder={thread === 'customer' ? 'Write to the customer…' : 'Write to the underwriter…'}
            emptyText={thread === 'customer' ? 'No messages with the customer yet.' : 'No messages with the underwriter yet.'} />
        </Card>
      </TabPanel>

      <TabPanel id="activity" value={tab}>
        <Card title="Activity" subtitle="Everything that has happened on this case">
          <Timeline items={[...c.timeline].reverse().map((t, i): TimelineItem => ({ id: `${t.at}-${i}`, at: t.at, title: t.label, tone: t.event.includes('fail') ? 'danger' : t.event.includes('completed') || t.event.includes('approved') ? 'ok' : 'neutral', meta: t.actorRole }))} />
        </Card>
      </TabPanel>

      {gatesApi.data && <GateSection d={d} view={gatesApi.data} onDecided={decided} onChanged={() => void refetch()} />}
      {gatesApi.data && ['payment_pending', 'policy_active'].includes(c.status) && (
        <section aria-label="Policy and payment link" className="mt-6">
          {c.status === 'policy_active' ? <PolicyCard caseId={c.id} /> : <PaymentLinkSection caseId={c.id} gates={gatesApi.data} onChanged={() => void refetch()} onDecided={decided} />}
        </section>
      )}
      {gatesApi.error && !gatesApi.data && <p role="alert" className="mt-4 text-small text-danger">{gatesApi.error}</p>}

      <DocViewer doc={viewing} onClose={() => setViewing(null)} />
      {detail.error && <p role="alert" className="mt-4 text-small text-danger">{detail.error} <button type="button" className="font-semibold underline" onClick={() => navigate(0)}>Reload</button></p>}
    </div>
  );
}


/** The gate for this case, pinned below the working area, with the earlier decisions kept as receipts. */
function GateSection({ d, view, onDecided, onChanged }: { d: CaseDetailData; view: GatesView; onDecided: (r: GateResult) => void; onChanged: () => void }) {
  const [, setParams] = useSearchParams();
  const built = view.gates.filter((g) => g.stage <= 5);
  const current = built.find((g) => g.stage === view.openStage) ?? null;
  const receipts = built.filter((g) => g.stage !== view.openStage && (g.status === 'approved' || g.status === 'rejected'));
  // Missing documents first, then the ones already sent (the broker may need a clearer copy).
  const requestable = [...d.case.checklist.filter((i) => i.status === 'missing' || i.status === 'conditional'),
    ...d.case.checklist.filter((i) => i.status === 'present').map((i) => ({ ...i, label: `${i.label} (new copy)` }))].map((i) => ({ key: i.key, label: i.label }));
  const ex = d.extraction;

  const modify = (stage: number): ModifySpec | undefined => {
    if (stage === 1) {
      return { title: 'Change the document set', label: 'Modify', render: (close) => (
        <div className="space-y-4">
          <p className="text-small text-fg-muted">Add a missing file, or tell the portal what a document really is.</p>
          <Link to={`/broker/new-submission?case=${d.case.id}`}><Button variant="outline">Add or replace documents</Button></Link>
          <ul className="space-y-2">
            {d.documents.filter((x) => !x.superseded).map((doc) => (
              <li key={doc.id} className="flex items-center justify-between gap-3 rounded-input border border-border px-3 py-2">
                <span className="min-w-0 truncate text-small">{doc.originalFilename}</span>
                <select defaultValue={doc.classifiedAs ?? ''} aria-label={`What is ${doc.originalFilename}?`}
                  onChange={(e) => { void api.patch(`/documents/${doc.id}`, { classifiedAs: e.target.value }).then(() => { toast.success('Document type changed', CATEGORY_LABEL[e.target.value] ?? ''); onChanged(); }).catch((er) => toast.error('Could not change it', er instanceof ApiError ? er.message : 'Please try again.')); }}
                  className="h-9 rounded-input border border-border bg-surface px-2 text-small">
                  {Object.entries(CATEGORY_LABEL).filter(([k]) => k !== 'unreadable').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </li>
            ))}
          </ul>
          <Button onClick={close}>Done</Button>
        </div>
      ) };
    }
    if (stage === 5) {
      return { title: 'Ask for a different cover', label: 'Change the cover', render: (close) => <RequoteChanges d={d} onChanged={onChanged} onDone={close} /> };
    }
    if (!ex) return undefined;
    if (stage === 3) {
      return { title: 'Edit the proposal form', label: 'Edit the proposal', render: (close) => (
        <div className="space-y-4">
          <ProposalPanel caseId={d.case.id} mode="broker" compact onChanged={onChanged} />
          <Button onClick={close}>Done</Button>
        </div>
      ) };
    }
    return { title: 'Correct the extracted data', label: 'Modify', render: (close) => (
      <div className="flex h-[74vh] flex-col gap-3">
        <div className="min-h-0 flex-1">
          <FieldPanel caseId={d.case.id} extraction={ex} validation={d.case.validation} missing={d.missingFields} docs={d.documents.filter((x) => !x.superseded)}
            focusPath={null} onFocusField={() => undefined} onFocusSource={() => undefined} onChanged={onChanged} />
        </div>
        <div className="flex gap-2"><Button onClick={close}>Done</Button>
          <Button variant="outline" onClick={() => { close(); setParams({ tab: 'review' }, { replace: true }); }}>See it beside the document</Button></div>
      </div>
    ) };
  };

  if (!current && receipts.length === 0) return null;
  return (
    <section aria-label="Decision" className="mt-6 space-y-3">
      {current && (
        <HitlGate caseId={d.case.id} gate={current} requestable={requestable} onDecided={onDecided} onChanged={onChanged}
          summary={current.stage === 3 ? (
            <div className="space-y-3">
              <GateSummary data={d} stage={3} />
              <p className="text-small text-fg-muted">Complete the <button type="button" className="font-semibold text-primary-text underline" onClick={() => setParams({ tab: 'proposal' }, { replace: true })}>proposal form</button>, review it, then submit it. The underwriter gets the reviewed form with the documents and the verified data.</p>
            </div>
          ) : current.stage <= 2 ? <GateSummary data={d} stage={current.stage as 1 | 2} /> : current.stage === 5 ? <QuoteGateSummary d={d} /> : undefined}
          modify={modify(current.stage)} readOnlyNote={current.stage === 4 ? `The underwriter ${view.assignedUnderwriterName ? `(${view.assignedUnderwriterName}) ` : ''}is deciding on this proposal.` : current.stage === 5 && current.phase === 'customer' ? 'The quote has been sent. It is the customer\'s decision now.' : undefined}
          {...(current.stage === 3 ? {
            approveLabel: 'Submit to the underwriter',
            rejectOptions: [
              { id: 'return', label: 'Back to OCR review', hint: 'Fix the extracted data yourself, then come back to the proposal.', confirm: 'Send back to OCR review' },
              { id: 'ask_customer', label: 'Ask the customer', hint: 'For a document or a detail (e.g. the year of manufacture). They can upload or simply answer.', confirm: 'Send the request to the customer' },
            ],
          } : {})}
          {...(current.stage === 5 ? {
            approveLabel: 'Send the quote to the customer', rejectLabel: 'Ask for a re-quote', rejectPrompt: 'What should the underwriter change, and why?',
            approveConfirm: { title: `Send the quote to ${d.customer.fullName}`, noteLabel: 'A covering note (optional)', confirm: 'Send it',
              body: <SendPreview d={d} /> },
          } : {})} />
      )}
      {receipts.length > 0 && (
        <details className="group">
          <summary className="cursor-pointer list-none text-small font-medium text-fg-muted hover:text-fg">Earlier decisions on this case ({receipts.length})</summary>
          <div className="mt-3 space-y-3">
            {receipts.map((g) => <HitlGate key={g.stage} caseId={d.case.id} gate={g} onDecided={onDecided} onChanged={onChanged} />)}
          </div>
        </details>
      )}
    </section>
  );
}


function QuoteGateSummary({ d }: { d: CaseDetailData }) {
  const q = [...d.quotes].reverse().find((x) => x.status !== 'superseded');
  if (!q) return <p className="text-small text-fg-muted">The quote is not ready yet.</p>;
  const rec = q.options.find((o) => o.recommended) ?? q.options[0];
  return (
    <p className="text-small text-fg-muted">The insurer has priced {q.options.length} options{q.amended ? ', with amended terms' : ''}. The recommended one is <strong className="text-fg">{rec ? formatINR(rec.breakdown.totalPayable) : '—'}</strong>
      {rec?.breakdown.instalment && rec.breakdown.instalment.periodsPerYear > 1 ? `, or ${formatINR(rec.breakdown.instalment.amount)} ${rec.breakdown.instalment.frequency.replace('_', '-')}` : ''}. It is valid until {formatDate(q.validUntil)}.</p>
  );
}

/** What the customer will actually receive, so nothing is sent blind. */
function SendPreview({ d }: { d: CaseDetailData }) {
  const q = [...d.quotes].reverse().find((x) => x.status !== 'superseded');
  const n = q?.options.length ?? 0;
  const ref = d.case.id;
  return (
    <div className="space-y-3">
      <p>This sends {n} option{n === 1 ? '' : 's'} to {d.customer.fullName}, valid until {formatDate(q?.validUntil)}. They choose one in their portal.</p>
      <div className="rounded-input border border-border bg-surface-2 p-3"><p className="text-caption font-semibold uppercase tracking-wide text-fg-subtle">Email</p>
        <p className="mt-1 text-fg">ACMA One Hub: your quote is ready</p>
        <p>{d.organisation?.name ?? 'Your broker'} has your quote for {ref} from ACMA Insurance: {n} option{n === 1 ? '' : 's'} to choose from, valid until {formatDate(q?.validUntil)}.</p></div>
      <div className="rounded-input border border-border bg-surface-2 p-3"><p className="text-caption font-semibold uppercase tracking-wide text-fg-subtle">SMS</p>
        <p className="mt-1">ACMA One Hub: your quote for {ref} is ready. Open the portal to choose.</p></div>
    </div>
  );
}

/** At the quote gate the broker cannot price anything. They can ask for a different cover, which goes back to the underwriter. */
function RequoteChanges({ d, onChanged, onDone }: { d: CaseDetailData; onChanged: () => void; onDone: () => void }) {
  const life = d.case.product === 'LIFE';
  const current = Number(d.case.requestedCover.sumInsured ?? d.case.life?.sumAssured ?? 0);
  const [value, setValue] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/cases/${d.case.id}/gates/5/modify`, { changes: [{ path: life ? 'life.sumAssured' : 'cover.sumInsured', before: current, after: Number(value.replace(/,/g, '')), reason: reason.trim() }] });
      toast.success('Recorded', 'Now press "Ask for a re-quote" to send it back to the underwriter with this change.');
      onChanged();
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'That was not saved.');
    } finally {
      setBusy(false);
    }
  };
  const field = 'h-10 w-full rounded-input border border-border-strong bg-surface px-3 text-body text-fg focus:border-ring focus:outline-none';
  return (
    <div className="space-y-4">
      <p className="text-small text-fg-muted">You cannot change the price. If the customer wants a different {life ? 'sum assured' : 'sum insured'}, record it here, then ask for a re-quote: the underwriter prices it again.</p>
      {error && <p role="alert" className="text-small text-danger">{error}</p>}
      <label className="block"><span className="mb-1 block text-small font-medium text-fg">New {life ? 'sum assured' : 'sum insured'} (now {formatINR(current)})</span>
        <input value={value} onChange={(e) => setValue(e.target.value)} inputMode="numeric" className={field} /></label>
      <label className="block"><span className="mb-1 block text-small font-medium text-fg">Why</span><input value={reason} onChange={(e) => setReason(e.target.value)} className={field} /></label>
      <div className="flex gap-2"><Button loading={busy} disabled={!value.trim() || !reason.trim()} onClick={() => void save()}>Record the change</Button><Button variant="outline" onClick={onDone}>Cancel</Button></div>
    </div>
  );
}

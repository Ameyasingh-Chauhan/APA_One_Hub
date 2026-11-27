import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, FileSearch, HandHeart, Info, UserCog, XCircle } from 'lucide-react';
import { BusinessTypeBadge, ProductBadge, SlaChip } from '@/components/cases/CaseBits';
import { HitlGate, type ModifySpec } from '@/components/hitl/HitlGate';
import { MessageThread } from '@/components/messages/MessageThread';
import { IssuanceReview } from '@/components/policy/IssuanceReview';
import { PolicyCard } from '@/components/policy/PolicyCard';
import { PolicyIssue } from '@/components/policy/PolicyIssue';
import { CorePush } from '@/components/quote/CorePush';
import { QuoteOptions } from '@/components/quote/QuoteOptions';
import { RationaleDrawer } from '@/components/quote/RationaleDrawer';
import { OcrReview } from '@/components/review/OcrReview';
import { Badge, Button, Card, CopyRef, EmptyState, Skeleton, StatusPill, TabPanel, Tabs, Timeline, type TimelineItem } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { CaseDetailData, StartedRun } from '@/lib/caseTypes';
import { formatKES, formatRelative } from '@/lib/format';
import type { GateResult, GatesView } from '@/lib/gateTypes';
import type { QuoteOption, RiskBriefing as Briefing, UwOverview } from '@/lib/quoteTypes';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { AmendTermsPanel } from './AmendTermsPanel';
import { RiskBriefing } from './RiskBriefing';

const TABS = [{ id: 'pack', label: 'Broker\'s pack' }, { id: 'messages', label: 'Messages' }, { id: 'activity', label: 'Activity' }];

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="min-w-0"><dt className="text-caption text-fg-subtle">{label}</dt><dd className="truncate text-body font-medium text-fg">{children}</dd></div>;
}

/** The insurer's view of one case: the broker's pack, what stands out, the price, the AI briefing, and the decision (gate 4) with
 *  maker-checker. After the decision it shows the quote it produced and where that has got to. */
export function UwCasePanel({ caseId, onGone, onChanged }: { caseId: string; onGone: () => void; onChanged?: () => void }) {
  const detail = useApi<CaseDetailData>(`/cases/${encodeURIComponent(caseId)}`);
  const ov = useApi<UwOverview>(`/cases/${encodeURIComponent(caseId)}/underwriting`);
  const gatesApi = useApi<GatesView>(`/cases/${encodeURIComponent(caseId)}/gates`);
  const people = useApi<{ id: string; displayName: string }[]>('/underwriting/underwriters');
  const [tab, setTab] = useState('pack');
  const [brief, setBrief] = useState<Briefing | null>(null);
  const [briefing, setBriefing] = useState(false);
  const [why, setWhy] = useState<QuoteOption | null>(null);
  const [busy, setBusy] = useState(false);
  const [reassigning, setReassigning] = useState(false);
  const [issueRun, setIssueRun] = useState<StartedRun | null>(null);
  const { refetch: rd } = detail;
  const { refetch: ro } = ov;
  const { refetch: rg } = gatesApi;
  const refetch = useCallback(async () => { await Promise.all([rd(), ro(), rg()]); onChanged?.(); }, [rd, ro, rg, onChanged]);
  useEffect(() => setBrief(null), [caseId]);

  const d = detail.data;
  const o = ov.data;
  const gates = gatesApi.data;

  if (detail.error && !d) {
    return (
      <Card><EmptyState icon={<XCircle size={22} />} title="This case is not with you" body={detail.error.includes('submitted') ? 'It has gone back to the broker, or has not been submitted to underwriting.' : detail.error}
        action={<Button variant="outline" onClick={onGone}>Back to the workbench</Button>} /></Card>
    );
  }
  if (!d || !o || !gates) return <div className="space-y-3"><Skeleton className="h-16" /><Skeleton className="h-32" /><Skeleton className="h-64" /></div>;

  const c = d.case;
  const product = c.product;
  const status = c.status;
  const quote = [...d.quotes].reverse().find((q) => q.status !== 'superseded') ?? null;
  const g4 = gates.gates.find((g) => g.stage === 4);
  const checker = status === 'awaiting_checker';
  const recommended = (quote?.options ?? o.preview.options).find((x) => x.recommended);
  const risk = brief ?? o.risk;

  const act = async (path: string, ok: string) => {
    setBusy(true);
    try {
      await api.post(path);
      toast.success(ok);
      await refetch();
    } catch (e) {
      toast.error('That did not go through', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBusy(false);
    }
  };
  const reassign = async (userId: string) => {
    try {
      await api.post(`/cases/${caseId}/reassign`, { userId });
      toast.success('Reassigned');
      await refetch();
    } catch (e) {
      toast.error('Could not reassign', e instanceof ApiError ? e.message : 'Please try again.');
    }
  };
  const writeBriefing = async () => {
    setBriefing(true);
    try {
      setBrief(await api.post<Briefing>(`/cases/${caseId}/risk-summary`));
    } catch (e) {
      toast.error('The briefing could not be prepared', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBriefing(false);
    }
  };
  const decided = (r: GateResult) => {
    if (r.stage === 6) {
      if (r.run) setIssueRun(r.run);
      toast.success(r.decision === 'approve' ? 'Policy issued' : 'Regenerating the documents', r.decision === 'approve' ? 'The broker has the documents and the debit note.' : '');
      void refetch();
      return;
    }
    toast.success(r.decision === 'approve' ? (checker ? 'Approved as checker' : 'Accepted and priced') : 'Sent back', r.gates.gates.length === 0 ? 'The case has left your queue.' : '');
    if (r.gates.gates.length === 0) onGone();
    void refetch();
  };

  const modify: ModifySpec | undefined = status === 'underwriting_review' ? {
    title: 'Amend terms', label: 'Amend terms',
    render: (close) => <AmendTermsPanel caseId={caseId} product={product} amendments={o.amendments} options={o.preview.options} onSaved={() => void refetch()} onDone={close} />,
  } : undefined;

  const mc = o.preview.makerChecker;
  const gateSummary = (
    <div className="space-y-2 text-small text-fg-muted">
      {checker && g4?.makerChecker ? (
        <>
          <p><strong className="text-fg">{g4.makerChecker.makerName ?? 'The underwriter'}</strong> accepted this risk{g4.makerChecker.maker?.comment ? `: “${g4.makerChecker.maker.comment}”` : '.'} It needs a second pair of eyes because:</p>
          <ul className="list-disc pl-5">{g4.makerChecker.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
          {o.demoSameUserChecker && <p className="text-caption text-fg-subtle">Demo: the maker and the checker may be the same person. In production they are different people, and the audit trail records both.</p>}
        </>
      ) : (
        <>
          <p>Accepting prices the risk with the engine and issues the options to the broker. {recommended && <>At the current terms the recommended option is <strong className="text-fg">{formatKES(recommended.breakdown.totalPayable)}</strong>.</>}</p>
          {mc?.required && <p className="flex items-start gap-2 text-warn"><AlertTriangle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />This will need a checker: {mc.reasons.join('; ')}.</p>}
        </>
      )}
    </div>
  );

  return (
    <div className="space-y-4">
      {/* header strip */}
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2"><h2 className="text-h2 font-semibold text-fg">{d.customer.fullName}</h2><ProductBadge product={product} /><BusinessTypeBadge type={c.businessType} /><StatusPill status={status} /><SlaChip sla={d.sla} /></div>
            <p className="mt-1 flex flex-wrap items-center gap-x-3 text-small text-fg-subtle"><CopyRef value={c.id} /><span>from {d.organisation?.name ?? 'the broker'}</span>
              {o.assignedTo ? <span>· picked up by <strong className="text-fg-muted">{o.assignedTo}</strong></span> : <span>· not picked up</span>}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {status === 'underwriting_pool' && <Button leftIcon={<HandHeart size={16} />} loading={busy} onClick={() => void act(`/cases/${caseId}/pickup`, 'Picked up')}>Pick up</Button>}
            {['underwriting_review', 'awaiting_checker'].includes(status) && (
              reassigning ? (
                <select aria-label="Hand to" defaultValue="" className="h-9 rounded-input border border-border-strong bg-surface px-2 text-small"
                  onChange={(e) => { if (e.target.value) { setReassigning(false); void reassign(e.target.value); } }}>
                  <option value="" disabled>Hand to…</option>{people.data?.filter((p) => p.id !== o.assignedToId).map((p) => <option key={p.id} value={p.id}>{p.displayName}</option>)}
                </select>
              ) : <Button variant="ghost" size="sm" leftIcon={<UserCog size={15} />} onClick={() => setReassigning(true)}>Reassign</Button>
            )}
          </div>
        </div>
        <dl className="mt-4 grid gap-x-6 gap-y-3 sm:grid-cols-2 xl:grid-cols-4">
          <Fact label={product === 'LIFE' ? 'Plan' : 'Vehicle'}>{product === 'LIFE' ? (c.life?.planType ? String(c.life.planType).replace('_', ' ') : '—') : [c.vehicle.registrationNo, c.vehicle.make, c.vehicle.model].filter(Boolean).join(' ') || '—'}</Fact>
          <Fact label={product === 'LIFE' ? 'Sum assured' : 'Sum insured'}>{formatKES(Number(c.requestedCover.sumInsured ?? c.life?.sumAssured ?? 0))}</Fact>
          <Fact label="Premium at current terms">{recommended ? formatKES(recommended.breakdown.totalPayable) : <span className="text-fg-subtle">{o.preview.message ?? 'Not priced yet'}</span>}</Fact>
          <Fact label="Extraction confidence">{d.extraction ? `${Math.round(d.extraction.overallConfidence * 100)}%` : '—'}</Fact>
        </dl>
      </Card>

      {(o.referral || o.requote) && ['underwriting_review', 'underwriting_pool'].includes(status) && (
        <div role="status" className="rounded-card border border-info bg-info-soft p-4 text-small">
          <p className="flex items-center gap-2 font-semibold text-fg"><Info size={16} aria-hidden="true" />{o.requote ? 'The broker asked for a re-quote' : 'Back from the broker after your question'}</p>
          <p className="mt-1 text-fg-muted">{(o.requote ?? o.referral)?.comment}</p>
          {o.requote && o.requote.changes.length > 0 && <ul className="mt-1 list-disc pl-5 text-fg-muted">{o.requote.changes.map((x) => <li key={x.path}>{x.path}: {String(x.before ?? '—')} to {String(x.after)}. {x.reason}</li>)}</ul>}
        </div>
      )}

      {/* signals */}
      {o.signals.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2" aria-label="Signals">
          {o.signals.map((s, i) => (
            <li key={`${s.title}-${i}`} className={`flex items-start gap-3 rounded-card border p-3 ${s.tone === 'danger' ? 'border-danger bg-danger-soft' : s.tone === 'warn' ? 'border-warn bg-warn-soft' : 'border-ok bg-ok-soft'}`}>
              {s.tone === 'ok' ? <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-ok" aria-hidden="true" /> : <AlertTriangle size={18} className={`mt-0.5 shrink-0 ${s.tone === 'danger' ? 'text-danger' : 'text-warn'}`} aria-hidden="true" />}
              <span className="min-w-0 text-small"><span className="block font-semibold text-fg">{s.title}</span><span className="text-fg-muted">{s.detail}</span></span>
            </li>
          ))}
        </ul>
      )}

      {/* validation grid */}
      {c.validation && (
        <Card title="Validation" subtitle={`${Math.round(c.validation.completeness * 100)}% complete`}>
          <ul className="grid gap-2 sm:grid-cols-2" aria-label="Validation checks">
            {c.validation.businessRules.filter((r) => r.severity !== 'info' || r.pass).map((r) => (
              <li key={r.rule + r.label} className="flex items-start gap-2 text-small">
                {r.pass === true ? <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-ok" aria-label="Passed" /> : <XCircle size={16} className={`mt-0.5 shrink-0 ${r.severity === 'blocker' ? 'text-danger' : 'text-warn'}`} aria-label="Failed" />}
                <span><span className="text-fg">{r.label ?? r.rule.replace(/_/g, ' ')}</span>{r.detail && <span className="block text-caption text-fg-subtle">{r.detail}</span>}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <RiskBriefing briefing={risk} product={product} loading={briefing} onGenerate={() => void writeBriefing()} />

      {/* the price */}
      {quote ? (
        <Card title={quote.status === 'pending_checker' ? 'Quote waiting for a checker' : quote.status === 'issued' ? 'Quote issued to the broker' : quote.status === 'sent_to_customer' ? 'Quote sent to the customer' : 'Quote'}
          subtitle={`${quote.id} · valid until ${quote.validUntil ?? '—'} · rule book ${quote.ruleBookVersion ?? '—'}`} actions={<Badge tone={quote.amended ? 'info' : 'neutral'}>{quote.amended ? 'Terms amended' : 'Standard terms'}</Badge>}>
          <QuoteOptions quote={quote} product={product} internal onWhy={setWhy} />
        </Card>
      ) : o.preview.ok ? (
        <Card title="Price at the current terms" subtitle={`Worked out by the engine from rule book ${o.preview.ruleBookVersion}. It moves as you amend terms. Nothing is issued until you accept.`}>
          <QuoteOptions quote={{ options: o.preview.options, customerDecision: null }} product={product} internal />
        </Card>
      ) : (
        <Card title="Price"><p className="flex items-start gap-2 text-small text-warn"><AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden="true" />This cannot be priced yet: {o.preview.message}</p></Card>
      )}

      {/* the pack */}
      <Tabs label="The pack" value={tab} onChange={setTab} items={TABS} />
      <TabPanel id="pack" value={tab}>
        {d.extraction ? <OcrReview data={d} onChanged={() => void refetch()} readOnly compact /> : <Card><EmptyState icon={<FileSearch size={22} />} title="Nothing extracted" body="The broker has not read the documents." /></Card>}
      </TabPanel>
      <TabPanel id="messages" value={tab}>
        <Card title="Conversation with the broker" subtitle="Ask a question or answer one. Only you and the broker see this."><MessageThread caseId={caseId} channel="insurer" placeholder="Write to the broker…" emptyText="No messages yet." /></Card>
      </TabPanel>
      <TabPanel id="activity" value={tab}>
        <Card title="Activity"><Timeline items={[...c.timeline].reverse().map((t, i): TimelineItem => ({ id: `${t.at}-${i}`, at: t.at, title: t.label, tone: t.event.includes('fail') || t.event.includes('reject') ? 'danger' : 'neutral' }))} /></Card>
      </TabPanel>

      <CorePush data={d} onChanged={() => void refetch()} />
      {status === 'generating_policy' && <PolicyIssue data={d} start={issueRun} onChanged={() => void refetch()} />}
      {status === 'issuance_review' && <IssuanceReview caseId={caseId} gates={gates} onChanged={() => void refetch()} onDecided={decided} />}
      {['payment_pending', 'policy_active'].includes(status) && <PolicyCard caseId={caseId} />}

      {/* the decision */}
      {g4 && ['underwriting_review', 'awaiting_checker'].includes(status) && (
        <HitlGate caseId={caseId} gate={g4} summary={gateSummary} modify={modify} onDecided={decided} onChanged={() => void refetch()}
          approveLabel={checker ? 'Approve as checker' : 'Accept and price it'} rejectLabel={checker ? 'Return to the maker' : 'Refer or decline'}
          rejectPrompt={checker ? 'What does the maker need to look at again?' : 'What is the question for the broker, or why are you declining?'}
          rejectOptions={checker
            ? [{ id: 'return', label: 'Return to the underwriter', hint: 'The quote is withdrawn and the case goes back for another look.', confirm: 'Return it' }]
            : [{ id: 'refer', label: 'Request information', hint: 'It goes back to the broker with your question. They answer and resubmit.', confirm: 'Send it back to the broker' },
              { id: 'decline', label: 'Decline the risk', hint: 'The case ends here and the broker is told why.', confirm: 'Decline it' }]} />
      )}
      {g4 && !['underwriting_review', 'awaiting_checker', 'underwriting_pool'].includes(status) && (g4.status === 'approved' || g4.status === 'rejected') && (
        <HitlGate caseId={caseId} gate={g4} onDecided={decided} onChanged={() => void refetch()} />
      )}
      {status === 'underwriting_pool' && <Card><p className="flex items-center gap-2 text-small text-fg-muted"><Info size={15} aria-hidden="true" />Pick the case up to decide on it. {formatRelative(c.updatedAt) && `Waiting since ${formatRelative(c.updatedAt)}.`}</p></Card>}

      {quote && <RationaleDrawer quoteId={quote.id} option={why} product={product} onClose={() => setWhy(null)} />}
    </div>
  );
}

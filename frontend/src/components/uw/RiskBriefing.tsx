import { AlertTriangle, BadgeCheck, Brain, ShieldQuestion } from 'lucide-react';
import { Badge, Button, Card, Skeleton, Spinner } from '@/components/ui';
import { RuleChip } from '@/components/quote/RationaleDrawer';
import type { ProductId } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { formatRelative } from '@/lib/format';
import type { RiskBriefing as Briefing } from '@/lib/quoteTypes';

const SEV: Record<string, string> = { none: 'bg-ok-soft text-ok', low: 'bg-ok-soft text-ok', medium: 'bg-warn-soft text-warn', high: 'bg-danger-soft text-danger', blocking: 'bg-danger-soft text-danger' };
const BAND: Record<string, string> = { low: 'bg-ok', moderate: 'bg-info', elevated: 'bg-warn', high: 'bg-danger' };
const REC: Record<string, string> = { accept: 'Accept', accept_with_amendments: 'Accept with amendments', refer: 'Refer', request_information: 'Request information', decline: 'Decline' };

/** The underwriter's briefing, written by the model from the pack and the rule book. It is labelled as a suggestion, shows its
 *  working (every finding cites a rule that can be read), and says what it could not see. It never decides anything. */
export function RiskBriefing({ briefing, product, loading, onGenerate }: { briefing: Briefing | null; product: ProductId; loading: boolean; onGenerate: () => void }) {
  return (
    <Card title="Risk briefing" subtitle="AI-prepared summary. Verify against the documents."
      actions={<Button size="sm" variant="outline" leftIcon={loading ? <Spinner size={14} /> : <Brain size={14} />} onClick={onGenerate} disabled={loading}>{briefing ? 'Write it again' : 'Prepare the briefing'}</Button>}>
      {loading && !briefing && <div className="space-y-2" aria-busy="true"><p className="text-small text-fg-muted">Reading the pack against the rule book…</p><Skeleton className="h-16" /><Skeleton className="h-24" /></div>}
      {!briefing && !loading && <p className="text-small text-fg-subtle">Not prepared yet. It reads the proposal, the verified data and the rule book, and gives you what to think about. The decision is yours.</p>}
      {briefing && (
        <div className="space-y-4">
          {briefing.source === 'fallback' && (
            <p className="flex items-start gap-2 rounded-input border border-warn bg-warn-soft px-3 py-2 text-small text-fg"><AlertTriangle size={15} className="mt-0.5 shrink-0 text-warn" aria-hidden="true" />The AI was not available, so this is only the rule check.</p>
          )}
          <p className="text-body text-fg">{briefing.summary}</p>
          {briefing.recommendation && (
            <div className="flex flex-wrap items-center gap-3 rounded-input border border-border bg-surface-2 px-3 py-2.5">
              <span className="text-small text-fg-muted">The briefing suggests</span><Badge tone="info">{REC[briefing.recommendation] ?? briefing.recommendation}</Badge>
              <span className="text-caption text-fg-subtle">A suggestion, not a decision.</span>
              {briefing.scoring && (
                <span className="ml-auto flex items-center gap-2 text-small"><span className="text-fg-subtle">Risk</span>
                  <span className="relative h-2 w-24 overflow-hidden rounded-full bg-border" aria-hidden="true"><span className={cn('absolute inset-y-0 left-0 rounded-full', BAND[briefing.scoring.band] ?? 'bg-info')} style={{ width: `${Math.min(100, briefing.scoring.riskScore)}%` }} /></span>
                  <strong className="tabular text-fg">{Math.round(briefing.scoring.riskScore)}</strong><span className="text-fg-muted">{briefing.scoring.band}</span></span>
              )}
            </div>
          )}
          {briefing.recommendationReasoning && <p className="text-small text-fg-muted">{briefing.recommendationReasoning}</p>}
          {briefing.findings.length > 0 && (
            <ul className="space-y-2" aria-label="Findings">
              {briefing.findings.map((f, i) => (
                <li key={`${f.dimension}-${i}`} className="rounded-input border border-border p-3">
                  <p className="flex flex-wrap items-center gap-2 text-small font-semibold text-fg">{f.dimension.replace(/_/g, ' ')}<span className={cn('rounded-full px-2 py-0.5 text-caption font-semibold', SEV[f.severity] ?? 'bg-surface-2 text-fg-muted')}>{f.severity}</span></p>
                  <p className="mt-1 text-small text-fg-muted">{f.finding}</p>
                  {f.implication && <p className="mt-1 text-small text-fg">{f.implication}</p>}
                  {f.evidence.length > 0 && <ul className="mt-1 list-disc pl-5 text-caption text-fg-subtle">{f.evidence.map((e) => <li key={e}>{e}</li>)}</ul>}
                  {f.ruleIds.length > 0 && <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-caption text-fg-subtle">Rules: {f.ruleIds.map((r) => <RuleChip key={r} id={r} product={product} />)}</p>}
                </li>
              ))}
            </ul>
          )}
          <div className="grid gap-3 sm:grid-cols-2">
            {briefing.positiveFactors.length > 0 && <List title="In its favour" items={briefing.positiveFactors} tone="ok" />}
            {briefing.informationToRequest.length > 0 && <List title="Ask the broker for" items={briefing.informationToRequest} tone="warn" />}
            {briefing.questionsForUnderwriter.length > 0 && <List title="For you to judge" items={briefing.questionsForUnderwriter} />}
            {briefing.suggestedAmendments.length > 0 && <List title="Possible amendments" items={briefing.suggestedAmendments.map((a) => `${a.field}: ${a.currentValue ?? '—'} to ${a.suggestedValue ?? '—'}. ${a.reason}${a.premiumImpact ? ` (${a.premiumImpact})` : ''}`)} />}
          </div>
          {briefing.limitationsOfThisAssessment.length > 0 && (
            <div className="rounded-input border border-warn bg-warn-soft p-3 text-small"><p className="flex items-center gap-1.5 font-semibold text-fg"><ShieldQuestion size={15} aria-hidden="true" />What this briefing could not see</p>
              <ul className="mt-1 list-disc pl-5 text-fg-muted">{briefing.limitationsOfThisAssessment.map((l) => <li key={l}>{l}</li>)}</ul></div>
          )}
          <p className="flex flex-wrap items-center gap-2 text-caption text-fg-subtle">
            {briefing.source === 'vertex' ? <><Badge tone={briefing.rationaleStatus === 'verified' ? 'ok' : 'warn'}>{briefing.rationaleStatus === 'verified' ? <><BadgeCheck size={11} aria-hidden="true" />Verified</> : 'Unverified'}</Badge>AI · {briefing.model}</> : 'Written without AI'}
            {briefing.generatedAt && <span>· {formatRelative(briefing.generatedAt)}</span>}
          </p>
        </div>
      )}
    </Card>
  );
}

function List({ title, items, tone }: { title: string; items: string[]; tone?: 'ok' | 'warn' }) {
  return (
    <div className={cn('rounded-input border p-3', tone === 'ok' ? 'border-ok bg-ok-soft' : tone === 'warn' ? 'border-warn bg-warn-soft' : 'border-border')}>
      <p className="text-small font-semibold text-fg">{title}</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-small text-fg-muted">{items.map((i) => <li key={i}>{i}</li>)}</ul>
    </div>
  );
}

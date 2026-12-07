import { useEffect, useState } from 'react';
import { AlertTriangle, BadgeCheck, Info, ShieldQuestion } from 'lucide-react';
import { Badge, Button, Drawer, Skeleton, Spinner } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { ProductId } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { formatINR } from '@/lib/format';
import type { QuoteOption, RationaleResult, RuleText } from '@/lib/quoteTypes';

export function RuleChip({ id, product }: { id: string; product: ProductId }) {
  const [open, setOpen] = useState(false);
  const [rule, setRule] = useState<RuleText | null>(null);
  const [failed, setFailed] = useState(false);
  const toggle = async () => {
    setOpen((o) => !o);
    if (rule || failed) return;
    try {
      const r = await api.get<{ rules: RuleText[] }>(`/rules/lookup?ids=${encodeURIComponent(id)}&product=${product}`);
      if (r.rules[0]) setRule(r.rules[0]);
      else setFailed(true);
    } catch {
      setFailed(true);
    }
  };
  return (
    <span className="inline-block">
      <button type="button" onClick={() => void toggle()} aria-expanded={open}
        className="rounded bg-surface-2 px-1.5 py-0.5 font-mono text-caption text-fg-muted hover:bg-surface-3 hover:text-fg">{id}</button>
      {open && (
        <span className="mt-1 block max-w-md rounded-input border border-border bg-surface px-2.5 py-2 text-caption text-fg-muted">
          {rule ? <><span className="block text-fg">{rule.statement}</span><span className="mt-1 block text-fg-subtle">{rule.source}</span></> : failed ? 'That rule could not be loaded.' : 'Loading…'}
        </span>
      )}
    </span>
  );
}

/** "Why this premium?" The model's independent derivation from the rule book, with every step citing a rule that can be read,
 *  and the portal's own line-by-line comparison with the engine. A difference is shown as the control doing its job. */
export function RationaleDrawer({ quoteId, option, product, onClose }: { quoteId: string; option: QuoteOption | null; product: ProductId; onClose: () => void }) {
  const [res, setRes] = useState<RationaleResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const id = option?.id;

  const load = async (force = false) => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      setRes(await api.post<RationaleResult>(`/quotes/${quoteId}/options/${id}/rationale${force ? '?force=true' : ''}`));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The check could not be run. Try again.');
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    setRes(null);
    if (id) void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, quoteId]);

  return (
    <Drawer open={!!option} onClose={onClose} width="lg" title={option ? `Why ${formatINR(option.breakdown.totalPayable)}?` : ''}
      description={option ? `${option.name}. The engine's figure is what is charged; this is an independent re-derivation from the rule book.` : undefined}>
      {loading && !res && (
        <div className="space-y-3" aria-busy="true">
          <p className="flex items-center gap-2 text-small text-fg-muted"><Spinner size={16} />Working the premium out again from the rules, without being shown the answer…</p>
          <Skeleton className="h-24" /><Skeleton className="h-40" />
        </div>
      )}
      {error && <p role="alert" className="rounded-input border border-danger bg-danger-soft px-3 py-2 text-small text-danger">{error} <button type="button" className="font-semibold underline" onClick={() => void load()}>Retry</button></p>}
      {res && option && (
        <div className="space-y-5">
          {(res.status === 'unavailable' || res.status === 'off') && (
            <div className="flex items-start gap-2 rounded-input border border-border bg-surface-2 px-3 py-2.5 text-small text-fg-muted">
              <Info size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
              <div><p className="font-semibold text-fg">The independent check was not available</p><p>{res.message}</p>
                <Button size="sm" variant="outline" className="mt-2" onClick={() => void load(true)} loading={loading}>Try again</Button></div>
            </div>
          )}
          {res.reconciliation && (
            <section aria-label="Reconciliation">
              <p className={cn('flex items-center gap-2 rounded-input border px-3 py-2 text-small font-semibold',
                res.reconciliation.status === 'agreed' ? 'border-ok bg-ok-soft text-ok' : 'border-warn bg-warn-soft text-warn')}>
                {res.reconciliation.status === 'agreed' ? <BadgeCheck size={18} aria-hidden="true" /> : <AlertTriangle size={18} aria-hidden="true" />}
                {res.reconciliation.status === 'agreed' ? (res.reconciliation.roundingOnly ? 'The independent derivation matches the engine, apart from rounding' : 'The independent derivation matches the engine to the rupee') : 'The two calculations disagree'}
                <Badge tone={res.status === 'verified' ? 'ok' : 'warn'} className="ml-auto">{res.status === 'verified' ? 'Verified' : res.status === 'differs' ? 'Differs' : 'Unverified'}</Badge>
              </p>
              <p className="mt-1.5 text-caption text-fg-subtle">{res.reconciliation.summary}{res.reconciliation.status === 'differs' && ' Neither figure is hidden: the engine\'s is what is charged, and the underwriter decides what to do about the difference.'}</p>
              <table className="mt-2 w-full text-small">
                <thead><tr className="text-left text-caption text-fg-subtle"><th className="py-1 font-medium">Line</th><th className="py-1 text-right font-medium">Engine</th><th className="py-1 text-right font-medium">Independent</th><th className="py-1 text-right font-medium" /></tr></thead>
                <tbody>{res.reconciliation.lines.map((l) => (
                  <tr key={l.line} className={cn('border-t border-border', !l.agreed && 'bg-warn-soft')}>
                    <td className="py-1.5 text-fg-muted">{l.label}</td><td className="tabular py-1.5 text-right text-fg">{formatINR(l.engine)}</td>
                    <td className="tabular py-1.5 text-right text-fg">{l.model === null ? '—' : formatINR(l.model)}</td>
                    <td className="py-1.5 text-right text-caption">{l.agreed ? <span className="text-ok">{l.rounding ? `rounding (${l.difference && l.difference > 0 ? '+' : ''}${l.difference})` : 'agrees'}</span> : <span className="text-warn">{l.difference && l.difference > 0 ? '+' : ''}{l.difference}</span>}</td>
                  </tr>))}</tbody>
              </table>
            </section>
          )}
          {res.rationale && res.rationale.length > 0 && (
            <section aria-label="The working">
              <h3 className="text-h3 font-semibold text-fg">The working</h3>
              <ol className="mt-2 space-y-3">
                {res.rationale.map((s) => (
                  <li key={s.step} className="rounded-input border border-border p-3">
                    <p className="flex items-start gap-2 text-small font-semibold text-fg"><span className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-surface-2 text-caption">{s.step}</span>{s.claim}</p>
                    <p className="mt-1 text-small text-fg-muted">{s.working}</p>
                    <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-caption text-fg-subtle">Rules: {s.ruleIds.map((r) => <RuleChip key={r} id={r} product={product} />)}</p>
                  </li>
                ))}
              </ol>
            </section>
          )}
          {((res.assumptions?.length ?? 0) > 0 || (res.warnings?.length ?? 0) > 0 || (res.rulesNotCovered?.length ?? 0) > 0) && (
            <section className="rounded-input border border-warn bg-warn-soft p-3 text-small">
              <p className="flex items-center gap-1.5 font-semibold text-fg"><ShieldQuestion size={16} aria-hidden="true" />Things to know</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5 text-fg-muted">
                {[...(res.assumptions ?? []), ...(res.warnings ?? []), ...(res.rulesNotCovered ?? []).map((r) => `No rule covers: ${r}`)].map((t) => <li key={t}>{t}</li>)}
              </ul>
            </section>
          )}
          {res.status !== 'unavailable' && res.status !== 'off' && (
            <p className="text-caption text-fg-subtle">AI · {res.model ?? 'model'} · rule book {res.ruleBookVersion ?? '—'}{res.latencyMs ? ` · ${(res.latencyMs / 1000).toFixed(1)} s` : ''}</p>
          )}
        </div>
      )}
    </Drawer>
  );
}

import { useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import { Badge, Button } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { ProductId } from '@/lib/caseTypes';
import { label } from '@/components/quote/QuoteOptions';
import type { Amendments, QuoteOption } from '@/lib/quoteTypes';
import { toast } from '@/store/toast';

type Change = { path: string; before?: unknown; after: unknown; reason: string };

/** Amend terms: an added loading, an excess or limit changed, a condition added. Every change needs a reason, is recorded on the
 *  gate with that reason, makes the case need a checker, and shows up in the price as soon as it is saved. */
export function AmendTermsPanel({ caseId, product, amendments, options, onSaved, onDone }: {
  caseId: string;
  product: ProductId;
  amendments: Amendments;
  options: QuoteOption[];
  onSaved: () => void;
  onDone: () => void;
}) {
  const first = options[0];
  const excessKeys = Object.keys(first?.excesses ?? {});
  const limitKeys = Object.keys(first?.limits ?? {});
  const [loading, setLoading] = useState(String(amendments.loadingPct ?? ''));
  const [loadingReason, setLoadingReason] = useState(amendments.loadingReason ?? '');
  const [exKey, setExKey] = useState(excessKeys[0] ?? '');
  const [exVal, setExVal] = useState('');
  const [exReason, setExReason] = useState('');
  const [limKey, setLimKey] = useState(limitKeys[0] ?? '');
  const [limVal, setLimVal] = useState('');
  const [limReason, setLimReason] = useState('');
  const [clause, setClause] = useState('');
  const [clauseReason, setClauseReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async (changes: Change[], okMsg: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/cases/${caseId}/gates/4/modify`, { changes });
      toast.success('Recorded', okMsg);
      onSaved();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'That was not saved. Please try again.');
    } finally {
      setBusy(false);
    }
  };
  const field = 'h-10 w-full rounded-input border border-border-strong bg-surface px-3 text-body text-fg focus:border-ring focus:outline-none';
  const reasonField = (v: string, set: (s: string) => void) => <input value={v} onChange={(e) => set(e.target.value)} placeholder="Reason (required)" className={field} aria-label="Reason" />;

  return (
    <div className="space-y-6">
      {error && <p role="alert" className="rounded-input border border-danger bg-danger-soft px-3 py-2 text-small text-danger">{error}</p>}

      <section>
        <h3 className="text-small font-semibold text-fg">Premium loading</h3>
        <p className="text-caption text-fg-subtle">Up to 100% of the basic premium, shown as its own line (ALL-UW-LOAD-01).</p>
        <div className="mt-2 grid gap-2 sm:grid-cols-[110px_1fr_auto]">
          <label><span className="sr-only">Loading percent</span><input value={loading} onChange={(e) => setLoading(e.target.value)} inputMode="decimal" placeholder="%" className={field} /></label>
          {reasonField(loadingReason, setLoadingReason)}
          <Button size="md" loading={busy} disabled={!loading || !loadingReason.trim()}
            onClick={() => void save([{ path: 'loading', before: amendments.loadingPct, after: Number(loading), reason: loadingReason.trim() }], `Loading of ${loading}% added`)}>Apply</Button>
        </div>
        {amendments.loadingPct != null && (
          <p className="mt-1.5 flex items-center gap-2 text-small text-fg-muted"><Badge tone="info">{amendments.loadingPct}% now</Badge>{amendments.loadingReason}
            <button type="button" className="text-danger underline" onClick={() => void save([{ path: 'loading', before: amendments.loadingPct, after: '', reason: 'Loading removed' }], 'Loading removed')}>Remove</button></p>
        )}
      </section>

      {excessKeys.length > 0 && (
        <section>
          <h3 className="text-small font-semibold text-fg">Excess</h3>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            <select value={exKey} onChange={(e) => setExKey(e.target.value)} className={field} aria-label="Which excess">{excessKeys.map((k) => <option key={k} value={k}>{label(k)}</option>)}</select>
            <input value={exVal} onChange={(e) => setExVal(e.target.value)} placeholder={`Now: ${String(first?.excesses[exKey] ?? '')}`} className={field} aria-label="New excess wording" />
            {reasonField(exReason, setExReason)}
            <Button loading={busy} disabled={!exVal.trim() || !exReason.trim()}
              onClick={() => void save([{ path: `excess:${exKey}`, before: first?.excesses[exKey], after: exVal.trim(), reason: exReason.trim() }], `${label(exKey)} changed`)}>Apply</Button>
          </div>
        </section>
      )}

      {limitKeys.length > 0 && (
        <section>
          <h3 className="text-small font-semibold text-fg">{product === 'LIFE' ? 'Benefit' : 'Limit'}</h3>
          <div className="mt-2 grid gap-2 sm:grid-cols-2">
            <select value={limKey} onChange={(e) => setLimKey(e.target.value)} className={field} aria-label="Which limit">{limitKeys.map((k) => <option key={k} value={k}>{label(k)}</option>)}</select>
            <input value={limVal} onChange={(e) => setLimVal(e.target.value)} placeholder={`Now: ${String(first?.limits[limKey] ?? '')}`} className={field} aria-label="New limit" />
            {reasonField(limReason, setLimReason)}
            <Button loading={busy} disabled={!limVal.trim() || !limReason.trim()}
              onClick={() => void save([{ path: `limit:${limKey}`, before: first?.limits[limKey], after: Number.isNaN(Number(limVal)) ? limVal.trim() : Number(limVal), reason: limReason.trim() }], `${label(limKey)} changed`)}>Apply</Button>
          </div>
        </section>
      )}

      <section>
        <h3 className="text-small font-semibold text-fg">Added condition</h3>
        <div className="mt-2 grid gap-2">
          <input value={clause} onChange={(e) => setClause(e.target.value)} placeholder="e.g. The tracker must stay active" className={field} aria-label="Condition" />
          <div className="grid gap-2 sm:grid-cols-[1fr_auto]">{reasonField(clauseReason, setClauseReason)}
            <Button loading={busy} leftIcon={<Plus size={15} />} disabled={!clause.trim() || !clauseReason.trim()}
              onClick={() => void save([{ path: `clause:${amendments.clauses.length + 1}`, after: clause.trim(), reason: clauseReason.trim() }], 'Condition added')}>Add</Button></div>
        </div>
        {amendments.clauses.length > 0 && (
          <ul className="mt-2 space-y-1">{amendments.clauses.map((c, i) => (
            <li key={c.text} className="flex items-center justify-between gap-2 rounded-input bg-surface-2 px-3 py-1.5 text-small"><span>{c.text}<span className="block text-caption text-fg-subtle">{c.reason}</span></span>
              <button type="button" aria-label={`Remove ${c.text}`} className="text-danger" onClick={() => void save([{ path: `clause:${i + 1}`, after: '', reason: 'Condition removed' }], 'Condition removed')}><Trash2 size={14} /></button></li>
          ))}</ul>
        )}
      </section>
      <div className="flex gap-2 border-t border-border pt-4"><Button onClick={onDone}>Done</Button>
        <p className="self-center text-caption text-fg-subtle">Any amendment sends the case to a checker when you accept.</p></div>
    </div>
  );
}

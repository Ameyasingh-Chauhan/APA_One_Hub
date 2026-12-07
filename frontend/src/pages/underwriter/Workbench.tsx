import { useEffect, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ClipboardList, Inbox } from 'lucide-react';
import { ProductBadge, SlaChip } from '@/components/cases/CaseBits';
import { UwCasePanel } from '@/components/uw/UwCasePanel';
import { Badge, Card, ConfidenceChip, EmptyState, NewBadge, Skeleton, StatusPill } from '@/components/ui';
import { cn } from '@/lib/cn';
import { formatINR } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { Pool, PoolItem } from '@/lib/quoteTypes';
import { useApi } from '@/lib/useApi';
import { PageHeader } from '../common/PageHeader';

const VIEWS = [{ id: 'pool', label: 'Pool' }, { id: 'mine', label: 'My cases' }, { id: 'all', label: 'All' }] as const;
const SORTS = [{ id: 'newest', label: 'Newest first' }, { id: 'sla', label: 'SLA' }, { id: 'confidence', label: 'Confidence' }, { id: 'value', label: 'Value' }, { id: 'age', label: 'Age' }];

function Row({ item, on, onPick }: { item: PoolItem; on: boolean; onPick: () => void }) {
  return (
    <li>
      <button type="button" onClick={onPick} aria-current={on ? 'true' : undefined}
        className={cn('w-full rounded-input border p-3 text-left transition-colors duration-150', on ? 'border-primary bg-primary-soft' : 'border-border hover:bg-surface-2')}>
        <span className="flex items-center justify-between gap-2"><span className="flex items-center gap-1.5"><span className="font-mono text-caption text-fg-muted">{item.id}</span><NewBadge at={item.updatedAt} /></span><SlaChip sla={item.sla} /></span>
        <span className="mt-1 block truncate font-medium text-fg">{item.customerName}</span>
        <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-caption text-fg-subtle">
          <ProductBadge product={item.product} />{item.subject}
        </span>
        <span className="mt-1.5 flex flex-wrap items-center gap-1.5">
          <StatusPill status={item.status} />{item.confidence !== null && <ConfidenceChip value={item.confidence} />}
          <span className="tabular text-caption text-fg-muted">{formatINR(item.value)}</span>
          {item.flags.map((f) => <Badge key={f} tone="warn">{f}</Badge>)}
        </span>
        {item.assignedTo && <span className="mt-1 block text-caption text-fg-subtle">With {item.assignedTo}</span>}
      </button>
    </li>
  );
}

/** The insurer's queue and the case being underwritten, side by side: the pool on the left (newest first by default, or by SLA,
 *  confidence, value or age), the case with its pack, price, briefing and decision on the right. `/underwriter/cases/:id` opens the same case. */
export default function Workbench() {
  const navigate = useNavigate();
  const params = useParams();
  const [search, setSearch] = useSearchParams();
  const ref = useEntrance<HTMLDivElement>();
  const selected = params.id ?? search.get('case');
  const [view, setView] = useState<'pool' | 'mine' | 'all'>('pool');
  const [sort, setSort] = useState('newest');
  const pool = useApi<Pool>(`/underwriting/pool?view=${view}&sort=${sort}`);
  const { refetch } = pool;

  // Opening a case from a notification or a link: show the list it belongs to.
  useEffect(() => {
    if (!selected || !pool.data) return;
    if (!pool.data.items.some((i) => i.id === selected) && view !== 'all') setView('all');
  }, [selected, pool.data, view]);

  const pick = (id: string) => (params.id ? navigate(`/underwriter/cases/${id}`) : setSearch({ case: id }, { replace: true }));
  const gone = () => {
    void refetch();
    if (params.id) navigate('/underwriter/underwriting', { replace: true });
    else setSearch({}, { replace: true });
  };
  const counts = pool.data?.counts;

  return (
    <div ref={ref}>
      <PageHeader title="Underwriting workbench" subtitle="Proposals the brokers have sent to APA. Pick one up, decide, and the broker gets the quote." />
      <div className="grid gap-4 xl:grid-cols-[340px_minmax(0,1fr)]">
        <aside aria-label="Queue" className="xl:sticky xl:top-20 xl:max-h-[calc(100vh-7rem)] xl:self-start xl:overflow-y-auto">
          <Card padded={false} data-enter>
            <div className="border-b border-border p-3">
              <div role="tablist" aria-label="Queue" className="flex gap-1">
                {VIEWS.map((v) => (
                  <button key={v.id} type="button" role="tab" aria-selected={view === v.id} onClick={() => setView(v.id)}
                    className={cn('h-8 flex-1 rounded-full px-2 text-small font-medium transition-colors', view === v.id ? 'bg-fg text-surface' : 'text-fg-muted hover:bg-surface-2')}>
                    {v.label} <span className="tabular opacity-70">{counts?.[v.id] ?? ''}</span>
                  </button>
                ))}
              </div>
              <label className="mt-2 flex items-center gap-2 text-caption text-fg-subtle">Sort by
                <select value={sort} onChange={(e) => setSort(e.target.value)} className="h-8 flex-1 rounded-input border border-border bg-surface px-2 text-small text-fg">
                  {SORTS.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
                </select></label>
            </div>
            <div className="p-2.5">
              {pool.error && <p role="alert" className="p-3 text-small text-danger">{pool.error} <button type="button" className="font-semibold underline" onClick={() => void refetch()}>Retry</button></p>}
              {pool.loading && !pool.data && [0, 1, 2].map((i) => <Skeleton key={i} className="mb-2 h-24" />)}
              {pool.data?.items.length === 0 && <EmptyState icon={<Inbox size={22} />} title={view === 'pool' ? 'Pool is empty' : 'Nothing here'} body={view === 'pool' ? 'New proposals from brokers appear here.' : 'Cases you pick up appear here.'} className="py-8" />}
              <ul className="space-y-2" aria-busy={pool.loading}>{pool.data?.items.map((i) => <Row key={i.id} item={i} on={i.id === selected} onPick={() => pick(i.id)} />)}</ul>
            </div>
          </Card>
        </aside>
        <section aria-label="Case" className="min-w-0">
          {selected ? <UwCasePanel key={selected} caseId={selected} onGone={gone} onChanged={() => void refetch()} />
            : <Card><EmptyState icon={<ClipboardList size={22} />} title="Choose a case" body="Select a proposal on the left to see the broker's pack, the price, and to decide." /></Card>}
        </section>
      </div>
    </div>
  );
}

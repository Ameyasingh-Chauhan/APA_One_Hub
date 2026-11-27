import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, FilePlus2, Inbox } from 'lucide-react';
import { ProductBadge } from '@/components/cases/CaseBits';
import { TrackerDots } from '@/components/customer/Tracker';
import { Badge, Button, Card, EmptyState, NewBadge, Skeleton, Tabs } from '@/components/ui';
import type { CaseList } from '@/lib/caseTypes';
import { formatRelative } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { useApi } from '@/lib/useApi';
import { PageHeader } from '../common/PageHeader';

type Item = CaseList['items'][number] & { customerStep?: { index: number; key: string; label: string }; outcome?: 'in_progress' | 'completed' | 'declined';
  customerAction?: string | null; stepCount?: number };

const TABS = [{ id: 'in_progress', label: 'In progress' }, { id: 'completed', label: 'Completed' }, { id: 'declined', label: 'Declined' }] as const;

/** The customer's applications (docs/06 §3): each card with the tracker inline, where it is in plain words, and the one action owed. */
export default function Applications() {
  const navigate = useNavigate();
  const ref = useEntrance<HTMLDivElement>();
  const [tab, setTab] = useState<string>('in_progress');
  const list = useApi<Omit<CaseList, 'items'> & { items: Item[] }>('/cases?pageSize=50&sort=updatedAt:desc');
  const all = list.data?.items ?? [];
  const items = all.filter((c) => (c.outcome ?? 'in_progress') === tab).sort((a, b) => Number(!!b.customerAction) - Number(!!a.customerAction));
  const counts = Object.fromEntries(TABS.map((t) => [t.id, all.filter((c) => (c.outcome ?? 'in_progress') === t.id).length]));

  return (
    <div ref={ref} className="mx-auto max-w-3xl">
      <PageHeader title="My applications" subtitle="Everything you have asked for, and where it has got to"
        actions={<Link to="/customer/buy"><Button leftIcon={<FilePlus2 size={16} />}>Buy or renew</Button></Link>} />
      <Tabs label="Applications" value={tab} onChange={setTab} className="mb-4" items={TABS.map((t) => ({ id: t.id, label: t.label, count: counts[t.id] || undefined }))} />
      {list.error && <Card><p role="alert" className="text-small text-danger">We couldn't load your applications. {list.error} <button type="button" className="font-semibold underline" onClick={() => void list.refetch()}>Try again</button></p></Card>}
      {list.loading && !list.data && <div className="space-y-3"><Skeleton className="h-28" /><Skeleton className="h-28" /></div>}
      {list.data && items.length === 0 && (
        <Card><EmptyState icon={<Inbox size={22} />} title={tab === 'in_progress' ? 'Nothing in progress' : tab === 'completed' ? 'No completed applications yet' : 'Nothing declined'}
          body={tab === 'in_progress' ? 'Start an application and your broker takes it from there.' : undefined}
          action={tab === 'in_progress' ? <Link to="/customer/buy"><Button>Buy insurance</Button></Link> : undefined} /></Card>
      )}
      <ul className="space-y-3">
        {items.map((c) => {
          const step = c.customerStep;
          const action = c.customerAction;
          return (
            <li key={c.id} data-enter>
              <button type="button" onClick={() => navigate(`/customer/applications/${c.id}`)}
                className="w-full rounded-card border border-border bg-surface p-4 text-left shadow-sm transition-[border-color,box-shadow] hover:border-border-strong hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
                <span className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex min-w-0 items-center gap-2"><ProductBadge product={c.product} /><span className="truncate font-semibold text-fg">{c.subject ?? 'Application'}</span><NewBadge at={c.updatedAt} label="Updated" /></span>
                  <Badge tone={c.outcome === 'declined' ? 'danger' : c.outcome === 'completed' ? 'ok' : action ? 'warn' : 'info'} dot>
                    {c.outcome === 'declined' ? 'Not taken forward' : step?.label ?? 'In progress'}</Badge>
                </span>
                <span className="mt-3 block"><TrackerDots total={c.stepCount ?? 7} current={Math.max(0, step?.index ?? 0)} closed={c.outcome === 'completed'} label={step?.label ?? 'Progress'} /></span>
                <span className="mt-2 flex flex-wrap items-center gap-x-3 text-small text-fg-subtle"><span className="font-mono text-caption">{c.id}</span><span>{c.businessType === 'renewal' ? 'Renewal' : 'New cover'}</span><span>updated {formatRelative(c.updatedAt)}</span></span>
                {action && <span className="mt-3 inline-flex items-center gap-1 text-small font-semibold text-primary-text">{action}<ArrowRight size={14} aria-hidden="true" /></span>}
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

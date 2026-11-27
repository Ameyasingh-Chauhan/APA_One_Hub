import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronRight, Download, FilePlus2, Inbox, Search } from 'lucide-react';
import { BusinessTypeBadge, ProductBadge, SlaChip, StageDots } from '@/components/cases/CaseBits';
import { Button, Card, ConfidenceChip, CopyRef, EmptyState, NewBadge, StatusPill, Table, type Column } from '@/components/ui';
import type { CaseList, CaseListItem } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { formatRelative } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { useApi } from '@/lib/useApi';
import { PageHeader } from '../common/PageHeader';

const VIEWS: { id: string; label: string; status?: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'needs', label: 'Needs me', status: 'submitted_to_broker,extracting,ocr_review,proposal_review,quote_review,issuance_review,payment_pending' },
  { id: 'customer', label: 'Awaiting customer', status: 'awaiting_customer_docs,awaiting_customer_quote' },
  { id: 'uw', label: 'With underwriter', status: 'underwriting_pool,underwriting_review,awaiting_checker' },
  { id: 'issued', label: 'Issued', status: 'policy_active' },
];
const PAGE_SIZE = 25;

const COLUMNS: Column<CaseListItem>[] = [
  { key: 'id', header: 'Reference', sortable: true, render: (c) => <span className="flex items-center gap-2 whitespace-nowrap"><CopyRef value={c.id} /><NewBadge at={c.updatedAt} /></span> },
  { key: 'customerName', header: 'Insured', render: (c) => <span className="font-medium">{c.customerName ?? '—'}</span> },
  { key: 'product', header: 'Insurance', hideOnMobile: true, render: (c) => <ProductBadge product={c.product} /> },
  { key: 'subject', header: 'Subject', render: (c) => <span className={c.product === 'LIFE' ? 'whitespace-nowrap text-small' : 'whitespace-nowrap font-mono text-small'}>{c.subject ?? '—'}</span> },
  { key: 'type', header: 'Type', hideOnMobile: true, render: (c) => <BusinessTypeBadge type={c.businessType} /> },
  { key: 'stage', header: 'Stage', hideOnMobile: true, render: (c) => <StageDots stage={c.stage} status={c.status} /> },
  { key: 'status', header: 'Status', sortable: true, render: (c) => <StatusPill status={c.status} /> },
  { key: 'confidence', header: 'Confidence', render: (c) => (c.confidence === null ? <span className="text-fg-subtle">—</span> : <ConfidenceChip value={c.confidence} />) },
  { key: 'sla', header: 'SLA', render: (c) => <SlaChip sla={c.sla} /> },
  { key: 'updatedAt', header: 'Updated', sortable: true, render: (c) => <span className="text-small text-fg-muted">{formatRelative(c.updatedAt)}</span> },
];

function toCsv(items: CaseListItem[]): string {
  const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const head = ['Reference', 'Insured', 'Insurance', 'Subject', 'Type', 'Status', 'Stage', 'Confidence', 'Updated'];
  return [head.map(esc).join(','), ...items.map((c) => [c.id, c.customerName, c.product, c.subject, c.businessType, c.status, c.stage,
    c.confidence === null ? '' : Math.round(c.confidence * 100) + '%', c.updatedAt].map(esc).join(','))].join('\n');
}

export default function Submissions() {
  const navigate = useNavigate();
  const ref = useEntrance<HTMLDivElement>();
  const [view, setView] = useState('all');
  const [q, setQ] = useState('');
  const [dq, setDq] = useState('');
  const [type, setType] = useState('');
  const [product, setProduct] = useState('');
  const [page, setPage] = useState(1);
  const [sort, setSort] = useState<{ key: string; dir: 'asc' | 'desc' }>({ key: 'updatedAt', dir: 'desc' });

  useEffect(() => {
    const id = window.setTimeout(() => { setDq(q.trim()); setPage(1); }, 300);
    return () => window.clearTimeout(id);
  }, [q]);

  const path = useMemo(() => {
    const p = new URLSearchParams({ page: String(page), pageSize: String(PAGE_SIZE), sort: `${sort.key}:${sort.dir}` });
    const status = VIEWS.find((v) => v.id === view)?.status;
    if (status) p.set('status', status);
    if (dq) p.set('q', dq);
    if (type) p.set('businessType', type);
    if (product) p.set('product', product);
    return `/cases?${p.toString()}`;
  }, [view, dq, type, product, page, sort]);
  const list = useApi<CaseList>(path);
  const data = list.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.pageSize)) : 1;

  const exportCsv = () => {
    if (!data) return;
    const url = URL.createObjectURL(new Blob([toCsv(data.items)], { type: 'text/csv' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `submissions-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div ref={ref}>
      <PageHeader title="Submissions" subtitle="Your working queue, Motor and Life" actions={
        <Link to="/broker/new-submission"><Button leftIcon={<FilePlus2 size={16} />}>New submission</Button></Link>} />
      <Card data-enter padded={false}>
        <div className="flex flex-wrap items-center gap-3 border-b border-border p-4">
          <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
            <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-fg-subtle" aria-hidden="true" />
            <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search submissions" placeholder="Reference, name or reg. no."
              className="h-10 w-full rounded-input border border-border-strong bg-surface pl-9 pr-3 text-body placeholder:text-fg-subtle focus:border-ring focus:outline-none" />
          </div>
          <div role="group" aria-label="Saved views" className="flex flex-wrap gap-1.5">
            {VIEWS.map((v) => (
              <button key={v.id} type="button" aria-pressed={view === v.id} onClick={() => { setView(v.id); setPage(1); }}
                className={cn('h-9 rounded-full border px-3 text-small font-medium transition-colors', view === v.id ? 'border-transparent bg-fg text-surface' : 'border-border text-fg-muted hover:bg-surface-2')}>
                {v.label}
              </button>
            ))}
          </div>
          <select aria-label="Insurance type" value={product} onChange={(e) => { setProduct(e.target.value); setPage(1); }}
            className="h-10 rounded-input border border-border-strong bg-surface px-3 text-small text-fg">
            <option value="">All insurance</option><option value="MOTOR_PRIVATE">Motor</option><option value="LIFE">Life</option>
          </select>
          <select aria-label="Business type" value={type} onChange={(e) => { setType(e.target.value); setPage(1); }}
            className="h-10 rounded-input border border-border-strong bg-surface px-3 text-small text-fg">
            <option value="">All types</option><option value="new_business">New business</option><option value="renewal">Renewal</option>
          </select>
          <Button variant="outline" size="sm" className="ml-auto" leftIcon={<Download size={15} />} onClick={exportCsv} disabled={!data || data.items.length === 0}>Export CSV</Button>
        </div>

        {list.error ? (
          <div role="alert" className="p-6 text-center text-small text-danger">{list.error}{' '}
            <button type="button" className="font-semibold underline" onClick={() => void list.refetch()}>Retry</button></div>
        ) : (
          <Table columns={COLUMNS} rows={data?.items ?? []} rowKey={(c) => c.id} loading={list.loading && !data} sort={sort}
            onSortChange={(s) => { setSort(s); setPage(1); }} onRowClick={(c) => navigate(`/broker/submissions/${c.id}`)}
            caption="Submissions" mobileTitle={(c) => c.id}
            empty={<EmptyState icon={<Inbox size={22} />} title="No submissions match" body="Try a different view or clear the search."
              action={<Button variant="outline" onClick={() => { setView('all'); setQ(''); setType(''); setProduct(''); }}>Clear filters</Button>} />} />
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-3 text-small text-fg-subtle">
          <span aria-live="polite">{data ? `${data.total} submission${data.total === 1 ? '' : 's'}${data.total ? ` · page ${data.page} of ${pages}` : ''}` : 'Loading…'}</span>
          <span className="flex gap-2">
            <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} leftIcon={<ChevronLeft size={15} />}>Previous</Button>
            <Button size="sm" variant="outline" disabled={page >= pages} onClick={() => setPage((p) => p + 1)} rightIcon={<ChevronRight size={15} />}>Next</Button>
          </span>
        </div>
      </Card>
    </div>
  );
}

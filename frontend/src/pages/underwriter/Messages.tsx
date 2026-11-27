/** The underwriter's conversations with the broker, one per case (the insurer channel). Pick a case to read and reply. */
import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ExternalLink, MessageSquare, Search } from 'lucide-react';
import { MessageThread } from '@/components/messages/MessageThread';
import { Card, CountBadge, EmptyState, Skeleton, StatusPill } from '@/components/ui';
import { cn } from '@/lib/cn';
import { formatRelative } from '@/lib/format';
import { useApi } from '@/lib/useApi';
import { PageHeader } from '../common/PageHeader';

interface ThreadRow { caseId: string; customerName: string | null; subject: string | null; product: string; status: string; count: number; unread: number; lastAt: string | null; lastBody: string | null; lastFromRole: string | null }

export default function UnderwriterMessages() {
  const [params, setParams] = useSearchParams();
  const sel = params.get('case');
  const [q, setQ] = useState('');
  const res = useApi<ThreadRow[]>('/reports/threads');
  const rows = useMemo(() => {
    const n = q.trim().toLowerCase();
    return (res.data ?? []).filter((r) => !n || `${r.caseId} ${r.customerName} ${r.subject}`.toLowerCase().includes(n));
  }, [res.data, q]);
  const active = res.data?.find((r) => r.caseId === sel) ?? null;

  return (
    <div>
      <PageHeader title="Messages" subtitle="Conversations with the broker on each case. The customer does not see these." />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
        <div className={cn('min-w-0', sel && 'hidden lg:block')}>
          <label className="relative mb-3 block">
            <span className="sr-only">Search conversations</span>
            <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-fg-subtle" aria-hidden="true" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Case, insured or vehicle"
              className="h-10 w-full rounded-input border border-border bg-surface pl-9 pr-3 text-small text-fg placeholder:text-fg-subtle focus:outline-none focus:ring-2 focus:ring-ring" />
          </label>
          {res.error && !res.data && <Card><p role="alert" className="text-small text-danger">{res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>}
          {!res.data && !res.error && <div className="space-y-2">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-16 rounded-card" />)}</div>}
          {res.data && !rows.length && <Card><EmptyState icon={<MessageSquare size={20} />} title="No cases with the insurer yet" className="py-8" /></Card>}
          <ul className="space-y-1.5">
            {rows.map((r) => (
              <li key={r.caseId}>
                <button type="button" onClick={() => setParams({ case: r.caseId })} aria-current={sel === r.caseId ? 'true' : undefined}
                  className={cn('w-full rounded-card border bg-surface px-3 py-2.5 text-left hover:bg-surface-2', sel === r.caseId ? 'border-primary' : 'border-border')}>
                  <span className="flex items-center justify-between gap-2">
                    <span className="truncate text-small font-semibold text-fg">{r.customerName ?? '—'} <span className="font-normal text-fg-subtle">· {r.subject}</span></span>
                    {r.unread > 0 ? <CountBadge count={r.unread} label="unread" /> : r.lastAt && <span className="shrink-0 text-caption text-fg-subtle">{formatRelative(r.lastAt)}</span>}
                  </span>
                  <span className="mt-0.5 block truncate text-caption text-fg-subtle">{r.lastBody ? `${r.lastFromRole === 'underwriter' ? 'You: ' : ''}${r.lastBody}` : <span className="font-mono">{r.caseId} · no messages yet</span>}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <div className={cn('min-w-0', !sel && 'hidden lg:block')}>
          {sel ? (
            <Card title={active ? `${active.customerName ?? ''} · ${active.subject ?? ''}` : sel}
              subtitle={<span className="flex flex-wrap items-center gap-2"><span className="font-mono">{sel}</span>{active && <StatusPill status={active.status} />}</span>}
              actions={<span className="flex items-center gap-3">
                <button type="button" onClick={() => setParams({})} className="inline-flex items-center gap-1 text-small text-fg-muted hover:text-fg lg:hidden"><ArrowLeft size={14} />Back</button>
                <Link to={`/underwriter/cases/${sel}`} className="inline-flex items-center gap-1 text-small font-medium text-primary-text hover:underline">Open case<ExternalLink size={13} /></Link></span>}>
              <MessageThread key={sel} caseId={sel} channel="insurer" placeholder="Write to the broker…" emptyText="No messages yet. Ask the broker a question about this case." />
            </Card>
          ) : <Card><EmptyState title="Pick a conversation" className="py-16" /></Card>}
        </div>
      </div>
    </div>
  );
}

/** The audit trail across the system: who, what, when, the role acted as, before and after, and the correlation id. */
import { useEffect, useMemo, useState } from 'react';
import { ChevronDown, Search } from 'lucide-react';
import { Badge, Card, CopyRef, EmptyState, Skeleton } from '@/components/ui';
import { cn } from '@/lib/cn';
import { formatDateTime } from '@/lib/format';
import { useApi } from '@/lib/useApi';
import { PageHeader } from '../common/PageHeader';

interface AuditRow {
  id: string; at: string; actorUserId: string | null; actorName: string; actorRole?: string | null; action: string; entityType: string; entityId: string;
  summary?: string; before?: unknown; after?: unknown; correlationId?: string | null;
}
const ENTITY = [['', 'Everything'], ['case', 'Cases'], ['policy', 'Policies'], ['claim', 'Claims'], ['payment', 'Payments'], ['debit_note', 'Debit notes'], ['config', 'Configuration'], ['user', 'Users'], ['ticket', 'Service requests']];
const ROLE_TONE: Record<string, 'primary' | 'info' | 'warn' | 'neutral'> = { admin: 'primary', underwriter: 'info', broker: 'warn', customer: 'neutral' };

export default function AuditPage() {
  const [q, setQ] = useState('');
  const [dq, setDq] = useState('');
  const [entity, setEntity] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  useEffect(() => { const t = window.setTimeout(() => setDq(q.trim()), 300); return () => window.clearTimeout(t); }, [q]);
  const path = useMemo(() => {
    const p = new URLSearchParams({ limit: '300' });
    if (dq) p.set('q', dq);
    if (entity) p.set('entityType', entity);
    return `/admin/audit?${p}`;
  }, [dq, entity]);
  const res = useApi<AuditRow[]>(path);

  return (
    <div>
      <PageHeader title="Audit trail" subtitle="Every state change: who, what, when, as which role, before and after" />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <label className="relative min-w-[240px] flex-1">
          <span className="sr-only">Search the audit trail</span>
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-fg-subtle" aria-hidden="true" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Reference, action, person or summary"
            className="h-10 w-full rounded-input border border-border bg-surface pl-9 pr-3 text-small text-fg placeholder:text-fg-subtle focus:outline-none focus:ring-2 focus:ring-ring" />
        </label>
        <select aria-label="Record type" value={entity} onChange={(e) => setEntity(e.target.value)} className="h-10 rounded-input border border-border bg-surface px-3 text-small text-fg">
          {ENTITY.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
      </div>
      {res.error && !res.data && <Card><p role="alert" className="text-small text-danger">The audit trail could not be loaded. {res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>}
      {!res.data && !res.error && <div className="space-y-2">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-14 rounded-card" />)}</div>}
      {res.data && !res.data.length && <Card><EmptyState title="No entries match" className="py-8" /></Card>}
      {res.data && res.data.length > 0 && (
        <Card padded={false} subtitle={`${res.data.length} most recent entries`} className={cn('transition-opacity', res.loading && 'opacity-60')}>
          <ol className="divide-y divide-border">
            {res.data.map((a) => {
              const on = open === a.id;
              return (
                <li key={a.id}>
                  <button type="button" aria-expanded={on} onClick={() => setOpen(on ? null : a.id)}
                    className="grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-5 py-3 text-left hover:bg-surface-2 md:grid-cols-[150px_minmax(0,1fr)_minmax(0,1.2fr)_auto]">
                    <span className="hidden whitespace-nowrap text-caption text-fg-subtle md:block">{formatDateTime(a.at)}</span>
                    <span className="min-w-0">
                      <span className="block truncate text-small font-medium text-fg">{a.actorName}{a.actorRole && <Badge tone={ROLE_TONE[a.actorRole] ?? 'neutral'} className="ml-2">as {a.actorRole}</Badge>}</span>
                      <span className="block truncate font-mono text-caption text-fg-subtle">{a.action}</span>
                    </span>
                    <span className="hidden min-w-0 md:block">
                      <span className="block truncate text-small text-fg">{a.summary ?? '—'}</span>
                      <span className="block truncate font-mono text-caption text-fg-subtle">{a.entityId}</span>
                    </span>
                    <ChevronDown size={16} className={cn('text-fg-subtle transition-transform', on && 'rotate-180')} aria-hidden="true" />
                  </button>
                  {on && (
                    <div className="border-t border-border bg-surface-2 px-5 py-3">
                      <div className="mb-2 flex flex-wrap gap-x-5 gap-y-1 text-caption text-fg-muted">
                        <span className="md:hidden">{formatDateTime(a.at)}</span>
                        <span className="md:hidden">{a.summary}</span>
                        <span>Record <span className="font-mono text-fg">{a.entityType} · {a.entityId}</span></span>
                        {a.correlationId && <span className="inline-flex items-center gap-1">Correlation <CopyRef value={a.correlationId} /></span>}
                      </div>
                      <div className="grid gap-3 md:grid-cols-2">
                        {(['before', 'after'] as const).map((k) => (
                          <div key={k} className="min-w-0">
                            <p className="mb-1 text-caption font-medium capitalize text-fg-muted">{k}</p>
                            <pre className="max-h-60 overflow-auto rounded-input border border-border bg-surface p-2 font-mono text-[12px] text-fg">{JSON.stringify(a[k] ?? {}, null, 2)}</pre>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </li>
              );
            })}
          </ol>
        </Card>
      )}
    </div>
  );
}

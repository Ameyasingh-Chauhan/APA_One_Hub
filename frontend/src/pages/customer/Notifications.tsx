import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, CheckCheck, CreditCard, FileText, MessageSquare, ShieldCheck, Wrench } from 'lucide-react';
import { Button, Card, EmptyState, Skeleton } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDate, formatRelative } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { useApi } from '@/lib/useApi';
import { useUi } from '@/store/ui';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

interface Note {
  id: string;
  category: string;
  severity: string;
  title: string;
  body: string;
  actionLabel: string | null;
  actionHref: string | null;
  read: boolean;
  createdAt: string;
}

const CATS: { id: string; label: string; Icon: typeof Bell }[] = [
  { id: 'case', label: 'Applications', Icon: FileText }, { id: 'quote', label: 'Quotes', Icon: ShieldCheck }, { id: 'payment', label: 'Payments', Icon: CreditCard },
  { id: 'claim', label: 'Claims', Icon: Wrench }, { id: 'message', label: 'Messages', Icon: MessageSquare },
];
const ICON = Object.fromEntries(CATS.map((c) => [c.id, c.Icon])) as Record<string, typeof Bell>;

function dayLabel(iso: string): string {
  const d = new Date(iso);
  const today = new Date();
  const y = new Date(today);
  y.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return 'Today';
  if (d.toDateString() === y.toDateString()) return 'Yesterday';
  return formatDate(d);
}

/** Notifications (docs/06 §9): newest first, grouped by day, filterable; tapping one marks it read and goes to what it is about. */
export default function CustomerNotifications() {
  const ref = useEntrance<HTMLDivElement>();
  const navigate = useNavigate();
  const list = useApi<{ items: Note[]; unread: number }>('/notifications?limit=200');
  const refreshCounts = useUi((s) => s.refreshCounts);
  const [cat, setCat] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const items = (list.data?.items ?? []).filter((n) => !cat || n.category === cat);
  const groups = useMemo(() => {
    const out: { day: string; rows: Note[] }[] = [];
    for (const n of items) {
      const day = dayLabel(n.createdAt);
      const g = out[out.length - 1];
      if (g && g.day === day) g.rows.push(n);
      else out.push({ day, rows: [n] });
    }
    return out;
  }, [items]);

  const go = async (n: Note) => {
    if (!n.read) {
      try {
        await api.post(`/notifications/${n.id}/read`);
        void refreshCounts();
      } catch {
        /* the navigation matters more than the read flag */
      }
    }
    if (n.actionHref) navigate(n.actionHref);
    else void list.refetch();
  };
  const readAll = async () => {
    setBusy(true);
    try {
      await api.post('/notifications/read-all');
      await list.refetch();
      void refreshCounts();
    } catch (e) {
      toast.error('Not done', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div ref={ref} className="mx-auto max-w-3xl">
      <PageHeader title="Notifications" subtitle="Everything we have told you, newest first"
        actions={(list.data?.unread ?? 0) > 0 && <Button variant="outline" size="sm" loading={busy} leftIcon={<CheckCheck size={14} />} onClick={() => void readAll()}>Mark all as read</Button>} />
      <div role="group" aria-label="Filter by category" className="mb-4 flex flex-wrap gap-2">
        {[{ id: null, label: 'All' }, ...CATS].map((c) => (
          <button key={c.label} type="button" aria-pressed={cat === c.id} onClick={() => setCat(c.id)}
            className={cn('h-9 rounded-full border px-3 text-small font-medium transition-colors', cat === c.id ? 'border-transparent bg-fg text-surface' : 'border-border text-fg-muted hover:bg-surface-2')}>{c.label}</button>
        ))}
      </div>
      {list.error && <Card><p role="alert" className="text-small text-danger">We couldn't load your notifications. {list.error} <button type="button" className="font-semibold underline" onClick={() => void list.refetch()}>Try again</button></p></Card>}
      {list.loading && !list.data && <Skeleton className="h-64" />}
      {list.data && items.length === 0 && <Card><EmptyState icon={<Bell size={22} />} title={cat ? 'Nothing in this category' : 'No notifications yet'} /></Card>}
      <div className="space-y-5">
        {groups.map((g) => (
          <section key={g.day} aria-label={g.day}>
            <h2 className="mb-2 text-caption font-semibold uppercase tracking-wide text-fg-subtle">{g.day}</h2>
            <ul className="overflow-hidden rounded-card border border-border bg-surface">
              {g.rows.map((n) => {
                const Icon = ICON[n.category] ?? Bell;
                return (
                  <li key={n.id} className="border-b border-border last:border-0">
                    <button type="button" onClick={() => void go(n)}
                      className={cn('flex w-full items-start gap-3 border-l-4 px-4 py-3 text-left hover:bg-surface-2 focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring',
                        n.read ? 'border-transparent' : 'border-primary')}>
                      <span className={cn('grid h-9 w-9 shrink-0 place-items-center rounded-full', n.severity === 'danger' ? 'bg-danger-soft text-danger' : n.severity === 'success' ? 'bg-ok-soft text-ok' : n.severity === 'warning' ? 'bg-warn-soft text-warn' : 'bg-surface-2 text-fg-muted')}>
                        <Icon size={16} aria-hidden="true" /></span>
                      <span className="min-w-0 flex-1">
                        <span className={cn('block text-small', n.read ? 'text-fg' : 'font-semibold text-fg')}>{n.title}{!n.read && <span className="sr-only"> (unread)</span>}</span>
                        <span className="block text-small text-fg-muted">{n.body}</span>
                        <span className="mt-1 flex flex-wrap items-center gap-x-3 text-caption text-fg-subtle"><span>{formatRelative(n.createdAt)}</span>
                          {n.actionLabel && n.actionHref && <span className="font-medium text-primary-text">{n.actionLabel}</span>}</span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}

import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Bell, BellOff, CreditCard, FileText, LifeBuoy, ShieldAlert, Sparkles, Wrench } from 'lucide-react';
import { Dropdown, Skeleton } from '@/components/ui';
import { api } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatRelative } from '@/lib/format';
import type { AppNotification } from '@/lib/types';
import { toast } from '@/store/toast';
import { useUi } from '@/store/ui';

const CAT_ICON = { case: FileText, quote: Sparkles, policy: ShieldAlert, payment: CreditCard, claim: Wrench, system: LifeBuoy };
const SEV = { info: 'text-info bg-info-soft', success: 'text-ok bg-ok-soft', warning: 'text-warn bg-warn-soft', danger: 'text-danger bg-danger-soft' };
const POLL_MS = 30_000; // replaced by the /stream/events feed in Phase 10

export function NotificationBell() {
  const navigate = useNavigate();
  const counts = useUi((s) => s.counts);
  const refreshCounts = useUi((s) => s.refreshCounts);
  const [items, setItems] = useState<AppNotification[] | null>(null);
  const [error, setError] = useState(false);
  const unread = counts?.notifications ?? 0;

  const load = useCallback(async () => {
    try {
      const d = await api.get<{ items: AppNotification[]; unread: number }>('/notifications?limit=8');
      setItems(d.items);
      setError(false);
    } catch {
      setError(true);
    }
  }, []);

  useEffect(() => {
    const id = window.setInterval(() => void refreshCounts(), POLL_MS);
    return () => window.clearInterval(id);
  }, [refreshCounts]);

  const open = async (n: AppNotification, close: () => void) => {
    close();
    if (!n.read) {
      try {
        await api.post(`/notifications/${n.id}/read`);
        void refreshCounts();
      } catch {
        /* navigation still works */
      }
    }
    if (n.actionHref) navigate(n.actionHref);
  };

  const readAll = async () => {
    try {
      await api.post('/notifications/read-all');
      setItems((xs) => xs?.map((x) => ({ ...x, read: true })) ?? null);
      void refreshCounts();
    } catch {
      toast.error('Could not mark notifications as read', 'Please try again.');
    }
  };

  return (
    <Dropdown label="Notifications" width="w-[min(380px,calc(100vw-32px))]"
      trigger={({ open: isOpen, toggle, id }) => (
        <button type="button" aria-haspopup="dialog" aria-expanded={isOpen} aria-controls={id}
          onClick={() => { if (!isOpen) void load(); toggle(); }}
          aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
          className="relative grid h-10 w-10 place-items-center rounded-input text-fg-muted hover:bg-surface-2 hover:text-fg">
          <Bell size={18} />
          {unread > 0 && (
            <span aria-hidden="true" className="absolute right-1 top-1 grid h-[18px] min-w-[18px] place-items-center rounded-full bg-primary-solid px-1 text-[11px] font-semibold leading-none tabular text-primary-solid-fg ring-2 ring-surface">
              {unread > 9 ? '9+' : unread}
            </span>
          )}
        </button>
      )}
      header={
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <p className="font-semibold">Notifications</p>
          {unread > 0 && <button type="button" onClick={readAll} className="text-small font-semibold text-primary-text hover:underline">Mark all as read</button>}
        </div>
      }
    >
      {(close) => (
        <div className="max-h-[420px] overflow-y-auto">
          {items === null && !error && (
            <div className="space-y-3 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
          )}
          {error && (
            <div className="p-6 text-center text-small text-fg-muted">
              Couldn't load notifications.{' '}
              <button type="button" className="font-semibold text-primary-text hover:underline" onClick={() => void load()}>Retry</button>
            </div>
          )}
          {items?.length === 0 && (
            <div className="flex flex-col items-center gap-2 p-8 text-center text-small text-fg-subtle">
              <BellOff size={20} aria-hidden="true" />You're all caught up.
            </div>
          )}
          {items && items.length > 0 && (
            <ul>
              {items.map((n) => {
                const Icon = CAT_ICON[n.category] ?? Bell;
                return (
                  <li key={n.id}>
                    <button type="button" onClick={() => void open(n, close)}
                      className="relative flex w-full gap-3 px-4 py-3 text-left hover:bg-surface-2">
                      {!n.read && <span aria-hidden="true" className="absolute inset-y-2 left-0 w-[3px] rounded-r bg-primary" />}
                      <span className={cn('mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full', SEV[n.severity])}>
                        <Icon size={15} aria-hidden="true" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className={cn('block text-small', n.read ? 'text-fg-muted' : 'font-semibold text-fg')}>{n.title}</span>
                        <span className="mt-0.5 block truncate text-caption text-fg-subtle">{n.body}</span>
                        <span className="mt-0.5 block text-caption text-fg-subtle">{formatRelative(n.createdAt)}</span>
                      </span>
                      {!n.read && <span className="sr-only">Unread</span>}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </Dropdown>
  );
}

import { useCallback, useEffect } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, FileUp, MessageSquare } from 'lucide-react';
import { MessageThread } from '@/components/messages/MessageThread';
import { Badge, Button, Card, EmptyState, Skeleton } from '@/components/ui';
import { api } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatRelative } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { Thread } from '@/lib/meTypes';
import { useApi } from '@/lib/useApi';
import { useAuth } from '@/store/auth';
import { useUi } from '@/store/ui';
import { PageHeader } from '../common/PageHeader';

/** Messages (docs/06 §8): one conversation per application or claim. Broker on the left, you on the right in orange. A request for
 *  documents shows as its own card in the conversation, with the upload one tap away. Opening a conversation marks it read. */
export default function CustomerMessages() {
  const ref = useEntrance<HTMLDivElement>();
  const broker = useAuth((s) => s.user?.broker?.name) ?? 'your broker';
  const [params, setParams] = useSearchParams();
  const list = useApi<Thread[]>('/me/threads');
  const threads = list.data ?? [];
  const selectedId = params.get('thread');
  const selected = threads.find((t) => t.id === selectedId) ?? null;
  const { refetch } = list;
  const refreshCounts = useUi((s) => s.refreshCounts);

  const open = useCallback((t: Thread) => setParams({ thread: t.id }), [setParams]);

  // Mark the open conversation read, then refresh the list and the menu badge.
  useEffect(() => {
    if (!selected || selected.unread === 0) return;
    api.post(`/me/threads/${encodeURIComponent(selected.id)}/read`).then(() => { void refetch(); void refreshCounts?.(); }).catch(() => undefined);
  }, [selected, refetch, refreshCounts]);

  // On a wide screen, open the first conversation rather than show an empty pane.
  useEffect(() => {
    const first = threads[0];
    if (!selectedId && first && window.matchMedia('(min-width: 1024px)').matches) setParams({ thread: first.id }, { replace: true });
  }, [selectedId, threads, setParams]);

  return (
    <div ref={ref} className="mx-auto max-w-5xl">
      <PageHeader title="Messages" subtitle={`Your conversations with ${broker}, one for each application and claim`} />
      {list.error && <Card><p role="alert" className="text-small text-danger">We couldn't load your messages. {list.error} <button type="button" className="font-semibold underline" onClick={() => void refetch()}>Try again</button></p></Card>}
      {list.loading && !list.data && <Skeleton className="h-64" />}
      {list.data && threads.length === 0 && <Card><EmptyState icon={<MessageSquare size={22} />} title="No conversations yet" body="When you apply for cover or file a claim, you can talk to your broker about it here." /></Card>}
      {threads.length > 0 && (
        <div className="grid gap-4 lg:grid-cols-[320px_minmax(0,1fr)] [&>*]:min-w-0">
          <nav aria-label="Conversations" className={cn('min-w-0', selected && 'hidden lg:block')}>
            <ul className="space-y-2">
              {threads.map((t) => (
                <li key={t.id}>
                  <button type="button" onClick={() => open(t)} aria-current={t.id === selectedId ? 'true' : undefined}
                    className={cn('w-full rounded-card border p-3 text-left transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring',
                      t.id === selectedId ? 'border-primary bg-primary-soft' : 'border-border bg-surface hover:bg-surface-2')}>
                    <span className="flex items-start justify-between gap-2">
                      <span className="min-w-0"><span className="block truncate font-semibold text-fg">{t.title}</span><span className="block text-caption text-fg-subtle">{t.subtitle}</span></span>
                      {t.unread > 0 && <Badge tone="primary" className="shrink-0"><span aria-hidden="true">{t.unread}</span><span className="sr-only">{t.unread} unread message{t.unread === 1 ? '' : 's'}</span></Badge>}
                    </span>
                    <span className={cn('mt-1.5 block truncate text-small', t.unread ? 'font-medium text-fg' : 'text-fg-muted')}>
                      {t.request ? `${broker} needs: ${t.request.items.join(', ')}` : t.last ? `${t.last.mine ? 'You: ' : ''}${t.last.body}` : 'No messages yet'}</span>
                    {t.last && <span className="block text-caption text-fg-subtle">{formatRelative(t.last.at)}</span>}
                  </button>
                </li>
              ))}
            </ul>
          </nav>
          {selected ? (
            <section aria-label={`Conversation: ${selected.title}`} className="min-w-0">
              <Card padded={false}>
                <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-3">
                  <div className="flex min-w-0 items-center gap-2">
                    <button type="button" onClick={() => setParams({})} className="-ml-1 grid h-11 w-11 place-items-center rounded-input text-fg-subtle hover:bg-surface-2 lg:hidden" aria-label="All conversations"><ArrowLeft size={18} /></button>
                    <span className="min-w-0"><span className="block truncate font-semibold text-fg">{selected.title}</span><span className="block text-caption text-fg-subtle">with {broker}</span></span>
                  </div>
                  <Link to={selected.kind === 'claim' ? `/customer/claims/${selected.id}` : `/customer/applications/${selected.id}`} className="inline-flex items-center gap-1 text-small font-medium text-primary-text hover:underline">
                    Open the {selected.kind}<ArrowRight size={14} aria-hidden="true" /></Link>
                </header>
                <div className="p-4">
                  {selected.request && (
                    <div className="mb-3 rounded-card border border-warn bg-warn-soft p-3" role="note">
                      <p className="flex items-center gap-2 text-small font-semibold text-fg"><FileUp size={16} aria-hidden="true" />{broker} asked for documents</p>
                      <ul className="mt-1 list-disc pl-5 text-small text-fg">{selected.request.items.map((i) => <li key={i}>{i}</li>)}</ul>
                      {selected.request.comment && <p className="mt-1 text-caption text-fg-muted">“{selected.request.comment}”</p>}
                      <Link to={selected.request.href} className="mt-2 inline-block"><Button size="sm" leftIcon={<FileUp size={14} />}>Upload document</Button></Link>
                    </div>
                  )}
                  <MessageThread key={selected.id} caseId={selected.id} basePath={selected.kind === 'claim' ? `/claims/${encodeURIComponent(selected.id)}` : undefined}
                    channel="customer" placeholder={`Write to ${broker}…`} emptyText="No messages yet. Ask anything." />
                </div>
              </Card>
            </section>
          ) : <Card className="hidden lg:block"><EmptyState icon={<MessageSquare size={22} />} title="Choose a conversation" /></Card>}
        </div>
      )}
    </div>
  );
}

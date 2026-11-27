import { useCallback, useEffect, useRef, useState } from 'react';
import { Send } from 'lucide-react';
import { Avatar, Button, Skeleton } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatRelative } from '@/lib/format';
import type { ChatMessage } from '@/lib/quoteTypes';
import { usePersona } from '@/store/auth';
import { toast } from '@/store/toast';

/** A conversation on a case: customer with broker (`customer`), or broker with the insurer (`insurer`). It refreshes
 *  quietly while open, and a message is only shown as sent once the server has it. */
const initialsOf = (name: string | undefined) => (name ?? '?').split(/\s+/).slice(0, 2).map((p) => p.charAt(0).toUpperCase()).join('');

export function MessageThread({ caseId, channel, placeholder, emptyText, basePath }: {
  caseId: string; channel: 'customer' | 'insurer'; placeholder: string; emptyText: string;
  /** defaults to the case's thread; a claim passes `/claims/{id}` */
  basePath?: string;
}) {
  const root = basePath ?? `/cases/${caseId}`;
  const persona = usePersona();
  const [msgs, setMsgs] = useState<ChatMessage[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    try {
      setMsgs(await api.get<ChatMessage[]>(`${root}/messages?channel=${channel}`));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The conversation could not be loaded.');
    }
  }, [root, channel]);

  useEffect(() => {
    void load();
    const t = window.setInterval(() => void load(), 10_000);
    return () => window.clearInterval(t);
  }, [load]);
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }); }, [msgs?.length]);

  const send = async () => {
    if (!text.trim()) return;
    setSending(true);
    try {
      await api.post(`${root}/messages`, { body: text.trim(), channel });
      setText('');
      await load();
    } catch (e) {
      toast.error('Not sent', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="flex flex-col">
      <div className="max-h-[360px] min-h-[120px] space-y-2.5 overflow-y-auto rounded-input border border-border bg-surface-2 p-3" role="log" aria-live="polite">
        {!msgs && !error && <Skeleton className="h-14" />}
        {error && <p role="alert" className="text-small text-danger">{error} <button type="button" className="font-semibold underline" onClick={() => void load()}>Retry</button></p>}
        {msgs?.length === 0 && <p className="py-6 text-center text-small text-fg-subtle">{emptyText}</p>}
        {msgs?.map((m) => {
          const mine = m.fromRole === persona;
          return (
            <div key={m.id} className={cn('flex items-end gap-2', mine ? 'justify-end' : 'justify-start')}>
              {!mine && <Avatar initials={initialsOf(m.fromName)} size={28} tone={m.fromRole === 'underwriter' ? 'blue' : 'primary'} label={m.fromName} />}
              <div className={cn('flex max-w-[85%] flex-col', mine ? 'items-end' : 'items-start')}>
                <div className={cn('rounded-card px-3 py-2 text-small', mine ? 'rounded-br-sm bg-primary-solid text-primary-solid-fg' : 'rounded-bl-sm border border-border bg-surface text-fg')}>{m.body}</div>
                <span className="mt-0.5 text-caption text-fg-subtle">{mine ? 'You' : m.fromName} · {formatRelative(m.sentAt)}</span>
              </div>
            </div>
          );
        })}
        <div ref={end} />
      </div>
      <form className="mt-2 flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <label className="min-w-0 flex-1"><span className="sr-only">Message</span>
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} placeholder={placeholder}
            onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) void send(); }}
            className="w-full rounded-input border border-border-strong bg-surface p-2.5 text-body text-fg placeholder:text-fg-subtle focus:border-ring focus:outline-none" /></label>
        <Button type="submit" loading={sending} disabled={!text.trim()} leftIcon={<Send size={15} />}>Send</Button>
      </form>
    </div>
  );
}

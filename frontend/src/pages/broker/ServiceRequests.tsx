/** Service requests (docs/05 §10): a queue sorted by SLA, a detail pane with the conversation (internal notes shaded), reassign,
 *  resolve with a required note, close with a satisfaction score, reopen within the window, and Raise a request. */
import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ArrowLeft, Lock, MessageSquarePlus, Plus, Star } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Modal, Skeleton, StatusPill } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDateTime, formatRelative } from '@/lib/format';
import type { Ticket } from '@/lib/reportTypes';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

interface Meta { categories: Record<string, string>; teams: Record<string, string>; slaHours: Record<string, number>; reopenDays: number }
const STATUS_LABEL: Record<string, string> = { open: 'Open', in_progress: 'In progress', awaiting_requester: 'Awaiting requester', resolved: 'Resolved', closed: 'Closed', reopened: 'Reopened' };
const VIEWS = [['open', 'Open'], ['resolved', 'Resolved'], ['all', 'All']] as const;
const inputCls = 'w-full rounded-input border border-border bg-surface px-3 py-2 text-small text-fg placeholder:text-fg-subtle focus:outline-none focus:ring-2 focus:ring-ring';

function SlaChip({ t }: { t: Ticket }) {
  if (t.status === 'resolved' || t.status === 'closed') return null;
  const s = t.sla.state;
  const h = t.sla.remainingHours ?? 0;
  const left = Math.abs(h) >= 1 ? `${Math.round(Math.abs(h))} h` : `${Math.round(Math.abs(h) * 60)} min`;
  return <Badge tone={s === 'breached' ? 'danger' : s === 'at_risk' ? 'warn' : 'ok'} dot>{s === 'breached' ? `Overdue ${left}` : `${left} left`}</Badge>;
}

export default function ServiceRequests() {
  const [params, setParams] = useSearchParams();
  const selected = params.get('id');
  const [view, setView] = useState<(typeof VIEWS)[number][0]>('open');
  const [raising, setRaising] = useState(false);
  const list = useApi<Ticket[]>('/tickets');
  const meta = useApi<Meta>('/tickets/meta');
  const rows = useMemo(() => (list.data ?? []).filter((t) => view === 'all' || (view === 'resolved' ? ['resolved', 'closed'].includes(t.status) : !['resolved', 'closed'].includes(t.status))), [list.data, view]);
  const select = (id: string | null) => setParams(id ? { id } : {}, { replace: false });

  return (
    <div>
      <PageHeader title="Service requests" subtitle="Queries, complaints, corrections and document requests, each with an SLA"
        actions={<Button leftIcon={<Plus size={16} />} onClick={() => setRaising(true)}>Raise a request</Button>} />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
        <div className={cn('min-w-0', selected && 'hidden lg:block')}>
          <div role="group" aria-label="Show" className="mb-3 flex w-fit gap-1 rounded-input border border-border bg-surface p-1">
            {VIEWS.map(([id, label]) => (
              <button key={id} type="button" aria-pressed={view === id} onClick={() => setView(id)}
                className={cn('h-8 rounded-[6px] px-3 text-small font-medium', view === id ? 'bg-fg text-surface' : 'text-fg-muted hover:bg-surface-2 hover:text-fg')}>{label}</button>
            ))}
          </div>
          {list.error && !list.data && <Card><p role="alert" className="text-small text-danger">{list.error} <button type="button" className="font-semibold underline" onClick={() => void list.refetch()}>Try again</button></p></Card>}
          {!list.data && !list.error && <div className="space-y-2">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-20 rounded-card" />)}</div>}
          {list.data && !rows.length && <Card><EmptyState icon={<MessageSquarePlus size={20} />} title={view === 'open' ? 'No open requests' : 'Nothing here'} className="py-8" /></Card>}
          <ul className="space-y-2">
            {rows.map((t) => (
              <li key={t.id}>
                <button type="button" onClick={() => select(t.id)} aria-current={selected === t.id ? 'true' : undefined}
                  className={cn('w-full rounded-card border bg-surface p-3 text-left transition-colors hover:bg-surface-2', selected === t.id ? 'border-primary' : 'border-border')}>
                  <span className="flex items-center justify-between gap-2"><span className="font-mono text-caption text-fg-subtle">{t.id} · {t.categoryLabel}</span><SlaChip t={t} /></span>
                  <span className="mt-1 block truncate text-small font-semibold text-fg">{t.subject}</span>
                  <span className="mt-1 flex items-center justify-between gap-2 text-caption text-fg-subtle">
                    <span className="truncate">{t.teamLabel} · {t.raisedByName ?? '—'} · {formatRelative(t.updatedAt)}</span>
                    <StatusPill status={t.status} label={STATUS_LABEL[t.status]} />
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        <div className={cn('min-w-0', !selected && 'hidden lg:block')}>
          {selected ? <Detail key={selected} id={selected} meta={meta.data} onBack={() => select(null)} onChanged={() => void list.refetch()} />
            : <Card><EmptyState title="Pick a request" body="Its conversation, SLA and actions open here." className="py-16" /></Card>}
        </div>
      </div>
      {raising && <RaiseModal meta={meta.data} onClose={() => setRaising(false)} onCreated={(t) => { setRaising(false); void list.refetch(); select(t.id); }} />}
    </div>
  );
}

function Detail({ id, meta, onBack, onChanged }: { id: string; meta: Meta | null; onBack: () => void; onChanged: () => void }) {
  const res = useApi<Ticket>(`/tickets/${encodeURIComponent(id)}`);
  const [reply, setReply] = useState('');
  const [internal, setInternal] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [dialog, setDialog] = useState<'resolve' | 'close' | 'reopen' | null>(null);
  const t = res.data;

  const act = async (action: string, body: Record<string, unknown>, done?: string) => {
    setBusy(action);
    try {
      await api.post(`/tickets/${encodeURIComponent(id)}/${action}`, body);
      if (done) toast.success(done);
      await res.refetch();
      onChanged();
      return true;
    } catch (e) {
      toast.error('Not done', e instanceof ApiError ? e.message : 'Please try again.');
      return false;
    } finally {
      setBusy(null);
    }
  };

  if (res.error && !t) return <Card><p role="alert" className="text-small text-danger">{res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>;
  if (!t) return <Skeleton className="h-96 rounded-card" />;
  const closed = t.status === 'resolved' || t.status === 'closed';

  return (
    <Card padded={false}>
      <div className="border-b border-border p-5">
        <button type="button" onClick={onBack} className="mb-2 inline-flex items-center gap-1 text-small text-fg-muted hover:text-fg lg:hidden"><ArrowLeft size={14} />All requests</button>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="font-mono text-caption text-fg-subtle">{t.id} · {t.categoryLabel}{t.relatedId ? ` · ${t.relatedId}` : ''}</p>
            <h2 className="mt-0.5 text-h2 font-semibold text-fg">{t.subject}</h2>
            <p className="mt-1 text-caption text-fg-subtle">Raised by {t.raisedByName ?? '—'} · {formatDateTime(t.createdAt)} · SLA {t.slaHours} h</p>
          </div>
          <div className="flex items-center gap-2"><SlaChip t={t} /><StatusPill status={t.status} label={STATUS_LABEL[t.status]} /></div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-2 text-small text-fg-muted">Team
            <select value={t.assignedTeam} disabled={!meta || closed || busy === 'assign'} onChange={(e) => void act('assign', { team: e.target.value }, `Reassigned to ${meta?.teams[e.target.value] ?? e.target.value}`)}
              className="h-9 rounded-input border border-border bg-surface px-2 text-small text-fg">
              {Object.entries(meta?.teams ?? { [t.assignedTeam]: t.teamLabel }).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <span className="ml-auto flex flex-wrap gap-2">
            {!closed && <Button size="sm" variant="success" onClick={() => setDialog('resolve')}>Resolve</Button>}
            {t.status === 'resolved' && <Button size="sm" variant="outline" onClick={() => setDialog('close')}>Close</Button>}
            {t.canReopen && <Button size="sm" variant="outline" onClick={() => setDialog('reopen')}>Reopen</Button>}
          </span>
        </div>
      </div>

      <ol className="space-y-3 p-5">
        <li className="rounded-card bg-surface-2 p-3"><p className="text-caption font-medium text-fg-muted">{t.raisedByName ?? 'Requester'} · {formatDateTime(t.createdAt)}</p><p className="mt-1 whitespace-pre-wrap text-small text-fg">{t.description}</p></li>
        {(t.replies ?? []).map((r, i) => r.system ? (
          <li key={i} className="text-center text-caption text-fg-subtle">{r.body} · {formatDateTime(r.at)}</li>
        ) : (
          <li key={i} className={cn('rounded-card border p-3', r.internal ? 'border-dashed border-warn bg-warn-soft' : 'border-border bg-surface')}>
            <p className="flex items-center gap-1.5 text-caption font-medium text-fg-muted">{r.internal && <Lock size={12} aria-label="Internal note" />}{r.byName} · {formatDateTime(r.at)}{r.internal && ' · internal note'}</p>
            <p className="mt-1 whitespace-pre-wrap text-small text-fg">{r.body}</p>
          </li>
        ))}
        {t.resolutionNote && <li className="rounded-card border border-ok bg-ok-soft p-3"><p className="text-caption font-medium text-fg-muted">Resolution</p><p className="mt-1 text-small text-fg">{t.resolutionNote}</p>
          {t.satisfaction !== null && <p className="mt-1 flex items-center gap-0.5" aria-label={`Satisfaction ${t.satisfaction} of 5`}>{[1, 2, 3, 4, 5].map((n) => <Star key={n} size={14} className={n <= (t.satisfaction ?? 0) ? 'fill-current text-warn' : 'text-fg-subtle'} />)}</p>}</li>}
      </ol>

      {!closed && (
        <form className="border-t border-border p-5" onSubmit={(e) => { e.preventDefault(); void act('reply', { body: reply, internal }, internal ? 'Internal note added' : 'Reply sent').then((ok) => ok && setReply('')); }}>
          <label className="sr-only" htmlFor="reply">Reply</label>
          <textarea id="reply" rows={3} value={reply} onChange={(e) => setReply(e.target.value)} placeholder={internal ? 'Internal note: only staff see this' : 'Reply to the requester'}
            className={cn(inputCls, internal && 'border-dashed border-warn bg-warn-soft')} />
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
            <label className="inline-flex items-center gap-2 text-small text-fg-muted"><input type="checkbox" checked={internal} onChange={(e) => setInternal(e.target.checked)} className="h-4 w-4 accent-[var(--primary)]" />Internal note</label>
            <Button type="submit" size="sm" disabled={!reply.trim()} loading={busy === 'reply'}>{internal ? 'Add note' : 'Send reply'}</Button>
          </div>
        </form>
      )}

      {dialog && <ActionDialog kind={dialog} reopenDays={meta?.reopenDays ?? 7} busy={!!busy} onClose={() => setDialog(null)}
        onSubmit={async (note, score) => {
          const ok = dialog === 'close' ? await act('close', { satisfaction: score }, 'Request closed')
            : await act(dialog, { note }, dialog === 'resolve' ? 'Request resolved' : 'Request reopened');
          if (ok) setDialog(null);
        }} />}
    </Card>
  );
}

function ActionDialog({ kind, reopenDays, busy, onClose, onSubmit }: { kind: 'resolve' | 'close' | 'reopen'; reopenDays: number; busy: boolean; onClose: () => void; onSubmit: (note: string, score: number | null) => void }) {
  const [note, setNote] = useState('');
  const [score, setScore] = useState<number | null>(null);
  const title = kind === 'resolve' ? 'Resolve this request' : kind === 'close' ? 'Close this request' : 'Reopen this request';
  const ready = kind === 'close' || note.trim().length >= 5;
  return (
    <Modal open onClose={onClose} title={title} size="sm"
      description={kind === 'resolve' ? 'Say what was done. The requester sees this note.' : kind === 'close' ? 'How satisfied was the requester? Optional.' : `Requests can be reopened within ${reopenDays} days of closing.`}
      footer={<div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant={kind === 'resolve' ? 'success' : 'primary'} disabled={!ready} loading={busy} onClick={() => onSubmit(note.trim(), score)}>{kind === 'resolve' ? 'Resolve' : kind === 'close' ? 'Close request' : 'Reopen'}</Button></div>}>
      {kind === 'close' ? (
        <div role="radiogroup" aria-label="Satisfaction" className="flex justify-center gap-1">
          {[1, 2, 3, 4, 5].map((n) => (
            <button key={n} type="button" role="radio" aria-checked={score === n} aria-label={`${n} of 5`} onClick={() => setScore(score === n ? null : n)} className="grid h-11 w-11 place-items-center rounded-input hover:bg-surface-2">
              <Star size={26} className={score !== null && n <= score ? 'fill-current text-warn' : 'text-fg-subtle'} />
            </button>
          ))}
        </div>
      ) : (
        <>
          <label htmlFor="action-note" className="mb-1 block text-small font-medium text-fg">{kind === 'resolve' ? 'Resolution note' : 'Why reopen?'}</label>
          <textarea id="action-note" rows={4} value={note} onChange={(e) => setNote(e.target.value)} className={inputCls} />
          {note.length > 0 && note.trim().length < 5 && <p className="mt-1 text-caption text-danger">A few more words, please.</p>}
        </>
      )}
    </Modal>
  );
}

function RaiseModal({ meta, onClose, onCreated }: { meta: Meta | null; onClose: () => void; onCreated: (t: Ticket) => void }) {
  const [category, setCategory] = useState('query');
  const [subject, setSubject] = useState('');
  const [description, setDescription] = useState('');
  const [relatedId, setRelatedId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const rel = relatedId.trim();
      const relatedType = !rel ? null : rel.startsWith('SUB-') ? 'case' : rel.startsWith('CLM-') ? 'claim' : rel.startsWith('P/') ? 'policy' : rel.startsWith('DN-') ? 'debit_note' : 'other';
      const t = await api.post<Ticket>('/tickets', { category, subject, description, relatedId: rel || null, relatedType });
      toast.success(`${t.id} raised`, `Due within ${t.slaHours} hours.`);
      onCreated(t);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The request could not be raised.');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open onClose={onClose} title="Raise a service request" description={meta ? `SLA: ${meta.slaHours[category] ?? 24} hours for ${meta.categories[category]?.toLowerCase() ?? 'this'}.` : undefined}
      footer={<div className="flex justify-end gap-2"><Button variant="ghost" onClick={onClose}>Cancel</Button><Button loading={busy} disabled={subject.trim().length < 4 || description.trim().length < 10} onClick={() => void submit()}>Raise request</Button></div>}>
      <div className="space-y-3">
        <label className="block text-small font-medium text-fg">Category
          <select value={category} onChange={(e) => setCategory(e.target.value)} className={cn(inputCls, 'mt-1 h-10')}>
            {Object.entries(meta?.categories ?? { query: 'Query' }).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label className="block text-small font-medium text-fg">Subject<input value={subject} onChange={(e) => setSubject(e.target.value)} className={cn(inputCls, 'mt-1 h-10')} maxLength={160} /></label>
        <label className="block text-small font-medium text-fg">Related reference <span className="font-normal text-fg-subtle">(optional: case, policy, claim or debit note)</span>
          <input value={relatedId} onChange={(e) => setRelatedId(e.target.value)} placeholder="SUB-2026-004127" className={cn(inputCls, 'mt-1 h-10 font-mono')} /></label>
        <label className="block text-small font-medium text-fg">Description<textarea rows={4} value={description} onChange={(e) => setDescription(e.target.value)} className={cn(inputCls, 'mt-1')} /></label>
        {error && <p role="alert" className="text-small text-danger">{error}</p>}
      </div>
    </Modal>
  );
}

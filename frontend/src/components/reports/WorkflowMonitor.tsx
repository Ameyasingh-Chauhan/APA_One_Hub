/** The workflow monitor (docs/05 §9 tab 5): every AutomationEdge-shaped run with its correlation id. Filters in one row above the
 *  list; a row expands into a replay: each step drawn as a bar on one shared time axis (a waterfall, so where the time went is
 *  visible at a glance), the run's logs beneath, and Retry on a failed run. The replay animates once, when it is opened. */
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, ChevronDown, Circle, Loader2, RotateCcw, Search, XCircle } from 'lucide-react';
import { AutomationEdgeMark } from '@/components/shell/AutomationEdgeLogo';
import { Badge, Button, Card, CopyRef, EmptyState, Skeleton } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDateTime, formatTime } from '@/lib/format';
import { anime, prefersReducedMotion } from '@/lib/motion';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';

interface RunStep { id: string; label: string; description?: string | null; systems?: string[]; status: string; startedAt: string | null; durationMs: number | null; detail?: string | null }
interface RunLog { at: string; level: string; message: string; stepId?: string | null }
export interface WorkflowRun {
  id: string;
  workflowId: string;
  workflowName: string;
  correlationId: string;
  entityType: string;
  entityId: string;
  triggeredBy: string | null;
  status: string;
  startedAt: string;
  finishedAt: string | null;
  durationMs: number | null;
  steps: RunStep[];
  systemsTouched: string[];
  logs: RunLog[];
  error: { code?: string; message?: string } | string | null;
  retryCount: number;
  seeded?: boolean;
}

const STATUS_TONE: Record<string, 'ok' | 'danger' | 'info' | 'neutral' | 'warn'> = { completed: 'ok', failed: 'danger', running: 'info', queued: 'neutral', cancelled: 'warn' };
const STATUS_LABEL: Record<string, string> = { completed: 'Completed', failed: 'Failed', running: 'Running', queued: 'Queued', cancelled: 'Cancelled' };
const secs = (ms: number | null | undefined) => (ms === null || ms === undefined ? '—' : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(ms < 10_000 ? 1 : 0)} s`);

function entityLink(r: WorkflowRun, base: string): string | null {
  if (r.entityType === 'case') return `${base}/submissions/${r.entityId}`;
  if (r.entityType === 'claim') return `${base}/claims/${r.entityId}`;
  if (r.entityType === 'policy') return `${base}/policies`;
  return null;
}

export function WorkflowMonitor({ base = '/broker' }: { base?: string }) {
  const res = useApi<WorkflowRun[]>('/workflows/runs?limit=200');
  const [status, setStatus] = useState('');
  const [wf, setWf] = useState('');
  const [q, setQ] = useState('');
  const [open, setOpen] = useState<string | null>(null);
  const runs = res.data ?? [];

  // While anything is running, poll so the list moves on its own.
  const anyRunning = runs.some((r) => r.status === 'running' || r.status === 'queued');
  useEffect(() => {
    if (!anyRunning) return;
    const t = window.setInterval(() => { if (document.visibilityState === 'visible') void res.refetch(); }, 2500);
    return () => window.clearInterval(t);
  }, [anyRunning, res]);

  const workflows = useMemo(() => [...new Map(runs.map((r) => [r.workflowId, r.workflowName])).entries()].sort(), [runs]);
  const shown = useMemo(() => {
    const n = q.trim().toLowerCase();
    return runs.filter((r) => (!status || r.status === status) && (!wf || r.workflowId === wf)
      && (!n || `${r.id} ${r.correlationId} ${r.entityId} ${r.workflowName}`.toLowerCase().includes(n)));
  }, [runs, status, wf, q]);
  const counts = useMemo(() => ({ total: runs.length, failed: runs.filter((r) => r.status === 'failed').length, running: runs.filter((r) => r.status === 'running').length,
    median: (() => { const d = runs.map((r) => r.durationMs).filter((x): x is number => typeof x === 'number').sort((a, b) => a - b); return d.length ? d[Math.floor(d.length / 2)] ?? null : null; })() }), [runs]);

  return (
    <div>
      <div className="mb-4 grid gap-3 sm:grid-cols-4">
        {[{ l: 'Runs', v: String(counts.total) }, { l: 'Running now', v: String(counts.running) }, { l: 'Failed', v: String(counts.failed) }, { l: 'Median duration', v: secs(counts.median) }].map((s) => (
          <div key={s.l} className="rounded-card border border-border bg-surface px-4 py-3">
            <p className="text-caption text-fg-subtle">{s.l}</p>
            <p className="text-h2 font-semibold text-fg">{res.data ? s.v : '…'}</p>
          </div>
        ))}
      </div>

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <label className="relative min-w-[220px] flex-1">
          <span className="sr-only">Search runs</span>
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-fg-subtle" aria-hidden="true" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Run, correlation id or reference"
            className="h-10 w-full rounded-input border border-border bg-surface pl-9 pr-3 text-small text-fg placeholder:text-fg-subtle focus:outline-none focus:ring-2 focus:ring-ring" />
        </label>
        <select aria-label="Workflow" value={wf} onChange={(e) => setWf(e.target.value)} className="h-10 rounded-input border border-border bg-surface px-3 text-small text-fg">
          <option value="">All workflows</option>
          {workflows.map(([id, name]) => <option key={id} value={id}>{id} · {name}</option>)}
        </select>
        <div role="group" aria-label="Status" className="flex flex-wrap gap-1 rounded-input border border-border bg-surface p-1">
          {[['', 'All'], ['running', 'Running'], ['completed', 'Completed'], ['failed', 'Failed']].map(([id, label]) => (
            <button key={id} type="button" aria-pressed={status === id} onClick={() => setStatus(id ?? '')}
              className={cn('h-8 rounded-[6px] px-3 text-small font-medium transition-colors', status === id ? 'bg-fg text-surface' : 'text-fg-muted hover:bg-surface-2 hover:text-fg')}>{label}</button>
          ))}
        </div>
        <Button variant="outline" size="sm" leftIcon={<RotateCcw size={14} />} onClick={() => void res.refetch()} loading={res.loading && !!res.data}>Refresh</Button>
      </div>

      {res.error && !res.data && (
        <Card><p role="alert" className="text-small text-danger">The runs could not be loaded. {res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>
      )}
      {!res.data && !res.error && <div className="space-y-2">{Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-16 rounded-card" />)}</div>}
      {res.data && !shown.length && <Card><EmptyState title="No runs match" body="Clear a filter, or start a workflow from a case." className="py-8" /></Card>}

      <ul className="space-y-2">
        {shown.map((r) => (
          <RunRow key={r.id} run={r} base={base} open={open === r.id} onToggle={() => setOpen(open === r.id ? null : r.id)} onRetried={() => void res.refetch()} />
        ))}
      </ul>
    </div>
  );
}

function StatusIcon({ s }: { s: string }) {
  if (s === 'completed' || s === 'done') return <CheckCircle2 size={16} className="text-ok" aria-hidden="true" />;
  if (s === 'failed') return <XCircle size={16} className="text-danger" aria-hidden="true" />;
  if (s === 'running') return <Loader2 size={16} className="animate-spin text-primary" aria-hidden="true" />;
  return <Circle size={16} className="text-fg-subtle" aria-hidden="true" />;
}

function RunRow({ run, base, open, onToggle, onRetried }: { run: WorkflowRun; base: string; open: boolean; onToggle: () => void; onRetried: () => void }) {
  const link = entityLink(run, base);
  return (
    <li className={cn('overflow-hidden rounded-card border bg-surface transition-colors', open ? 'border-border-strong' : 'border-border')}>
      <button type="button" onClick={onToggle} aria-expanded={open}
        className="grid w-full grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-3 px-4 py-3 text-left hover:bg-surface-2 sm:grid-cols-[auto_minmax(0,2fr)_minmax(0,1.3fr)_110px_90px_auto]">
        <StatusIcon s={run.status} />
        <span className="min-w-0">
          <span className="block truncate text-small font-semibold text-fg"><span className="font-mono text-fg-muted">{run.workflowId}</span> · {run.workflowName}</span>
          <span className="block truncate text-caption text-fg-subtle">{run.id} · {formatDateTime(run.startedAt)}{run.retryCount ? ` · retry ${run.retryCount}` : ''}</span>
        </span>
        <span className="hidden min-w-0 truncate font-mono text-caption text-fg-muted sm:block">{run.entityId}</span>
        <span className="hidden sm:block"><Badge tone={STATUS_TONE[run.status] ?? 'neutral'} dot>{STATUS_LABEL[run.status] ?? run.status}</Badge></span>
        <span className="hidden text-right text-small font-medium tabular-nums text-fg sm:block">{secs(run.durationMs)}</span>
        <ChevronDown size={16} className={cn('text-fg-subtle transition-transform duration-200', open && 'rotate-180')} aria-hidden="true" />
      </button>
      {open && <RunDetail run={run} link={link} onRetried={onRetried} />}
    </li>
  );
}

function RunDetail({ run, link, onRetried }: { run: WorkflowRun; link: string | null; onRetried: () => void }) {
  const full = useApi<WorkflowRun>(`/workflows/runs/${encodeURIComponent(run.id)}`);
  const r = full.data ?? run;
  const [retrying, setRetrying] = useState(false);
  const retry = async () => {
    setRetrying(true);
    try {
      const out = await api.post<{ requestId: string }>(`/workflows/runs/${encodeURIComponent(r.id)}/retry`);
      toast.success(`Retry started as ${out.requestId}`);
      onRetried();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'The retry could not start.');
    } finally {
      setRetrying(false);
    }
  };
  const err = typeof r.error === 'string' ? r.error : r.error?.message ?? null;

  return (
    <div className="border-t border-border px-4 pb-4 pt-3">
      <div className="mb-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-caption text-fg-muted">
        <span className="inline-flex items-center gap-1.5"><AutomationEdgeMark className="h-4 w-4" /> Correlation <CopyRef value={r.correlationId} /></span>
        <span>Request <span className="font-mono text-fg">{r.id}</span></span>
        {link ? <Link to={link} className="font-medium text-primary-text underline-offset-2 hover:underline">Open {r.entityId}</Link> : <span className="font-mono">{r.entityId}</span>}
        {r.systemsTouched.length > 0 && <span>Systems: {r.systemsTouched.join(', ')}</span>}
        {r.status === 'failed' && <Button size="sm" variant="outline" leftIcon={<RotateCcw size={14} />} loading={retrying} onClick={() => void retry()} className="ml-auto">Retry</Button>}
      </div>
      {err && <p role="alert" className="mb-3 rounded-input bg-danger-soft px-3 py-2 text-small text-danger">{err}</p>}
      {r.steps.length ? <Waterfall run={r} /> : <p className="mb-3 text-small text-fg-subtle">{r.seeded ? 'A seeded historical run: it has no step detail.' : 'No steps recorded.'}</p>}
      <Logs logs={r.logs} />
    </div>
  );
}

/** Each step as a bar on a shared time axis: left = when it started after the run began, width = how long it took. */
function Waterfall({ run }: { run: WorkflowRun }) {
  const box = useRef<HTMLOListElement>(null);
  const t0 = new Date(run.startedAt).getTime();
  const spans = run.steps.map((s) => {
    const start = s.startedAt ? Math.max(0, new Date(s.startedAt).getTime() - t0) : null;
    return { ...s, start, dur: s.durationMs ?? (s.status === 'running' && start !== null ? Date.now() - t0 - start : null) };
  });
  const total = Math.max(1, run.durationMs ?? 0, ...spans.map((s) => (s.start ?? 0) + (s.dur ?? 0)));
  const slowest = spans.reduce<string | null>((acc, s) => (s.dur !== null && (acc === null || (s.dur ?? 0) > (spans.find((x) => x.id === acc)?.dur ?? 0)) ? s.id : acc), null);

  useEffect(() => {
    const bars = box.current?.querySelectorAll('[data-bar]');
    if (!bars?.length || prefersReducedMotion()) return;
    anime({ targets: bars, scaleX: [0, 1], opacity: [0.4, 1], duration: 520, delay: anime.stagger(90), easing: 'easeOutCubic' });
  }, [run.id]);

  const ticks = [0, 0.25, 0.5, 0.75, 1];
  return (
    <div className="mb-3">
      <div className="mb-1 grid grid-cols-[minmax(0,180px)_minmax(0,1fr)_64px] gap-3 text-[11px] text-fg-subtle">
        <span>Step</span>
        <span className="relative h-3">{ticks.map((t) => <span key={t} className={cn('absolute whitespace-nowrap tabular-nums', t === 0 ? '' : t === 1 ? '-translate-x-full' : '-translate-x-1/2')} style={{ left: `${t * 100}%` }}>{secs(Math.round(total * t))}</span>)}</span>
        <span className="text-right">Took</span>
      </div>
      <ol ref={box} className="space-y-1" aria-label="Steps and their durations">
        {spans.map((s) => {
          const left = s.start === null ? 0 : (s.start / total) * 100;
          const width = s.dur === null ? 0 : Math.max(0.8, (s.dur / total) * 100);
          const color = s.status === 'failed' ? 'var(--status-critical)' : s.status === 'running' ? 'var(--series-1)' : s.id === slowest ? 'var(--series-2)' : 'var(--series-1)';
          return (
            <li key={s.id} className="grid grid-cols-[minmax(0,180px)_minmax(0,1fr)_64px] items-center gap-3" title={s.description ?? undefined}>
              <span className="flex min-w-0 items-center gap-2 text-small text-fg"><StatusIcon s={s.status} /><span className="truncate">{s.label}</span></span>
              <span className="relative h-5 rounded-[4px]" style={{ background: 'color-mix(in srgb, var(--chart-grid) 45%, transparent)' }}>
                {ticks.slice(1, -1).map((t) => <span key={t} aria-hidden="true" className="absolute inset-y-0 w-px" style={{ left: `${t * 100}%`, background: 'var(--chart-grid)' }} />)}
                {width > 0 && <span data-bar className={cn('absolute inset-y-0.5 origin-left rounded-[4px]', s.status === 'running' && 'animate-pulse')}
                  style={{ left: `${left}%`, width: `${width}%`, background: color }} />}
              </span>
              <span className={cn('text-right text-small tabular-nums', s.id === slowest ? 'font-semibold text-fg' : 'text-fg-muted')}>{s.status === 'pending' ? 'Not run' : secs(s.dur)}</span>
            </li>
          );
        })}
      </ol>
      {slowest && <p className="mt-2 flex items-center gap-1.5 text-caption text-fg-subtle"><span aria-hidden="true" className="h-2.5 w-2.5 rounded-[3px]" style={{ background: 'var(--series-2)' }} />Longest step</p>}
    </div>
  );
}

function Logs({ logs }: { logs: RunLog[] }) {
  const [all, setAll] = useState(false);
  if (!logs.length) return null;
  const shown = all ? logs : logs.slice(-8);
  return (
    <div>
      <div className="mb-1 flex items-center justify-between">
        <p className="text-caption font-medium text-fg-muted">Logs ({logs.length})</p>
        {logs.length > 8 && <button type="button" onClick={() => setAll(!all)} className="text-caption font-medium text-primary-text hover:underline">{all ? 'Show the last 8' : 'Show all'}</button>}
      </div>
      <ol className="max-h-64 overflow-auto rounded-input border border-border bg-surface-2 p-2 font-mono text-[12px] leading-relaxed">
        {shown.map((l, i) => (
          <li key={i} className="flex gap-2">
            <span className="shrink-0 text-fg-subtle">{formatTime(l.at)}</span>
            <span className={cn('shrink-0 uppercase', l.level === 'error' ? 'text-danger' : l.level === 'warn' || l.level === 'warning' ? 'text-warn' : 'text-fg-subtle')}>{l.level}</span>
            <span className="min-w-0 break-words text-fg">{l.message}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

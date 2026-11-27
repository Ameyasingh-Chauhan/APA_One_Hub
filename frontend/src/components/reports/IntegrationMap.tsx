/** The system integration map (docs/05 §9 tab 4): AutomationEdge at the hub, the eight systems around it. An edge animates while
 *  a workflow is calling that system right now (polled from the server's live runs) and settles green or red; the cards carry each
 *  system's real statistics from the workflow runs, and every system has a Run a test call button that goes through WF-00. */
import { useCallback, useEffect, useState } from 'react';
import { BadgeCheck, Calculator, CheckCircle2, CreditCard, Database, FolderArchive, Loader2, Mail, MessageSquareText, Play, Sparkles, XCircle, type LucideIcon } from 'lucide-react';
import { AutomationEdgeLogo, AutomationEdgeMark } from '@/components/shell/AutomationEdgeLogo';
import { Badge, Button, Card, Skeleton } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatRelative, formatTime } from '@/lib/format';
import type { LiveState, SystemStat } from '@/lib/reportTypes';
import { useApi } from '@/lib/useApi';
import { useWorkflowRun } from '@/lib/workflow';
import type { StepDef } from '@/lib/caseTypes';
import { toast } from '@/store/toast';

const ICON: Record<string, LucideIcon> = { VERTEX_AI: Sparkles, APAG_CORE: Database, DMS: FolderArchive, PAYMENT_GATEWAY: CreditCard, DMVIC: BadgeCheck,
  RATING_ENGINE: Calculator, MAIL: Mail, SMS: MessageSquareText };
const ORDER = ['VERTEX_AI', 'APAG_CORE', 'DMS', 'PAYMENT_GATEWAY', 'DMVIC', 'RATING_ENGINE', 'MAIL', 'SMS'];
const SHORT: Record<string, string> = { VERTEX_AI: 'Vertex AI', APAG_CORE: 'APAG Core', DMS: 'Documents', PAYMENT_GATEWAY: 'Payments', DMVIC: 'DMVIC',
  RATING_ENGINE: 'Rating', MAIL: 'Mail', SMS: 'SMS' };

function useLive(enabled: boolean): LiveState | null {
  const [live, setLive] = useState<LiveState | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const tick = () => api.get<LiveState>('/integration/live').then((l) => alive && setLive(l)).catch(() => undefined);
    void tick();
    const t = window.setInterval(() => { if (document.visibilityState === 'visible') void tick(); }, 1500);
    return () => { alive = false; window.clearInterval(t); };
  }, [enabled]);
  return live;
}

/** The diagram. `compact` is the dashboard version: no labels under the nodes beyond the short name. */
export function SystemDiagram({ live, stats, compact = false, onPick, selected }: { live: LiveState | null; stats?: SystemStat[]; compact?: boolean; onPick?: (id: string) => void; selected?: string | null }) {
  const W = 640, H = compact ? 300 : 360, cx = W / 2, cy = H / 2;
  const rx = compact ? 245 : 255, ry = compact ? 112 : 138;
  const recent = new Set((live?.feed ?? []).filter((f) => Date.now() - new Date(f.at).getTime() < 8000).map((f) => `${f.system}:${f.state}`));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`AutomationEdge connected to ${ORDER.length} systems.${live?.calling.length ? ` Calling now: ${live.calling.join(', ')}.` : ' Idle.'}`}>
      <defs>
        <radialGradient id="hubglow"><stop offset="0%" stopColor="var(--primary)" stopOpacity="0.18" /><stop offset="100%" stopColor="var(--primary)" stopOpacity="0" /></radialGradient>
      </defs>
      <circle cx={cx} cy={cy} r={compact ? 70 : 86} fill="url(#hubglow)" className={cn(live?.active.length ? 'hub-breathe' : '')} />
      {ORDER.map((id, i) => {
        const a = (i / ORDER.length) * Math.PI * 2 - Math.PI / 2;
        const x = cx + rx * Math.cos(a), y = cy + ry * Math.sin(a);
        const calling = live?.calling.includes(id);
        const err = recent.has(`${id}:error`);
        const ok = recent.has(`${id}:done`);
        const stroke = calling ? 'var(--series-1)' : err ? 'var(--status-critical)' : ok ? 'var(--status-good)' : 'var(--chart-grid)';
        const Icon = ICON[id] ?? Database;
        const st = stats?.find((s) => s.id === id);
        return (
          <g key={id}>
            <line x1={cx} y1={cy} x2={x} y2={y} stroke="var(--chart-grid)" strokeWidth={2} />
            <line x1={cx} y1={cy} x2={x} y2={y} stroke={stroke} strokeWidth={calling ? 3 : 2} strokeLinecap="round"
              className={calling ? 'edge-flow' : undefined} style={{ transition: 'stroke 300ms ease-out' }} strokeDasharray={calling ? '6 10' : undefined} />
            <g transform={`translate(${x}, ${y})`} className={onPick ? 'cursor-pointer' : undefined} onClick={() => onPick?.(id)} role={onPick ? 'button' : undefined}
              tabIndex={onPick ? 0 : undefined} aria-label={onPick ? `${SHORT[id]}: details` : undefined}
              onKeyDown={(e) => { if (onPick && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onPick(id); } }}>
              <circle r={compact ? 22 : 26} fill="var(--surface)" stroke={selected === id ? 'var(--primary)' : calling ? 'var(--series-1)' : 'var(--border-strong)'} strokeWidth={selected === id || calling ? 2.5 : 1.5}
                className={calling ? 'node-pulse' : undefined} />
              <Icon x={compact ? -10 : -11} y={compact ? -10 : -11} width={compact ? 20 : 22} height={compact ? 20 : 22} color={calling ? 'var(--series-1)' : 'var(--fg-muted)'} aria-hidden="true" />
              <text y={compact ? 38 : 44} textAnchor="middle" fontSize={12} fontWeight={600} fill="var(--fg)">{SHORT[id]}</text>
              {!compact && st && <text y={60} textAnchor="middle" fontSize={10.5} fill="var(--fg-subtle)">{st.callsToday} today{st.avgLatencyMs ? ` · ${st.avgLatencyMs} ms` : ''}</text>}
            </g>
          </g>
        );
      })}
      <g transform={`translate(${cx}, ${cy})`}>
        <rect x={compact ? -62 : -74} y={compact ? -24 : -28} width={compact ? 124 : 148} height={compact ? 48 : 56} rx={14} fill="var(--surface)" stroke="var(--border-strong)" />
        <foreignObject x={compact ? -54 : -64} y={compact ? -16 : -18} width={compact ? 108 : 128} height={compact ? 32 : 36}>
          <div className="flex h-full items-center justify-center"><AutomationEdgeLogo className={compact ? 'h-5' : 'h-6'} /></div>
        </foreignObject>
      </g>
    </svg>
  );
}

function TestButton({ id, onDone }: { id: string; onDone: () => void }) {
  const [run, setRun] = useState<{ requestId: string; steps: StepDef[] } | null>(null);
  const live = useWorkflowRun(run?.requestId ?? null, run?.steps ?? []);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (live.status === 'completed') { toast.success(`${SHORT[id]} answered`, `${String(live.result?.latencyMs ?? '')} ms${live.result?.simulated ? ' · simulated' : ''}`); onDone(); }
    if (live.status === 'failed') { toast.error(`${SHORT[id]} test failed`, live.error?.message); onDone(); }
  }, [live.status, live.result, live.error, id, onDone]);
  const go = async () => {
    setBusy(true);
    try {
      setRun(await api.post<{ requestId: string; steps: StepDef[] }>(`/integration/test/${id}`));
    } catch (e) {
      toast.error('Test not started', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBusy(false);
    }
  };
  const running = live.status === 'running' || live.status === 'connecting';
  return (
    <div className="flex items-center gap-2">
      <Button size="sm" variant="outline" loading={busy} disabled={running} leftIcon={running ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} onClick={() => void go()}>
        {running ? (live.steps.find((s) => s.status === 'running')?.label ?? 'Testing…') : 'Run a test call'}</Button>
      {live.status === 'completed' && <span className="inline-flex items-center gap-1 text-caption font-medium text-ok"><CheckCircle2 size={14} aria-hidden="true" />{String(live.result?.latencyMs ?? '')} ms</span>}
      {live.status === 'failed' && <span className="inline-flex items-center gap-1 text-caption font-medium text-danger"><XCircle size={14} aria-hidden="true" />Failed</span>}
    </div>
  );
}

/** The full page: diagram, per-system cards and the live activity log. */
export function IntegrationMap() {
  const sys = useApi<{ asOf: string; systems: SystemStat[]; vertex: { model: string | null; mode: string } }>('/integration/systems');
  const live = useLive(true);
  const [picked, setPicked] = useState<string | null>(null);
  const refetch = sys.refetch;
  const refresh = useCallback(() => { void refetch(); }, [refetch]);
  const stats = sys.data?.systems ?? [];
  const ordered = ORDER.map((id) => stats.find((s) => s.id === id)).filter((s): s is SystemStat => !!s);
  return (
    <div className="space-y-5">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div><h3 className="text-h3 font-semibold text-fg">Orchestrated by AutomationEdge</h3>
            <p className="text-caption text-fg-subtle">{live?.active.length ? `${live.active.length} workflow${live.active.length === 1 ? '' : 's'} running now` : 'Idle. Run a test call or start an extraction to see the edges light up.'}</p></div>
          {sys.data && <Badge tone={sys.data.vertex.mode === 'vertex' ? 'ok' : 'warn'} dot>Gemini {sys.data.vertex.mode === 'vertex' ? `live · ${sys.data.vertex.model}` : 'fallback mode'}</Badge>}
        </div>
        <div className="mx-auto mt-2 max-w-3xl"><SystemDiagram live={live} stats={stats} onPick={(id) => { setPicked(id); document.getElementById(`sys-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }); }} selected={picked} /></div>
        {live && live.active.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-2">{live.active.map((a) => <li key={a.id}><Badge tone="info" dot>{a.workflowId} · {a.step ?? 'starting'} · {a.entityId}</Badge></li>)}</ul>
        )}
      </Card>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="grid gap-4 sm:grid-cols-2">
          {!sys.data && Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-44" />)}
          {ordered.map((s) => {
            const Icon = ICON[s.id] ?? Database;
            const calling = live?.calling.includes(s.id);
            return (
              <Card key={s.id} id={`sys-${s.id}`} className={cn('transition-[border-color,box-shadow]', picked === s.id && 'border-primary shadow-md', calling && 'border-[var(--series-1)]')}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex min-w-0 items-center gap-3">
                    <span className={cn('grid h-10 w-10 shrink-0 place-items-center rounded-input', calling ? 'bg-info-soft text-info' : 'bg-surface-2 text-fg-muted')}><Icon size={18} aria-hidden="true" /></span>
                    <span className="min-w-0"><span className="block font-semibold text-fg">{s.label}</span><span className="block truncate text-caption text-fg-subtle">{s.role}</span></span>
                  </div>
                  <Badge tone={s.mode === 'live' ? 'ok' : s.mode === 'fallback' ? 'warn' : 'neutral'}>{s.mode === 'live' ? 'Live' : s.mode === 'fallback' ? 'Fallback' : 'Simulated'}</Badge>
                </div>
                <dl className="mt-4 grid grid-cols-3 gap-2 text-center">
                  <div className="rounded-input bg-surface-2 p-2"><dt className="text-[11px] text-fg-subtle">Calls today</dt><dd className="text-h3 font-semibold text-fg">{s.callsToday}</dd></div>
                  <div className="rounded-input bg-surface-2 p-2"><dt className="text-[11px] text-fg-subtle">Avg latency</dt><dd className="text-h3 font-semibold text-fg">{s.avgLatencyMs ? `${s.avgLatencyMs}` : '—'}<span className="text-caption font-normal text-fg-subtle">{s.avgLatencyMs ? ' ms' : ''}</span></dd></div>
                  <div className="rounded-input bg-surface-2 p-2"><dt className="text-[11px] text-fg-subtle">Success</dt><dd className="text-h3 font-semibold text-fg">{s.successRate === null ? '—' : `${Math.round(s.successRate * 100)}%`}</dd></div>
                </dl>
                {s.successRate !== null && (
                  <div className="mt-2 h-1.5 overflow-hidden rounded-full" style={{ background: 'color-mix(in srgb, var(--status-good) 18%, transparent)' }} aria-hidden="true">
                    <div className="h-full rounded-full" style={{ width: `${s.successRate * 100}%`, background: s.successRate >= 0.95 ? 'var(--status-good)' : s.successRate >= 0.8 ? 'var(--status-warning)' : 'var(--status-critical)' }} />
                  </div>
                )}
                <p className="mt-2 text-caption text-fg-subtle">{s.lastCallAt ? `Last call ${formatRelative(s.lastCallAt)} · ${s.lastWorkflow}` : 'No calls yet'} · {s.calls} in total</p>
                <div className="mt-3"><TestButton id={s.id} onDone={refresh} /></div>
              </Card>
            );
          })}
        </div>
        <Card title="Live activity" subtitle="Edges as they fire, newest first" className="h-fit xl:sticky xl:top-[88px]">
          {!live?.feed.length ? <p className="text-small text-fg-subtle">Nothing yet. Run a test call to watch it here.</p> : (
            <ol className="max-h-[420px] space-y-1.5 overflow-y-auto text-caption" aria-live="polite">
              {live.feed.map((f, i) => (
                <li key={`${f.at}-${i}`} className="flex items-center gap-2">
                  <span className="w-11 shrink-0 font-mono text-fg-subtle">{formatTime(f.at)}</span>
                  <span className={cn('h-2 w-2 shrink-0 rounded-full', f.state === 'calling' ? 'bg-[var(--series-1)]' : f.state === 'error' ? 'bg-[var(--status-critical)]' : 'bg-[var(--status-good)]')} aria-hidden="true" />
                  <span className="min-w-0 truncate text-fg"><strong className="font-semibold">{SHORT[f.system] ?? f.system}</strong> {f.state === 'calling' ? 'called' : f.state === 'error' ? 'failed' : 'answered'} · {f.workflow}</span>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
    </div>
  );
}

/** The dashboard version: the diagram only, live. */
export function IntegrationCompact() {
  const live = useLive(true);
  return (
    <div>
      <SystemDiagram live={live} compact />
      <p className="mt-1 flex items-center justify-center gap-2 text-caption text-fg-subtle"><AutomationEdgeMark className="h-4" />
        {live?.active.length ? `${live.active.length} running · ${live.calling.map((c) => SHORT[c]).join(', ') || 'between calls'}` : 'Idle'}</p>
    </div>
  );
}

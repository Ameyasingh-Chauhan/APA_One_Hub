import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { AlertTriangle, CheckCircle2, ChevronDown, FileText, Gauge, RotateCcw, Sparkles, Terminal, XCircle } from 'lucide-react';
import { Button, Card } from '@/components/ui';
import { cn } from '@/lib/cn';
import type { StepDef } from '@/lib/caseTypes';
import { useNow } from '@/lib/hooks';
import { countUp, D, EASE } from '@/lib/motion';
import { useWorkflowRun, type RunState } from '@/lib/workflow';
import { ItemCards } from './ItemCards';
import { Connector, PipelineNode } from './PipelineNode';
import { ProgressRing } from './ProgressRing';
import { stageIcon } from './stageIcons';
import { SystemFlow } from './SystemFlow';

interface ProcessRunnerProps {
  requestId: string | null;
  title: string;
  steps: StepDef[];
  /** Called once when the run completes. */
  onCompleted?: (result: Record<string, unknown>) => void;
  /** Failed run → the Retry button. */
  onRetry?: () => void;
  /** Failed run → "Continue manually" (leave the pipeline and carry on by hand). */
  onContinueManually?: () => void;
  /** Content of the result panel that slides up when the run completes. */
  renderResult?: (result: Record<string, unknown>, run: RunState) => ReactNode;
  className?: string;
}

const fmtElapsed = (ms: number) => (ms < 10_000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms / 1000)} s`);
const READ = new Set(['extracted', 'fallback', 'skipped', 'unreadable', 'failed']);

/** A number that counts up to its new value whenever it changes. */
function Counter({ value, suffix = '' }: { value: number; suffix?: string }) {
  const [v, setV] = useState(0);
  const last = useRef(0);
  useEffect(() => {
    const stop = countUp(last.current, value, setV, D.slow);
    last.current = value;
    return stop;
  }, [value]);
  return <>{v}{suffix}</>;
}

function Stat({ Icon, label, children }: { Icon: typeof FileText; label: string; children: ReactNode }) {
  return (
    <div className="rounded-card border border-border bg-surface-2 px-4 py-3">
      <p className="flex items-center gap-1.5 text-caption text-fg-subtle"><Icon size={13} aria-hidden="true" />{label}</p>
      <p className="tabular mt-0.5 text-h2 font-semibold text-fg">{children}</p>
    </div>
  );
}

/** The live pipeline for any workflow (extraction, validation, policy generation, payment, claims, core push).
 *  It renders only what the server reports: steps, per-document lanes, systems touched, the log and the result.
 *
 *  Layout: A hero (progress ring, what is happening now, live counters) · B stage strip with an icon per stage ·
 *  C document lanes · D systems map · E activity log · F failure / result. */
export function ProcessRunner({ requestId, title, steps, onCompleted, onRetry, onContinueManually, renderResult, className }: ProcessRunnerProps) {
  const run = useWorkflowRun(requestId, steps);
  const [logOpen, setLogOpen] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);
  const reported = useRef<string | null>(null);
  const running = run.status === 'running' || run.status === 'connecting';
  const now = useNow(250);
  const elapsed = run.startedAt ? (run.finishedAt ?? now.getTime()) - run.startedAt : 0;

  useEffect(() => {
    if (run.status === 'completed' && run.result && reported.current !== run.requestId) {
      reported.current = run.requestId;
      onCompleted?.(run.result);
    }
  }, [run.status, run.result, run.requestId, onCompleted]);

  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [run.logs.length, logOpen]);

  const declared = Array.from(new Set(steps.flatMap((s) => s.systems ?? [])));
  const systems = Array.from(new Set([...declared, ...Object.keys(run.systems)]));
  const failedIndex = run.steps.findIndex((s) => s.status === 'failed');
  const current = run.steps.find((s) => s.status === 'running');

  const progress = useMemo(() => {
    if (run.steps.length === 0) return 0;
    if (run.status === 'completed') return 1;
    const done = run.steps.reduce((n, s) => n + (s.status === 'done' ? 1 : s.status === 'running' ? Math.min(0.9, s.progress || 0.35) : 0), 0);
    return done / run.steps.length;
  }, [run.steps, run.status]);

  const stats = useMemo(() => {
    const items = run.itemOrder.map((id) => run.items[id]).filter((i): i is NonNullable<typeof i> => i !== undefined);
    const hasExtract = run.steps.some((s) => s.id === 'extract');
    const read = items.filter((i) => READ.has(i.status) || (!hasExtract && i.status === 'classified')).length;
    const fields = items.reduce((n, i) => n + (typeof i.data.fields === 'number' ? (i.data.fields as number) : 0), 0);
    const confs = items.map((i) => i.data.avgConfidence).filter((c): c is number => typeof c === 'number');
    const avg = confs.length ? Math.round((confs.reduce((a, b) => a + b, 0) / confs.length) * 100) : null;
    return { total: items.length, read, fields, avg, hasExtract };
  }, [run.items, run.itemOrder, run.steps]);

  const headline = run.status === 'failed' ? 'Stopped'
    : run.status === 'completed' ? 'All steps complete'
      : current ? current.label : run.status === 'connecting' ? 'Starting…' : 'Waiting…';
  const sub = run.status === 'failed' ? (failedIndex >= 0 ? `“${run.steps[failedIndex]?.label}” did not finish` : 'This run did not finish')
    : run.status === 'completed' ? `Finished in ${fmtElapsed(elapsed)}`
      : (current?.detail ?? current?.description ?? 'Connecting to the workflow engine');

  return (
    <Card className={className} aria-busy={running}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-h3 font-semibold text-fg">{title}</h2>
          <p className="mt-0.5 font-mono text-caption text-fg-subtle">
            {run.requestId ?? 'starting…'}
            {run.transport === 'polling' && <span className="ml-2 font-sans text-warn">· live updates paused, checking every second</span>}
          </p>
        </div>
        <StatusBadge status={run.status} />
      </div>

      {/* A · hero: where are we, what is happening now, what has been found so far */}
      <div className="mt-5 grid items-center gap-5 rounded-card border border-border bg-gradient-to-br from-surface to-surface-2 p-4 sm:grid-cols-[auto_1fr] md:grid-cols-[auto_1fr_auto]">
        <ProgressRing value={progress} done={run.status === 'completed'} failed={run.status === 'failed'} />
        <div className="min-w-0">
          <p className="text-caption font-medium uppercase tracking-wide text-fg-subtle">{running ? 'Now' : run.status === 'completed' ? 'Done' : 'Status'}</p>
          <p className="mt-0.5 truncate text-h3 font-semibold text-fg" aria-live="polite">{headline}</p>
          <p className={cn('mt-1 line-clamp-2 text-small', run.status === 'failed' ? 'text-danger' : 'text-fg-muted')}>{sub}</p>
          <p className="tabular mt-2 text-caption text-fg-subtle" aria-label="Elapsed time">{run.startedAt ? `${fmtElapsed(elapsed)} elapsed` : ''}</p>
        </div>
        {stats.total > 0 && (
          <div className="col-span-full grid grid-cols-3 gap-3 md:col-span-1 md:w-[340px]">
            <Stat Icon={FileText} label="Documents"><Counter value={stats.read} /><span className="text-small font-medium text-fg-subtle"> / {stats.total}</span></Stat>
            {stats.hasExtract ? <Stat Icon={Sparkles} label="Fields found"><Counter value={stats.fields} /></Stat> : <Stat Icon={Sparkles} label="Identified"><Counter value={stats.read} /></Stat>}
            <Stat Icon={Gauge} label="Confidence">{stats.avg === null ? <span className="text-fg-subtle">—</span> : <Counter value={stats.avg} suffix="%" />}</Stat>
          </div>
        )}
      </div>

      {/* B · the stages */}
      <ol className="mt-7 flex flex-col md:flex-row" aria-label="Progress">
        {run.steps.map((s, i) => (
          <li key={s.id} className="relative flex gap-3 pb-7 last:pb-0 md:flex-1 md:flex-col md:items-center md:gap-3 md:pb-0 md:text-center"
            aria-current={s.status === 'running' ? 'step' : undefined}>
            {i < run.steps.length - 1 && <Connector filled={s.status === 'done'} active={s.status === 'done' && run.steps[i + 1]?.status === 'running'} />}
            <PipelineNode status={s.status} index={i} Icon={stageIcon(s.id)} />
            <div className="min-w-0 pt-1 md:pt-0">
              <p className={cn('text-small', s.status === 'pending' ? 'text-fg-subtle' : 'font-semibold text-fg')}>{s.label}</p>
              <p className={cn('mt-0.5 line-clamp-2 text-caption md:px-1', s.status === 'failed' ? 'text-danger' : 'text-fg-subtle')}>
                {s.status === 'running' ? (s.detail ?? s.description) : s.status === 'pending' ? s.description : s.detail}
              </p>
              {s.status === 'done' && s.durationMs != null && <p className="tabular mt-0.5 text-caption text-fg-subtle">{fmtElapsed(s.durationMs)}</p>}
              {s.warning && <p className="mt-0.5 flex items-start gap-1 text-caption text-warn md:justify-center"><AlertTriangle size={12} className="mt-0.5 shrink-0" aria-hidden="true" /><span>{s.warning}</span></p>}
            </div>
            <span className="sr-only">{`Step ${i + 1} of ${run.steps.length}, ${s.status}`}</span>
          </li>
        ))}
      </ol>

      {/* C · per-document lanes */}
      {run.itemOrder.length > 0 && <div className="mt-7"><ItemCards items={run.items} order={run.itemOrder} /></div>}

      {/* D · the systems map */}
      {systems.length > 0 && <div className="mt-7 border-t border-border pt-5"><SystemFlow systems={systems} states={run.systems} /></div>}

      {/* E · the live log */}
      <div className="mt-5">
        <button type="button" onClick={() => setLogOpen((o) => !o)} aria-expanded={logOpen}
          className="flex items-center gap-1.5 text-caption font-medium text-fg-subtle hover:text-fg">
          <Terminal size={13} aria-hidden="true" />Activity log ({run.logs.length})
          <ChevronDown size={13} className={cn('transition-transform duration-200', logOpen && 'rotate-180')} aria-hidden="true" />
        </button>
        {logOpen && (
          <div ref={logRef} role="log" className="mt-2 max-h-40 overflow-y-auto rounded-input border border-border bg-surface-2 p-3 font-mono text-caption leading-5">
            {run.logs.length === 0 && <p className="text-fg-subtle">Waiting for the first event…</p>}
            {run.logs.map((l, i) => (
              <p key={i} className={cn(l.level === 'error' ? 'text-danger' : l.level === 'warn' ? 'text-warn' : 'text-fg-muted')}>
                <span className="mr-2 text-fg-subtle">{l.at ? new Date(l.at).toTimeString().slice(0, 8) : ''}</span>{l.message}
              </p>
            ))}
          </div>
        )}
      </div>

      {/* F · failure */}
      <AnimatePresence>
        {run.status === 'failed' && run.error && (
          <motion.div role="alert" initial={{ opacity: 0, transform: 'translateY(12px)' }} animate={{ opacity: 1, transform: 'translateY(0px)' }}
            exit={{ opacity: 0 }} transition={{ duration: 0.24, ease: EASE.out }}
            className="mt-5 rounded-card border border-danger bg-danger-soft p-4">
            <p className="flex items-center gap-2 font-semibold text-danger"><XCircle size={18} aria-hidden="true" />
              {failedIndex >= 0 ? `“${run.steps[failedIndex]?.label}” did not finish` : 'This run did not finish'}
            </p>
            <p className="mt-1 text-small text-fg-muted">{run.error.message}</p>
            <p className="mt-1 font-mono text-caption text-fg-subtle">{run.error.code}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {run.error.recoverable && onRetry && <Button size="sm" leftIcon={<RotateCcw size={14} />} onClick={onRetry}>Retry</Button>}
              {onContinueManually && <Button size="sm" variant="outline" onClick={onContinueManually}>Continue manually</Button>}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* G · the result panel */}
      <AnimatePresence>
        {run.status === 'completed' && run.result && renderResult && (
          <motion.div initial={{ opacity: 0, transform: 'translateY(16px)' }} animate={{ opacity: 1, transform: 'translateY(0px)' }}
            transition={{ duration: 0.32, ease: EASE.out }}
            className={cn('mt-5 rounded-card border p-4', run.result.source === 'fallback' ? 'border-warn bg-warn-soft' : 'border-ok bg-ok-soft')}>
            {renderResult(run.result, run)}
          </motion.div>
        )}
      </AnimatePresence>
    </Card>
  );
}

function StatusBadge({ status }: { status: RunState['status'] }) {
  const map = {
    idle: ['Idle', 'bg-neutral-soft text-fg-muted'], connecting: ['Starting', 'bg-info-soft text-info'],
    running: ['Running', 'bg-info-soft text-info'], completed: ['Completed', 'bg-ok-soft text-ok'], failed: ['Failed', 'bg-danger-soft text-danger'],
  } as const;
  const [label, cls] = map[status];
  return (
    <span className={cn('inline-flex h-6 items-center gap-1.5 rounded-full px-2.5 text-caption font-semibold', cls)}>
      {status === 'completed' ? <CheckCircle2 size={12} aria-hidden="true" /> : <span className={cn('h-1.5 w-1.5 rounded-full bg-current', (status === 'running' || status === 'connecting') && 'animate-pulse')} aria-hidden="true" />}
      {label}
    </span>
  );
}

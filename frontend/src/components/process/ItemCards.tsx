import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Check, Scissors } from 'lucide-react';
import { DocThumb } from '@/components/documents/DocThumb';
import { cn } from '@/lib/cn';
import { anime, animate, countUp, D, E, prefersReducedMotion } from '@/lib/motion';
import type { RunItem } from '@/lib/workflow';

type Tone = 'idle' | 'busy' | 'ok' | 'warn' | 'bad';

const pct = (v: unknown) => (typeof v === 'number' ? `${Math.round(v * 100)}%` : null);

function describe(item: RunItem): { text: string; tone: Tone } {
  const d = item.data;
  switch (item.status) {
    case 'queued':
    case 'received':
      return { text: item.status === 'received' ? 'Received' : 'Queued', tone: 'idle' };
    case 'classifying':
      return { text: 'Working out what this is…', tone: 'busy' };
    case 'classified':
      return { text: `${(d.label as string) ?? 'Classified'}${pct(d.confidence) ? ` · ${pct(d.confidence)}` : ''}`, tone: d.source === 'fallback' ? 'warn' : 'ok' };
    case 'split':
      return { text: `Split into ${(d.into as string[] | undefined)?.length ?? 'several'} documents`, tone: 'ok' };
    case 'prepared':
      return { text: 'Pages ready', tone: 'idle' };
    case 'extracting':
      return { text: 'Reading with Gemini…', tone: 'busy' };
    case 'extracted':
      return { text: d.cached ? 'Read · from cache' : 'Read with Gemini', tone: 'ok' };
    case 'fallback':
      return { text: `Fallback mode, AI unavailable${typeof d.fields === 'number' ? ` · ${d.fields} placeholder fields` : ''}`, tone: 'warn' };
    case 'skipped':
      return { text: 'Kept on file; nothing to read', tone: 'idle' };
    case 'unreadable':
      return { text: (d.error as string) ?? 'Could not be opened', tone: 'bad' };
    case 'failed':
      return { text: (d.error as string) ?? 'Failed', tone: 'bad' };
    default:
      return { text: item.status, tone: 'idle' };
  }
}

/** How far a document has got: received → classified → read. Drives the three-dot track under each card. */
function reached(status: string): 0 | 1 | 2 | 3 {
  if (['extracted', 'fallback', 'skipped'].includes(status)) return 3;
  if (['classified', 'prepared', 'extracting', 'split'].includes(status)) return 2;
  if (['queued', 'received', 'classifying'].includes(status)) return 1;
  return 0;
}

const TEXT = { idle: 'text-fg-subtle', busy: 'text-fg-muted', ok: 'text-ok', warn: 'text-warn', bad: 'text-danger' };
const TRACK = ['Received', 'Classified', 'Read'];

/** A thin ring that fills to the document's average confidence once it has been read. */
function ConfidenceDial({ value, tone }: { value: number; tone: Tone }) {
  const arc = useRef<SVGCircleElement>(null);
  const r = 15;
  const c = 2 * Math.PI * r;
  useEffect(() => {
    if (arc.current) animate({ targets: arc.current, strokeDashoffset: [c, c * (1 - value)], duration: 800, easing: E.out });
  }, [value, c]);
  const colour = tone === 'warn' ? 'var(--warn)' : value >= 0.9 ? 'var(--ok)' : value >= 0.7 ? 'var(--warn)' : 'var(--danger)';
  return (
    <span className="relative grid h-10 w-10 shrink-0 place-items-center" aria-label={`${Math.round(value * 100)}% average confidence`} role="img">
      <svg width="40" height="40" viewBox="0 0 40 40" className="-rotate-90">
        <circle cx="20" cy="20" r={r} fill="none" stroke="var(--border)" strokeWidth="3.5" />
        <circle ref={arc} cx="20" cy="20" r={r} fill="none" stroke={colour} strokeWidth="3.5" strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c} />
      </svg>
      <span className="tabular absolute text-[10px] font-semibold text-fg">{Math.round(value * 100)}</span>
    </span>
  );
}

function FieldCount({ n }: { n: number }) {
  const [v, setV] = useState(0);
  useEffect(() => countUp(0, n, setV, D.pipeline), [n]);
  return <>{v}</>;
}

/** The thumbnail with a laser line sweeping over it while the document is being worked on. */
function ScanThumb({ docId, scanning, split }: { docId: string; scanning: boolean; split: boolean }) {
  const laser = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!scanning || prefersReducedMotion() || !laser.current) return;
    const inst = anime({ targets: laser.current, top: ['4%', '92%'], duration: 1100, easing: 'easeInOutSine', direction: 'alternate', loop: true });
    return () => inst.pause();
  }, [scanning]);
  if (split) {
    return <span className="grid h-[72px] w-14 shrink-0 place-items-center rounded-md bg-surface-2 text-fg-subtle"><Scissors size={18} aria-hidden="true" /></span>;
  }
  return (
    <span className="relative block h-[72px] w-14 shrink-0 overflow-hidden rounded-md">
      <DocThumb docId={docId} className="h-[72px] w-14" />
      {scanning && (
        <>
          <span aria-hidden="true" className="absolute inset-0 bg-primary opacity-[0.07]" />
          <span ref={laser} aria-hidden="true" className="absolute inset-x-0 h-0.5 bg-primary shadow-[0_0_10px_2px_var(--primary)]" style={{ top: '4%' }} />
        </>
      )}
    </span>
  );
}

/** One lane per document, driven by the run's `item` events: thumbnail with a scanning laser, a received →
 *  classified → read track, then the field count and a confidence dial once it has been read. */
export function ItemCards({ items, order }: { items: Record<string, RunItem>; order: string[] }) {
  const list = useRef<HTMLUListElement>(null);
  const seen = useRef(new Set<string>());
  useEffect(() => {
    // Each new document slides in once as it joins the run.
    const fresh = Array.from(list.current?.querySelectorAll<HTMLElement>('[data-lane]') ?? []).filter((el) => !seen.current.has(el.dataset.lane ?? ''));
    fresh.forEach((el) => seen.current.add(el.dataset.lane ?? ''));
    if (fresh.length) animate({ targets: fresh, opacity: [0, 1], translateY: [10, 0], delay: anime.stagger(70), duration: D.base, easing: E.out });
  }, [order.length]);

  if (order.length === 0) return null;
  return (
    <ul ref={list} className="grid gap-3 sm:grid-cols-2" aria-label="Documents">
      {order.map((id) => {
        const item = items[id];
        if (!item) return null;
        const { text, tone } = describe(item);
        const issue = (item.data.issue as string | null | undefined) ?? null;
        const step = reached(item.status);
        const failed = tone === 'bad';
        const read = item.status === 'extracted' || item.status === 'fallback';
        const avg = typeof item.data.avgConfidence === 'number' ? (item.data.avgConfidence as number) : null;
        return (
          <li key={id} data-lane={id} className={cn('rounded-card border bg-surface p-3 transition-colors duration-300',
            tone === 'busy' ? 'border-primary' : tone === 'warn' ? 'border-warn' : failed ? 'border-danger' : 'border-border')}>
            <div className="flex gap-3">
              <ScanThumb docId={id} scanning={tone === 'busy'} split={item.status === 'split'} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-small font-semibold text-fg" title={item.data.filename as string}>{item.data.filename as string}</p>
                <p className={cn('mt-0.5 flex items-center gap-1.5 text-caption', TEXT[tone])}>
                  {tone === 'warn' && <AlertTriangle size={13} aria-hidden="true" />}
                  <span className="truncate">{text}</span>
                </p>
                {read && typeof item.data.fields === 'number' && (
                  <p className="mt-1.5 text-caption text-fg-subtle"><span className="tabular text-h3 font-semibold text-fg"><FieldCount n={item.data.fields as number} /></span> fields found</p>
                )}
              </div>
              {read && avg !== null && <ConfidenceDial value={avg} tone={tone} />}
            </div>
            <ol className="mt-3 flex items-center gap-1.5" aria-label="Progress for this document">
              {TRACK.map((label, i) => {
                const on = step > i;
                const live = !on && i === step && tone === 'busy';
                return (
                  <li key={label} className="flex flex-1 items-center gap-1.5">
                    <span className={cn('grid h-4 w-4 shrink-0 place-items-center rounded-full border text-surface transition-colors duration-300',
                      on ? (failed && i === step - 1 ? 'border-danger bg-danger' : 'border-ok bg-ok') : live ? 'border-primary bg-primary-soft' : 'border-border-strong')}>
                      {on && <Check size={10} strokeWidth={3.5} aria-hidden="true" />}
                      {!on && live && <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-primary" />}
                    </span>
                    <span className={cn('truncate text-[11px]', on ? 'text-fg-muted' : 'text-fg-subtle')}>{label}</span>
                    {i < TRACK.length - 1 && <span className={cn('h-px flex-1 transition-colors duration-300', on ? 'bg-ok' : 'bg-border')} />}
                  </li>
                );
              })}
            </ol>
            {issue && <p className="mt-2 line-clamp-2 text-caption text-warn">{issue}</p>}
          </li>
        );
      })}
    </ul>
  );
}

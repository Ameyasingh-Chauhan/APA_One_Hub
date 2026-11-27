/** The customer's tracker (docs/07 §5, docs/06 §1): vertical on phones with a time and a plain line per step, horizontal on desktop.
 *  The current step pulses (it is the one thing happening); done steps are ticked. Nothing internal is ever named. */
import { Check } from 'lucide-react';
import { cn } from '@/lib/cn';
import { formatRelative } from '@/lib/format';

export interface TrackerStep {
  key: string;
  label: string;
  at?: string | null;
}

export function Tracker({ steps, current, now, closed = false }: {
  steps: TrackerStep[];
  /** index of the current step; steps.length means all done */
  current: number;
  /** one sentence: who has it and what happens next */
  now?: string;
  closed?: boolean;
}) {
  return (
    <div>
      <ol className="relative flex flex-col gap-0 lg:flex-row lg:items-start" aria-label="Progress">
        {steps.map((s, i) => {
          const done = i < current || closed;
          const active = i === current && !closed;
          const last = i === steps.length - 1;
          return (
            <li key={s.key} className="relative flex gap-3 pb-5 last:pb-0 lg:flex-1 lg:flex-col lg:items-center lg:pb-0 lg:text-center" aria-current={active ? 'step' : undefined}>
              {!last && (
                <span aria-hidden="true" className={cn('absolute left-[15px] top-8 h-[calc(100%-2rem)] w-0.5 lg:left-[calc(50%+18px)] lg:top-[15px] lg:h-0.5 lg:w-[calc(100%-36px)]',
                  done ? 'bg-ok' : 'bg-border')} />
              )}
              <span className={cn('relative z-[1] grid h-8 w-8 shrink-0 place-items-center rounded-full border-2 text-caption font-semibold',
                done && 'border-ok bg-ok text-surface', active && 'step-pulse border-primary bg-primary-soft text-primary-text', !done && !active && 'border-border-strong bg-surface text-fg-subtle')}>
                {done ? <Check size={15} strokeWidth={3} aria-hidden="true" /> : i + 1}
              </span>
              <span className="min-w-0 pt-1 lg:px-1 lg:pt-2">
                <span className={cn('block text-small leading-tight', active ? 'font-semibold text-fg' : done ? 'text-fg' : 'text-fg-subtle')}>{s.label}</span>
                {s.at && (done || active) && <span className="block text-caption text-fg-subtle">{formatRelative(s.at)}</span>}
                {active && now && <span className="mt-1 block text-caption text-fg-muted lg:hidden">{now}</span>}
              </span>
              <span className="sr-only">{done ? 'done' : active ? 'current step' : 'not started'}</span>
            </li>
          );
        })}
      </ol>
      {now && <p className="mt-4 hidden rounded-input bg-surface-2 px-3 py-2 text-small text-fg-muted lg:block" aria-live="polite">{now}</p>}
    </div>
  );
}

/** The inline version for list cards: a row of dots, the current one larger. */
export function TrackerDots({ total, current, closed = false, label }: { total: number; current: number; closed?: boolean; label: string }) {
  return (
    <span className="flex items-center gap-1.5" role="img" aria-label={`${label}: step ${Math.min(current + 1, total)} of ${total}`}>
      {Array.from({ length: total }, (_, i) => (
        <span key={i} className={cn('h-1.5 rounded-full transition-colors', i < current || closed ? 'w-4 bg-ok' : i === current ? 'w-6 bg-primary' : 'w-4 bg-border')} />
      ))}
    </span>
  );
}

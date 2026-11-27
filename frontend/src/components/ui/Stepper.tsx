import { Check } from 'lucide-react';
import { cn } from '@/lib/cn';

export interface Step {
  id: string;
  label: string;
  description?: string;
}

/** Numbered steps; horizontal from sm up, vertical on phones. */
export function Stepper({ steps, current, onStepClick, className }: {
  steps: Step[];
  /** index of the active step */
  current: number;
  /** completed steps become clickable when provided */
  onStepClick?: (index: number) => void;
  className?: string;
}) {
  return (
    <ol className={cn('flex flex-col gap-3 sm:flex-row sm:items-center sm:gap-0', className)}>
      {steps.map((s, i) => {
        const done = i < current;
        const active = i === current;
        const clickable = done && onStepClick;
        const Inner = (
          <>
            <span className={cn('grid h-8 w-8 shrink-0 place-items-center rounded-full border-2 text-small font-semibold transition-colors duration-200',
              done && 'border-ok bg-ok text-surface', active && 'border-primary bg-primary-soft text-primary-text',
              !done && !active && 'border-border-strong text-fg-subtle')}>
              {done ? <Check size={16} strokeWidth={3} aria-hidden="true" /> : i + 1}
            </span>
            <span className={cn('min-w-0 text-left', active ? 'sm:whitespace-nowrap' : 'sm:sr-only xl:not-sr-only')}>
              <span className={cn('block text-small', active ? 'font-semibold text-fg' : 'text-fg-muted')}>{s.label}</span>
              {s.description && <span className="block text-caption text-fg-subtle">{s.description}</span>}
            </span>
          </>
        );
        return (
          <li key={s.id} className={cn('flex items-center sm:flex-1 sm:last:flex-none', active ? 'sm:min-w-fit' : 'min-w-0')} aria-current={active ? 'step' : undefined}>
            {clickable ? (
              <button type="button" onClick={() => onStepClick(i)} className="flex min-w-0 items-center gap-3 rounded-input">{Inner}</button>
            ) : <div className="flex min-w-0 items-center gap-3">{Inner}</div>}
            {i < steps.length - 1 && (
              <span aria-hidden="true" className="mx-2 hidden h-0.5 min-w-3 flex-1 overflow-hidden rounded bg-border sm:block lg:mx-4">
                <span className="block h-full w-full origin-left bg-ok transition-transform duration-300 ease-out"
                  style={{ transform: `scaleX(${done ? 1 : 0})` }} />
              </span>
            )}
          </li>
        );
      })}
      <span className="sr-only">Step {current + 1} of {steps.length}</span>
    </ol>
  );
}

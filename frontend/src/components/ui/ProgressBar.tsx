import { cn } from '@/lib/cn';

/** Determinate bar; the fill scales via transform so it never animates width. */
export function ProgressBar({ value, tone = 'primary', label, showValue = false, className }: {
  /** 0..1 */
  value: number;
  tone?: 'primary' | 'ok' | 'warn' | 'danger' | 'info';
  label?: string;
  showValue?: boolean;
  className?: string;
}) {
  const v = Math.max(0, Math.min(1, value));
  const fill = { primary: 'bg-primary', ok: 'bg-ok', warn: 'bg-warn', danger: 'bg-danger', info: 'bg-info' }[tone];
  return (
    <div className={className}>
      {(label || showValue) && (
        <div className="mb-1 flex justify-between text-caption text-fg-subtle">
          <span>{label}</span>
          {showValue && <span className="tabular">{Math.round(v * 100)}%</span>}
        </div>
      )}
      <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(v * 100)}
        className="h-1.5 overflow-hidden rounded-full bg-surface-3">
        <div className={cn('h-full w-full origin-left rounded-full transition-transform duration-300 ease-out', fill)}
          style={{ transform: `scaleX(${v})` }} />
      </div>
    </div>
  );
}

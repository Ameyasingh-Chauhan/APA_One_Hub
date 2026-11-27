import { cn } from '@/lib/cn';
import { Tooltip } from './Tooltip';

/** Confidence heatmap bands (docs/02 §1): ≥0.90 green · 0.70–0.89 amber · <0.70 red. */
export function confidenceBand(c: number, review = 0.9, block = 0.7): 'high' | 'review' | 'low' {
  if (c >= review) return 'high';
  if (c >= block) return 'review';
  return 'low';
}

const STYLE = {
  high: { cls: 'bg-ok-soft text-ok', help: 'High confidence — the value was read clearly.' },
  review: { cls: 'bg-warn-soft text-warn', help: 'Needs review — confirm against the source document.' },
  low: { cls: 'bg-danger-soft text-danger', help: 'Low confidence — this field must be checked before approval.' },
};

export function ConfidenceChip({ value, className, onWhy }: { value: number; className?: string; onWhy?: () => void }) {
  const band = confidenceBand(value);
  const s = STYLE[band];
  const pct = `${Math.round(value * 100)}%`;
  const chip = (
    <span className={cn('inline-flex h-6 min-w-[44px] items-center justify-center rounded-full px-2 text-caption font-semibold tabular', s.cls, className)}>
      {pct}
    </span>
  );
  return (
    <Tooltip content={<>{s.help}{onWhy && ' Click for the reasoning.'}</>}>
      {onWhy ? (
        <button type="button" onClick={onWhy} aria-label={`Confidence ${pct}. ${s.help} Show why.`} className="rounded-full">{chip}</button>
      ) : (
        <span tabIndex={0} aria-label={`Confidence ${pct}. ${s.help}`} className="rounded-full">{chip}</span>
      )}
    </Tooltip>
  );
}

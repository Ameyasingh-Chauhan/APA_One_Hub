import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ArrowDownRight, ArrowUpRight, Minus, type LucideIcon } from 'lucide-react';
import { cn } from '@/lib/cn';
import { countUp, drawPath } from '@/lib/motion';

interface KpiCardProps {
  label: string;
  value: number | null;
  format?: (n: number) => string;
  /** fractional change vs the named period, e.g. 0.12 */
  delta?: number | null;
  /** the period the delta compares with, e.g. "vs last week" */
  deltaLabel?: string;
  /** true when a rise is bad (e.g. overdue, turnaround) */
  invertDelta?: boolean;
  secondary?: ReactNode;
  /** up to 12 points; the last one is the current period and gets the accent dot */
  spark?: number[];
  target?: string;
  emphasis?: boolean;
  icon?: LucideIcon;
  /** the tile becomes a link to the detail */
  to?: string;
}

/** Stat tile (dataviz skill): label · value (proportional figures, counts up once, then from the previous value) · a signed
 *  delta against a named period, coloured by direction × whether up is good · a 12-point sparkline in a quiet hue with the current
 *  period as an accent dot · an optional target. The tile animates what changes and nothing else. */
export function KpiCard({ label, value, format = (n) => n.toLocaleString('en-KE'), delta, deltaLabel = 'vs last week', invertDelta, secondary, spark, target, emphasis, icon: Icon, to }: KpiCardProps) {
  const [shown, setShown] = useState(0);
  const prev = useRef(0);
  useEffect(() => {
    if (value === null) return;
    const stop = countUp(prev.current, value, setShown);
    prev.current = value;
    return stop;
  }, [value]);

  const hasDelta = delta !== undefined && delta !== null;
  const flat = hasDelta && Math.abs(delta) < 0.005;
  const good = !hasDelta || flat ? null : invertDelta ? delta < 0 : delta > 0;
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <p className="flex items-center gap-2 text-small font-medium text-fg-muted">
          {Icon && <span className={cn('grid h-7 w-7 place-items-center rounded-input', emphasis ? 'bg-primary-soft text-primary-text' : 'bg-surface-2 text-fg-subtle')}><Icon size={15} aria-hidden="true" /></span>}
          {label}
        </p>
        {hasDelta && (
          <span className={cn('inline-flex shrink-0 items-center gap-0.5 rounded-full px-1.5 py-0.5 text-caption font-semibold',
            flat ? 'bg-surface-2 text-fg-muted' : good ? 'bg-ok-soft text-ok' : 'bg-danger-soft text-danger')}>
            {flat ? <Minus size={13} aria-hidden="true" /> : delta > 0 ? <ArrowUpRight size={13} aria-hidden="true" /> : <ArrowDownRight size={13} aria-hidden="true" />}
            {flat ? '0%' : `${delta > 0 ? '+' : '−'}${Math.abs(Math.round(delta * 100))}%`}
            <span className="sr-only"> {deltaLabel}</span>
          </span>
        )}
      </div>
      <div className="mt-3 flex items-end justify-between gap-3">
        <p className={cn('whitespace-nowrap font-semibold leading-none', value !== null && format(value).length > 6 ? 'text-h1' : 'text-display', emphasis ? 'text-primary-text' : 'text-fg')} aria-label={value === null ? 'no data' : format(value)}>
          {value === null ? '—' : format(shown)}
        </p>
        {spark && spark.length > 1 && <span className="min-w-0 shrink overflow-hidden"><Sparkline data={spark} accent={emphasis ? 'text-primary' : 'text-[var(--series-1)]'} label={label} format={format} /></span>}
      </div>
      {(secondary || target || (hasDelta && deltaLabel)) && (
        <p className="mt-2 text-caption text-fg-subtle">
          {hasDelta && <span className="mr-1">{deltaLabel}{secondary || target ? ' ·' : ''}</span>}
          {secondary}
          {target && <span className="ml-1">· target {target}</span>}
        </p>
      )}
    </>
  );
  const cls = 'block rounded-card border border-border bg-surface p-5 shadow-sm';
  return to ? (
    <Link to={to} className={cn(cls, 'transition-[border-color,box-shadow] hover:border-border-strong hover:shadow-md focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring')}>{body}</Link>
  ) : <div className={cls}>{body}</div>;
}

/** Tiny trend: a quiet line, the latest point as an accent dot; draws in once. Hover or focus shows the latest value. */
export function Sparkline({ data, className, accent = 'text-[var(--series-1)]', width = 96, height = 32, label, format }: {
  data: number[]; className?: string; accent?: string; width?: number; height?: number; label?: string; format?: (n: number) => string;
}) {
  const path = useRef<SVGPathElement>(null);
  const id = useId();
  const pts = useMemo(() => {
    const min = Math.min(...data);
    const max = Math.max(...data);
    const span = max - min || 1;
    return data.map((v, i) => [(i / (data.length - 1)) * (width - 8) + 2, height - 4 - ((v - min) / span) * (height - 8)] as const);
  }, [data, width, height]);
  const d = pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const last = pts[pts.length - 1];
  useEffect(() => drawPath(path.current, 700), [d]);
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className={cn('shrink-0 overflow-visible', className)} role="img"
      aria-labelledby={id}>
      <title id={id}>{label ? `${label}, last 12 weeks; latest ${format ? format(data[data.length - 1] ?? 0) : data[data.length - 1]}` : 'Trend'}</title>
      <path ref={path} d={d} fill="none" stroke="var(--fg-subtle)" strokeOpacity={0.55} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      {last && <circle cx={last[0]} cy={last[1]} r={3.5} className={accent} fill="currentColor" stroke="var(--surface)" strokeWidth={2} />}
    </svg>
  );
}

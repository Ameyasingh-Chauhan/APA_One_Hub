/** The chart kit (dataviz skill): one card, one tooltip and a few marks, all reading the validated palette from CSS variables so
 *  they re-theme with the app. Rules kept everywhere: one axis per chart (never dual), thin marks (<=24px columns, 2px lines),
 *  4px rounded data-ends square at the baseline, a 2px surface gap between touching marks, a legend for >=2 series, text in text
 *  tokens (never the series colour), a hover tooltip whose value leads, and a table view for every chart. Clicking a mark filters. */
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, LabelList, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
  type TooltipProps } from 'recharts';
import { AlertTriangle, CheckCircle2, Table2, BarChart3, X, XOctagon } from 'lucide-react';
import { cn } from '@/lib/cn';
import { formatINR, formatINRCompact, formatTime } from '@/lib/format';
import { anime, prefersReducedMotion } from '@/lib/motion';
import { useChartTheme } from '@/theme/ThemeProvider';

export type Fmt = 'count' | 'hours' | 'pct' | 'inr' | 'inrCompact';

export function fmt(v: number | null | undefined, f: Fmt = 'count'): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  if (f === 'pct') return `${Math.round(v * 100)}%`;
  if (f === 'hours') return v >= 48 ? `${(v / 24).toFixed(1)} d` : `${Math.round(v)} h`;
  if (f === 'inr') return formatINR(v);
  if (f === 'inrCompact') return formatINRCompact(v);
  return Math.round(v).toLocaleString('en-IN');
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
export const weekLabel = (iso: string) => { const d = new Date(`${iso}T00:00:00`); return `${d.getDate()} ${MONTHS[d.getMonth()]}`; };

/** A chart card: title, a one-line subtitle, the refresh time, a Chart/Table toggle and the active filter as a removable chip. */
export function ChartCard({ title, subtitle, asOf, table, filter, onClearFilter, loading, actions, className, children }: {
  title: string;
  subtitle?: string;
  asOf?: string | null;
  table?: ReactNode;
  filter?: string | null;
  onClearFilter?: () => void;
  loading?: boolean;
  actions?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  const [view, setView] = useState<'chart' | 'table'>('chart');
  return (
    <section className={cn('flex min-w-0 flex-col rounded-card border border-border bg-surface p-5 shadow-sm', className)} aria-label={title}>
      <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-h3 font-semibold text-fg">{title}</h3>
          {subtitle && <p className="text-caption text-fg-subtle">{subtitle}</p>}
        </div>
        <div className="flex items-center gap-2">
          {actions}
          {table && (
            <div role="group" aria-label="View" className="flex rounded-input border border-border p-0.5">
              {(['chart', 'table'] as const).map((v) => (
                <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)} aria-label={v === 'chart' ? 'Show the chart' : 'Show the table'}
                  className={cn('grid h-8 w-8 place-items-center rounded-[6px] transition-colors', view === v ? 'bg-surface-2 text-fg' : 'text-fg-subtle hover:text-fg')}>
                  {v === 'chart' ? <BarChart3 size={15} /> : <Table2 size={15} />}
                </button>
              ))}
            </div>
          )}
        </div>
      </header>
      {filter && (
        <button type="button" onClick={onClearFilter} className="mb-2 inline-flex w-fit items-center gap-1.5 rounded-full bg-primary-soft px-2.5 py-1 text-caption font-medium text-primary-text hover:brightness-95">
          Filtered: {filter}<X size={12} aria-hidden="true" /><span className="sr-only">clear the filter</span>
        </button>
      )}
      <div className={cn('min-h-0 flex-1 transition-opacity duration-200', loading && 'opacity-50')}>{view === 'table' && table ? table : children}</div>
      {asOf && <p className="mt-2 text-[11px] text-fg-subtle">Updated {formatTime(asOf)}</p>}
    </section>
  );
}

/** Tooltip body: the value leads (strong), the series name follows; each row keyed with a short stroke of the series colour. */
export function ChartTip({ active, payload, label, title, format = 'count', labelFormat }: TooltipProps<number, string> & { title?: (l: string) => string; format?: Fmt | ((name: string) => Fmt); labelFormat?: (l: string) => string }) {
  if (!active || !payload?.length) return null;
  const head = title ? title(String(label)) : labelFormat ? labelFormat(String(label)) : String(label ?? '');
  return (
    <div className="min-w-[140px] rounded-input border border-border bg-surface px-3 py-2 text-caption shadow-lg">
      {head && <p className="mb-1 text-fg-subtle">{head}</p>}
      {payload.map((p) => {
        const f = typeof format === 'function' ? format(String(p.name)) : format;
        return (
          <p key={String(p.dataKey)} className="flex items-center gap-2">
            <span aria-hidden="true" className="inline-block h-0.5 w-3 rounded" style={{ background: String(p.color ?? p.payload?.fill ?? 'currentColor') }} />
            <span className="font-semibold text-fg">{fmt(Number(p.value), f)}</span>
            <span className="text-fg-muted">{p.name}</span>
          </p>
        );
      })}
    </div>
  );
}

const axisProps = (c: ReturnType<typeof useChartTheme>) => ({ tick: { fill: c.chartAxis, fontSize: 11 }, tickLine: false, axisLine: { stroke: c.chartGrid } });

/** Weekly columns (one series). The selected week stays solid; the others recede. The latest week carries its value on the cap. */
export function WeeklyColumns({ data, dataKey, name, format = 'count', color = 1, selected, onSelect, height = 180 }: {
  data: Record<string, unknown>[];
  dataKey: string;
  name: string;
  format?: Fmt;
  color?: number;
  selected?: string | null;
  onSelect?: (week: string | null) => void;
  height?: number;
}) {
  const c = useChartTheme();
  const fill = c.series[color - 1];
  const last = data.length - 1;
  return (
    <div style={{ height }} role="img" aria-label={`${name} per week. Latest week ${fmt(Number(data[last]?.[dataKey] ?? 0), format)}.`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 18, right: 4, bottom: 0, left: -18 }} barCategoryGap="22%">
          <CartesianGrid vertical={false} stroke={c.chartGrid} />
          <XAxis dataKey="week" tickFormatter={weekLabel} interval="preserveStartEnd" minTickGap={18} {...axisProps(c)} />
          <YAxis allowDecimals={false} tickFormatter={(v: number) => (format.startsWith('inr') ? fmt(v, 'inrCompact') : fmt(v, format))} width={format.startsWith('inr') ? 58 : 46} {...axisProps(c)} axisLine={false} />
          <Tooltip cursor={{ fill: c.chartGrid, opacity: 0.5 }} content={<ChartTip format={format} labelFormat={(l) => `Week of ${weekLabel(l)}`} />} />
          <Bar dataKey={dataKey} name={name} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={!prefersReducedMotion()} animationDuration={600}
            onClick={(d: { payload?: { week?: string } }) => onSelect?.(d.payload?.week === selected ? null : d.payload?.week ?? null)} cursor={onSelect ? 'pointer' : undefined}>
            {data.map((row, i) => <Cell key={i} fill={fill} fillOpacity={selected && row.week !== selected ? 0.3 : 1} />)}
            <LabelList dataKey={dataKey} position="top" content={(p: { index?: number; x?: number | string; y?: number | string; width?: number | string; value?: number | string }) =>
              p.index === last ? <text x={Number(p.x) + Number(p.width) / 2} y={Number(p.y) - 6} textAnchor="middle" fontSize={11} fontWeight={600} fill={c.fg}>{fmt(Number(p.value), format === 'inr' ? 'inrCompact' : format)}</text> : null} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** A weekly line (one series, 2px) with a ringed end-dot and its value at the end. Zero weeks with no data draw as gaps. */
export function WeeklyLine({ data, dataKey, name, format = 'count', color = 2, height = 120 }: {
  data: Record<string, unknown>[]; dataKey: string; name: string; format?: Fmt; color?: number; height?: number;
}) {
  const c = useChartTheme();
  const stroke = c.series[color - 1];
  const lastIdx = [...data].map((d) => d[dataKey]).reduce<number>((acc, v, i) => (v !== null && v !== undefined ? i : acc), -1);
  return (
    <div style={{ height }} role="img" aria-label={`${name} per week`}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 14, right: 36, bottom: 0, left: -18 }}>
          <CartesianGrid vertical={false} stroke={c.chartGrid} />
          <XAxis dataKey="week" tickFormatter={weekLabel} interval="preserveStartEnd" minTickGap={18} {...axisProps(c)} />
          <YAxis tickFormatter={(v: number) => fmt(v, format)} width={46} {...axisProps(c)} axisLine={false} />
          <Tooltip cursor={{ stroke: c.chartAxis, strokeWidth: 1 }} content={<ChartTip format={format} labelFormat={(l) => `Week of ${weekLabel(l)}`} />} />
          <Line type="monotone" dataKey={dataKey} name={name} stroke={stroke} strokeWidth={2} strokeLinecap="round" connectNulls={false} isAnimationActive={!prefersReducedMotion()}
            dot={(p: { index?: number; cx?: number; cy?: number }) => (p.index === lastIdx && p.cx !== undefined ? (
              <g key="end"><circle cx={p.cx} cy={p.cy} r={5} fill={stroke} stroke={c.surface} strokeWidth={2} />
                <text x={(p.cx ?? 0) + 8} y={(p.cy ?? 0) + 4} fontSize={11} fontWeight={600} fill={c.fg}>{fmt(Number(data[lastIdx]?.[dataKey]), format)}</text></g>) : <g key={p.index} />)}
            activeDot={{ r: 5, stroke: c.surface, strokeWidth: 2, fill: stroke }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Stacked weekly columns, a 2px surface gap between segments, the rounded end on the top segment only. Legend above. */
export function StackedWeekly({ data, series, format = 'count', selected, onSelect, height = 200, period = 'week' }: {
  data: Record<string, unknown>[];
  /** `fill` overrides the categorical slot, e.g. a status colour when the segments are states. */
  series: { key: string; label: string; color: number; fill?: string }[];
  format?: Fmt;
  selected?: string | null;
  onSelect?: (week: string | null) => void;
  height?: number;
  /** 'day' when each column is one day (the `week` key then holds the date). */
  period?: 'week' | 'day';
}) {
  const c = useChartTheme();
  const fillOf = (s: { color: number; fill?: string }) => s.fill ?? c.series[s.color - 1] ?? c.blue;
  const tipHead = (l: string) => (period === 'day' ? weekLabel(l) : `Week of ${weekLabel(l)}`);
  return (
    <div>
      <Legend items={series.map((s) => ({ label: s.label, color: fillOf(s) }))} />
      <div style={{ height }} role="img" aria-label={`${series.map((s) => s.label).join(', ')} per week`}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 4, bottom: 0, left: -18 }} barCategoryGap="22%">
            <CartesianGrid vertical={false} stroke={c.chartGrid} />
            <XAxis dataKey="week" tickFormatter={weekLabel} interval="preserveStartEnd" minTickGap={18} {...axisProps(c)} />
            <YAxis allowDecimals={false} tickFormatter={(v: number) => (format.startsWith('inr') ? fmt(v, 'inrCompact') : fmt(v, format))} width={format.startsWith('inr') ? 58 : 46} {...axisProps(c)} axisLine={false} />
            <Tooltip cursor={{ fill: c.chartGrid, opacity: 0.5 }} content={<ChartTip format={format} labelFormat={tipHead} />} />
            {series.map((s, i) => (
              <Bar key={s.key} dataKey={s.key} name={s.label} stackId="s" maxBarSize={24} fill={fillOf(s)} stroke={c.surface} strokeWidth={1}
                radius={i === series.length - 1 ? [4, 4, 0, 0] : [0, 0, 0, 0]} isAnimationActive={!prefersReducedMotion()} animationDuration={600}
                onClick={(d: { payload?: { week?: string } }) => onSelect?.(d.payload?.week === selected ? null : d.payload?.week ?? null)} cursor={onSelect ? 'pointer' : undefined}>
                {data.map((row, j) => <Cell key={j} fillOpacity={selected && row.week !== selected ? 0.3 : 1} />)}
              </Bar>
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

export function Legend({ items }: { items: { label: string; color: string; value?: string }[] }) {
  return (
    <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-caption text-fg-muted">
      {items.map((i) => (
        <li key={i.label} className="inline-flex items-center gap-1.5"><span aria-hidden="true" className="h-2.5 w-2.5 rounded-[3px]" style={{ background: i.color }} />{i.label}
          {i.value && <span className="font-semibold text-fg">{i.value}</span>}</li>
      ))}
    </ul>
  );
}

/** Funnel: horizontal bars on a one-hue ordinal ramp, stage names and counts always visible, the share that carried on between
 *  stages. Each stage is a button: clicking it filters the table to the applications that stopped there. */
export function Funnel({ stages, selected, onSelect }: {
  stages: { key: string; label: string; count: number; conversion: number | null }[];
  selected?: string | null;
  onSelect?: (key: string | null) => void;
}) {
  const c = useChartTheme();
  const max = Math.max(1, ...stages.map((s) => s.count));
  const box = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const bars = box.current?.querySelectorAll('[data-bar]');
    if (!bars?.length || prefersReducedMotion()) return;
    anime({ targets: bars, scaleX: [0, 1], duration: 700, delay: anime.stagger(70), easing: 'easeOutCubic' });
  }, [stages.length]);
  return (
    <ol ref={box} className="space-y-1.5" aria-label="Funnel">
      {stages.map((s, i) => {
        const w = Math.max(2, (s.count / max) * 100);
        const on = selected === s.key;
        const next = stages[i + 1];
        return (
          <li key={s.key}>
            <button type="button" aria-pressed={on} onClick={() => onSelect?.(on ? null : s.key)}
              className={cn('group grid w-full grid-cols-[112px_minmax(0,1fr)] items-center gap-3 rounded-input px-1 py-1 text-left transition-colors hover:bg-surface-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring sm:grid-cols-[140px_minmax(0,1fr)]',
                selected && !on && 'opacity-50')}>
              <span className="truncate text-small text-fg">{s.label}</span>
              <span className="flex items-center gap-2">
                <span data-bar className="block h-6 origin-left rounded-[4px]" style={{ width: `${w}%`, background: c.seq[Math.min(i, c.seq.length - 1)] }} />
                <span className="shrink-0 text-small font-semibold text-fg">{s.count.toLocaleString('en-IN')}</span>
              </span>
            </button>
            {next && next.conversion !== null && (
              <p className="ml-[124px] text-[11px] text-fg-subtle sm:ml-[152px]">↓ {Math.round((next.conversion ?? 0) * 100)}% carried on · {s.count - next.count} stopped here</p>
            )}
          </li>
        );
      })}
    </ol>
  );
}

/** Donut (share of a whole): 2px surface gaps between slices, the total in the centre, a legend with counts and shares. */
export function Donut({ items, valueKey = 'count', format = 'count', selected, onSelect, centerLabel }: {
  items: { key: string; label: string; count: number; premium?: number }[];
  valueKey?: 'count' | 'premium';
  format?: Fmt;
  selected?: string | null;
  onSelect?: (key: string | null) => void;
  centerLabel: string;
}) {
  const c = useChartTheme();
  const total = items.reduce((s, i) => s + (i[valueKey] ?? 0), 0);
  const shown = items.slice(0, 5);
  const other = items.slice(5);
  const data = other.length ? [...shown, { key: '__other', label: 'Other', count: other.reduce((s, i) => s + i.count, 0), premium: other.reduce((s, i) => s + (i.premium ?? 0), 0) }] : shown;
  const color = (i: number) => (i < 5 ? c.series[i] : c.chartAxis);
  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row">
      <div className="relative h-[180px] w-[180px] shrink-0" role="img" aria-label={`${centerLabel}: ${data.map((d) => `${d.label} ${d[valueKey]}`).join(', ')}`}>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={data} dataKey={valueKey} nameKey="label" innerRadius={58} outerRadius={84} paddingAngle={2} cornerRadius={4} stroke={c.surface} strokeWidth={2}
              isAnimationActive={!prefersReducedMotion()} animationDuration={700} onClick={(d: { key?: string }) => d.key !== '__other' && onSelect?.(d.key === selected ? null : d.key ?? null)} cursor={onSelect ? 'pointer' : undefined}>
              {data.map((d, i) => <Cell key={d.key} fill={color(i)} fillOpacity={selected && d.key !== selected ? 0.3 : 1} />)}
            </Pie>
            <Tooltip content={<ChartTip format={format} />} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
          <div><p className="text-h2 font-semibold text-fg">{fmt(total, format === 'inr' ? 'inrCompact' : format)}</p><p className="text-[11px] text-fg-subtle">{centerLabel}</p></div>
        </div>
      </div>
      <ul className="w-full min-w-0 space-y-1">
        {data.map((d, i) => (
          <li key={d.key}>
            <button type="button" aria-pressed={selected === d.key} disabled={d.key === '__other'} onClick={() => onSelect?.(selected === d.key ? null : d.key)}
              className={cn('flex w-full items-center gap-2 rounded-input px-2 py-1.5 text-left text-small hover:bg-surface-2 disabled:cursor-default disabled:hover:bg-transparent', selected && selected !== d.key && 'opacity-50')}>
              <span aria-hidden="true" className="h-2.5 w-2.5 shrink-0 rounded-[3px]" style={{ background: color(i) }} />
              <span className="min-w-0 flex-1 truncate text-fg">{d.label}</span>
              <span className="font-semibold text-fg">{fmt(d[valueKey] ?? 0, format === 'inr' ? 'inrCompact' : format)}</span>
              <span className="w-10 text-right text-caption text-fg-subtle">{total ? Math.round(((d[valueKey] ?? 0) / total) * 100) : 0}%</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A semicircle meter. The fill carries severity (status colour) with an icon and a label, never colour alone; the track is a
 *  lighter tint of the same colour. */
export function Gauge({ value, label, detail, good = 0.9, warn = 0.75 }: { value: number | null; label: string; detail?: ReactNode; good?: number; warn?: number }) {
  const c = useChartTheme();
  const v = Math.max(0, Math.min(1, value ?? 0));
  const tone = value === null ? 'none' : v >= good ? 'good' : v >= warn ? 'warning' : 'critical';
  const col = tone === 'good' ? c.status.good : tone === 'warning' ? c.status.warning : tone === 'critical' ? c.status.critical : c.chartAxis;
  const r = 70;
  const len = Math.PI * r;
  const arc = useRef<SVGPathElement>(null);
  useEffect(() => {
    if (!arc.current) return;
    if (prefersReducedMotion()) { arc.current.style.strokeDashoffset = String(len * (1 - v)); return; }
    anime({ targets: arc.current, strokeDashoffset: [len, len * (1 - v)], duration: 900, easing: 'easeOutCubic' });
  }, [v, len]);
  const Icon = tone === 'good' ? CheckCircle2 : tone === 'warning' ? AlertTriangle : XOctagon;
  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 180 104" className="w-full max-w-[240px]" role="img" aria-label={`${label}: ${fmt(value, 'pct')}`}>
        <path d="M 20 92 A 70 70 0 0 1 160 92" fill="none" stroke={col} strokeOpacity={0.18} strokeWidth={14} strokeLinecap="round" />
        <path ref={arc} d="M 20 92 A 70 70 0 0 1 160 92" fill="none" stroke={col} strokeWidth={14} strokeLinecap="round" strokeDasharray={len} strokeDashoffset={len * (1 - v)} />
        <text x="90" y="80" textAnchor="middle" fontSize="26" fontWeight="600" fill={c.fg}>{fmt(value, 'pct')}</text>
      </svg>
      <p className="mt-1 flex items-center gap-1.5 text-small font-medium text-fg">{tone !== 'none' && <Icon size={15} style={{ color: col }} aria-hidden="true" />}{label}</p>
      {detail && <div className="mt-1 text-center text-caption text-fg-subtle">{detail}</div>}
    </div>
  );
}

/** Horizontal bars (magnitude by category), value at the tip, a second measure in the tooltip. */
export function HBars({ items, format = 'pct', secondary, color = 1, height }: {
  items: { key: string; label: string; value: number; extra?: string }[];
  format?: Fmt;
  secondary?: string;
  color?: number;
  height?: number;
}) {
  const c = useChartTheme();
  const data = useMemo(() => items.map((i) => ({ ...i })), [items]);
  return (
    <div style={{ height: height ?? Math.max(120, data.length * 36 + 16) }} role="img" aria-label={data.map((d) => `${d.label} ${fmt(d.value, format)}`).join(', ')}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 0, right: format.startsWith('inr') ? 84 : 48, bottom: 0, left: 0 }} barCategoryGap="28%">
          <XAxis type="number" hide domain={[0, format === 'pct' ? 1 : 'dataMax']} />
          <YAxis type="category" dataKey="label" width={150} tick={{ fill: c.fg, fontSize: 12 }} tickLine={false} axisLine={false} />
          <Tooltip cursor={{ fill: c.chartGrid, opacity: 0.5 }} content={({ active, payload }) => active && payload?.length ? (
            <div className="rounded-input border border-border bg-surface px-3 py-2 text-caption shadow-lg">
              <p className="font-semibold text-fg">{fmt(Number(payload[0]?.value), format)} <span className="font-normal text-fg-muted">{String(payload[0]?.payload?.label)}</span></p>
              {payload[0]?.payload?.extra && <p className="text-fg-subtle">{secondary}: {String(payload[0].payload.extra)}</p>}
            </div>) : null} />
          <Bar dataKey="value" fill={c.series[color - 1]} maxBarSize={18} radius={[0, 4, 4, 0]} isAnimationActive={!prefersReducedMotion()} animationDuration={600}>
            <LabelList dataKey="value" position="right" formatter={(v: number) => fmt(v, format === 'inr' ? 'inrCompact' : format)} style={{ fill: c.fg, fontSize: 11, fontWeight: 600 }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

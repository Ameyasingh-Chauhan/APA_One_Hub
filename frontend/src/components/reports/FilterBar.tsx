/** One row of filters above everything they scope (dataviz: date range first, presets before custom). */
import { cn } from '@/lib/cn';

export interface ReportFilters {
  range: string;
  from: string | null;
  to: string | null;
  product: string;
}

const iso = (d: Date) => d.toISOString().slice(0, 10);
export const RANGES: { id: string; label: string; days: number | null }[] = [
  { id: '4w', label: 'Last 4 weeks', days: 28 }, { id: '12w', label: 'Last 12 weeks', days: 84 }, { id: '1y', label: 'Last 12 months', days: 365 }, { id: 'all', label: 'All time', days: null },
];

export function rangeFilters(id: string): Pick<ReportFilters, 'from' | 'to'> {
  const r = RANGES.find((x) => x.id === id);
  if (!r || r.days === null) return { from: null, to: null };
  const from = new Date();
  from.setDate(from.getDate() - r.days);
  return { from: iso(from), to: null };
}

export function filterQuery(f: ReportFilters): string {
  const p = new URLSearchParams();
  if (f.from) p.set('from', f.from);
  if (f.to) p.set('to', f.to);
  if (f.product) p.set('product', f.product);
  const s = p.toString();
  return s ? `?${s}` : '';
}

function Chips<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { id: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1 rounded-input border border-border bg-surface p-1">
      {options.map((o) => (
        <button key={o.id} type="button" aria-pressed={value === o.id} onClick={() => onChange(o.id)}
          className={cn('h-8 rounded-[6px] px-3 text-small font-medium transition-colors', value === o.id ? 'bg-fg text-surface' : 'text-fg-muted hover:bg-surface-2 hover:text-fg')}>{o.label}</button>
      ))}
    </div>
  );
}

export function FilterBar({ value, onChange, products = true }: { value: ReportFilters; onChange: (f: ReportFilters) => void; products?: boolean }) {
  return (
    <div className="mb-5 flex flex-wrap items-center gap-2">
      <Chips label="Date range" value={value.range} options={RANGES} onChange={(range) => onChange({ ...value, range, ...rangeFilters(range) })} />
      {products && <Chips label="Product" value={value.product} options={[{ id: '', label: 'All products' }, { id: 'MOTOR_PRIVATE', label: 'Motor' }, { id: 'LIFE', label: 'Life' }]}
        onChange={(product) => onChange({ ...value, product })} />}
    </div>
  );
}

export const DEFAULT_FILTERS: ReportFilters = { range: 'all', from: null, to: null, product: '' };

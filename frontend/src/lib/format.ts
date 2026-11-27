/** Formatting conventions (CLAUDE.md §6): ₹1,38,400 (Indian grouping: lakh and crore) · 12 Nov 2026 · 14:32. */

const inrFmt = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });

/** Whole rupees with Indian digit grouping: ₹1,85,000. A negative amount (a discount) reads −₹500. */
export function formatINR(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return '₹ —';
  const v = Math.round(amount);
  return `${v < 0 ? '−' : ''}₹${inrFmt.format(Math.abs(v))}`;
}

/** Compact money for KPI tiles: ₹1.84 Cr, ₹4.12 L, ₹41K. */
export function formatINRCompact(amount: number): string {
  const abs = Math.abs(amount);
  const trim = (x: number) => x.toFixed(2).replace(/\.?0+$/, '');
  if (abs >= 10_000_000) return `₹${trim(amount / 10_000_000)} Cr`;
  if (abs >= 100_000) return `₹${trim(amount / 100_000)} L`;
  if (abs >= 10_000) return `₹${Math.round(amount / 1000)}K`;
  return formatINR(amount);
}

/** Historical names, kept so older imports still compile: they format rupees. */
export const formatKES = formatINR;
export const formatKESCompact = formatINRCompact;

export function formatNumber(n: number): string {
  return inrFmt.format(Math.round(n));
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function toDate(v: string | Date): Date {
  if (v instanceof Date) return v;
  // Date-only strings ("2026-11-20") are calendar dates, not UTC instants.
  return /^\d{4}-\d{2}-\d{2}$/.test(v) ? new Date(`${v}T00:00:00`) : new Date(v);
}

export function formatDate(v: string | Date | null | undefined): string {
  if (!v) return '—';
  const d = toDate(v);
  return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}`;
}

export function formatTime(v: string | Date): string {
  const d = toDate(v);
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

export function formatDateTime(v: string | Date | null | undefined): string {
  if (!v) return '—';
  return `${formatDate(v)}, ${formatTime(v)}`;
}

/** Header clock: "Thu, 13 Nov 2026 · 14:32". */
export function formatClock(d: Date): string {
  return `${DAYS[d.getDay()]}, ${formatDate(d)} · ${formatTime(d)}`;
}

/** Relative time for customer-facing trackers: "2 hours ago". */
export function formatRelative(v: string | Date, now: Date = new Date()): string {
  const diff = (now.getTime() - toDate(v).getTime()) / 1000;
  const future = diff < 0;
  const s = Math.abs(diff);
  const unit = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`;
  let out: string;
  if (s < 45) return 'just now';
  if (s < 3600) out = unit(Math.round(s / 60), 'minute');
  else if (s < 86400) out = unit(Math.round(s / 3600), 'hour');
  else if (s < 86400 * 30) out = unit(Math.round(s / 86400), 'day');
  else return formatDate(v);
  return future ? `in ${out}` : `${out} ago`;
}

export function humanize(s: string | null | undefined): string {
  if (!s) return '';
  const t = s.replace(/_/g, ' ');
  return t.charAt(0).toUpperCase() + t.slice(1);
}

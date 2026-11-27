/** Parameterised reports (docs/05 §9 tab 2): pick a report from the catalogue, scope it with the same filter row as the charts
 *  (plus a status), run it, read it as a table, and export exactly what is on screen as CSV or Excel. */
import { useMemo, useState } from 'react';
import { Download, FileSpreadsheet, FileText, Play } from 'lucide-react';
import { Button, Card, EmptyState, Skeleton, Table } from '@/components/ui';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDate, formatKES } from '@/lib/format';
import { downloadPdf } from '@/lib/receipt';
import type { ReportResult } from '@/lib/reportTypes';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { DEFAULT_FILTERS, FilterBar, filterQuery, type ReportFilters } from './FilterBar';

const MONEY = new Set(['premium', 'commission', 'gross', 'net', 'estimatedLoss', 'netPayable']);
const DATES = new Set(['createdAt', 'issuedAt', 'incidentDate', 'dueDate']);
const HOURS = new Set(['quoteHours', 'issueHours']);
const STATUS_OPTIONS: Record<string, { id: string; label: string }[]> = {
  production: [{ id: 'active', label: 'Active' }, { id: 'pending_payment', label: 'Awaiting payment' }, { id: 'lapsed', label: 'Lapsed' }, { id: 'cancelled', label: 'Cancelled' }],
  claims: [{ id: 'registered', label: 'Registered' }, { id: 'under_assessment', label: 'Under assessment' }, { id: 'lodged', label: 'Lodged' }, { id: 'approved', label: 'Approved' }, { id: 'settled', label: 'Settled' }, { id: 'repudiated', label: 'Repudiated' }],
  collections: [{ id: 'outstanding', label: 'Outstanding' }, { id: 'overdue', label: 'Overdue' }, { id: 'part_settled', label: 'Part settled' }, { id: 'settled', label: 'Settled' }],
};

function cell(key: string, v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  if (MONEY.has(key) && typeof v === 'number') return formatKES(v);
  if (DATES.has(key) && typeof v === 'string') return formatDate(v);
  if (HOURS.has(key) && typeof v === 'number') return v >= 48 ? `${(v / 24).toFixed(1)} d` : `${Math.round(v)} h`;
  if (key === 'product') return v === 'LIFE' ? 'Life' : v === 'MOTOR_PRIVATE' ? 'Motor' : String(v);
  if (typeof v === 'number') return v.toLocaleString('en-KE');
  return String(v).replace(/_/g, ' ');
}

export function ReportsTab() {
  const cat = useApi<{ key: string; title: string }[]>('/reports/catalogue');
  const [kind, setKind] = useState('submissions');
  const [filters, setFilters] = useState<ReportFilters>(DEFAULT_FILTERS);
  const [status, setStatus] = useState('');
  const [exporting, setExporting] = useState<string | null>(null);

  const query = useMemo(() => {
    const q = filterQuery(filters);
    return status ? `${q}${q ? '&' : '?'}status=${encodeURIComponent(status)}` : q;
  }, [filters, status]);
  const rep = useApi<ReportResult>(`/reports/run/${kind}${query}`);
  const r = rep.data && rep.data.kind === kind ? rep.data : null;

  const exportAs = async (format: 'csv' | 'xlsx') => {
    setExporting(format);
    try {
      const sep = query ? '&' : '?';
      await downloadPdf(`/reports/export/${kind}${query}${sep}format=${format}`, `apa-onehub-${kind}-${new Date().toISOString().slice(0, 10)}.${format}`);
      toast.success(`${r?.title ?? 'Report'} exported`, format === 'xlsx' ? 'Excel workbook downloaded.' : 'CSV file downloaded.');
    } catch (e) {
      toast.error('The export failed', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setExporting(null);
    }
  };

  return (
    <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
      <nav aria-label="Reports" className="min-w-0">
        <p className="mb-2 text-caption font-medium uppercase tracking-wide text-fg-subtle">Reports</p>
        <ul className="flex gap-1 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible">
          {(cat.data ?? []).map((c) => (
            <li key={c.key} className="shrink-0">
              <button type="button" aria-current={kind === c.key ? 'page' : undefined} onClick={() => { setKind(c.key); setStatus(''); }}
                className={cn('flex w-full items-center gap-2 rounded-input px-3 py-2 text-left text-small transition-colors',
                  kind === c.key ? 'bg-primary-soft font-semibold text-primary-text' : 'text-fg-muted hover:bg-surface-2 hover:text-fg')}>
                <FileText size={15} aria-hidden="true" />{c.title}
              </button>
            </li>
          ))}
          {!cat.data && Array.from({ length: 6 }, (_, i) => <li key={i}><Skeleton className="h-9 w-48 rounded-input lg:w-full" /></li>)}
        </ul>
      </nav>

      <div className="min-w-0">
        <FilterBar value={filters} onChange={setFilters} />
        {STATUS_OPTIONS[kind] && (
          <div className="-mt-3 mb-5">
            <label className="inline-flex items-center gap-2 text-small text-fg-muted">Status
              <select value={status} onChange={(e) => setStatus(e.target.value)} className="h-9 rounded-input border border-border bg-surface px-3 text-small text-fg">
                <option value="">Any</option>
                {STATUS_OPTIONS[kind]?.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
              </select>
            </label>
          </div>
        )}

        <Card padded={false} title={r?.title ?? cat.data?.find((c) => c.key === kind)?.title ?? 'Report'}
          subtitle={r ? `${r.count.toLocaleString('en-KE')} row${r.count === 1 ? '' : 's'}` : 'Running…'}
          actions={
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="ghost" leftIcon={<Play size={14} />} onClick={() => void rep.refetch()} loading={rep.loading && !!r}>Run again</Button>
              <Button size="sm" variant="outline" leftIcon={<Download size={14} />} disabled={!r?.count} loading={exporting === 'csv'} onClick={() => void exportAs('csv')}>CSV</Button>
              <Button size="sm" variant="outline" leftIcon={<FileSpreadsheet size={14} />} disabled={!r?.count} loading={exporting === 'xlsx'} onClick={() => void exportAs('xlsx')}>Excel</Button>
            </div>
          }>
          {rep.error && !r ? (
            <p role="alert" className="p-5 text-small text-danger">The report could not run. {rep.error} <button type="button" className="font-semibold underline" onClick={() => void rep.refetch()}>Try again</button></p>
          ) : (
            <div className={cn('transition-opacity duration-200', rep.loading && r && 'opacity-50')}>
              <Table caption={r?.title ?? 'Report'} loading={!r} rowKey={(row) => String(row.id ?? row.week ?? JSON.stringify(row))} rows={r?.rows ?? []}
                mobileTitle={(row) => cell(r?.columns[0]?.key ?? 'id', row[r?.columns[0]?.key ?? 'id'])}
                columns={(r?.columns ?? []).map((c, i) => ({
                  key: c.key, header: c.label, numeric: MONEY.has(c.key) || HOURS.has(c.key) || typeof r?.rows[0]?.[c.key] === 'number', hideOnMobile: i > 3,
                  render: (row: Record<string, unknown>) => <span className={cn(i === 0 && 'whitespace-nowrap font-mono text-small', DATES.has(c.key) && 'whitespace-nowrap')}>{cell(c.key, row[c.key])}</span>,
                }))}
                empty={<EmptyState title="Nothing in this range" body="Widen the date range or clear the product and status filters." className="py-8" />} />
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

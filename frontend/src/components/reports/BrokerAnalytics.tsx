/** The broker's analytics (docs/05 §9 tab 1): KPI row, then the charts; every chart filters the table beneath it on click. */
import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Funnel, ChartCard, Donut, Gauge, HBars, WeeklyColumns, WeeklyLine, fmt, weekLabel } from '@/components/charts/ChartKit';
import { KpiRow } from '@/components/charts/KpiRow';
import { Badge, Card, EmptyState, StatusPill, Table, type Column } from '@/components/ui';
import { formatDate } from '@/lib/format';
import type { BrokerDashboard, CaseRow } from '@/lib/reportTypes';
import { useApi } from '@/lib/useApi';
import { DEFAULT_FILTERS, FilterBar, filterQuery, type ReportFilters } from './FilterBar';

type Sel = { kind: 'week' | 'stage' | 'sla'; value: string; label: string } | null;
const SLA_LABEL: Record<string, string> = { on_track: 'On track', at_risk: 'At risk', breached: 'Breached', closed: 'Closed', none: '—', paused: 'Paused' };

export function BrokerAnalytics({ base = '/broker/submissions' }: { base?: string }) {
  const navigate = useNavigate();
  const [filters, setFilters] = useState<ReportFilters>(DEFAULT_FILTERS);
  const res = useApi<BrokerDashboard>(`/reports/dashboard${filterQuery(filters)}`);
  const [sel, setSel] = useState<Sel>(null);
  const [cover, setCover] = useState<string | null>(null);
  const d = res.data;

  const rows = useMemo(() => (d?.rows ?? []).filter((r) => !sel || (sel.kind === 'week' ? r.week === sel.value : sel.kind === 'stage' ? r.stage === sel.value : r.sla === sel.value)), [d, sel]);
  const pols = useMemo(() => (d?.policyRows ?? []).filter((p) => !cover || p.cover === cover), [d, cover]);
  const pick = (kind: NonNullable<Sel>['kind'], value: string | null, label: string) => setSel(value ? { kind, value, label } : null);

  const cols: Column<CaseRow>[] = [
    { key: 'id', header: 'Reference', render: (r) => <span className="whitespace-nowrap font-mono text-small">{r.id}</span> },
    { key: 'customer', header: 'Insured', render: (r) => r.customerName },
    { key: 'cover', header: 'Cover', render: (r) => r.coverLabel, hideOnMobile: true },
    { key: 'stage', header: 'Furthest stage', render: (r) => r.stageLabel, hideOnMobile: true },
    { key: 'status', header: 'Status', render: (r) => <StatusPill status={r.status} label={r.statusLabel} /> },
    { key: 'quote', header: 'Time to quote', numeric: true, render: (r) => fmt(r.quoteHours, 'hours'), hideOnMobile: true },
    { key: 'sla', header: 'SLA', render: (r) => <Badge tone={r.sla === 'breached' ? 'danger' : r.sla === 'at_risk' ? 'warn' : r.sla === 'on_track' ? 'ok' : 'neutral'}>{SLA_LABEL[r.sla] ?? r.sla}</Badge> },
    { key: 'created', header: 'Created', render: (r) => <span className="whitespace-nowrap">{formatDate(r.createdAt)}</span>, hideOnMobile: true },
  ];
  const trendTable = d && (
    <Table caption="Weekly submissions and time to quote" rowKey={(r) => r.week} rows={d.trend} columns={[
      { key: 'w', header: 'Week of', render: (r) => weekLabel(r.week) }, { key: 's', header: 'Submissions', numeric: true, render: (r) => r.submissions },
      { key: 'i', header: 'Policies issued', numeric: true, render: (r) => r.issued }, { key: 'q', header: 'Median time to quote', numeric: true, render: (r) => fmt(r.medianQuoteHours, 'hours') }]} />
  );

  return (
    <div>
      <FilterBar value={filters} onChange={(f) => { setFilters(f); setSel(null); setCover(null); }} />
      <KpiRow kpis={d?.kpis ?? null} emphasis="premium" links={{ submissions: base }} />
      {res.error && !d && <Card className="mt-5"><p role="alert" className="text-small text-danger">The figures could not be loaded. {res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>}
      {d && (
        <>
          <div className="mt-5 grid gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <ChartCard title="Submissions and time to quote" subtitle="Per week, last 12 weeks · click a week to filter the table" asOf={d.asOf} loading={res.loading}
              filter={sel?.kind === 'week' ? sel.label : null} onClearFilter={() => setSel(null)} table={trendTable}>
              <p className="mb-1 text-caption font-medium text-fg-muted">Submissions</p>
              <WeeklyColumns data={d.trend} dataKey="submissions" name="Submissions" selected={sel?.kind === 'week' ? sel.value : null}
                onSelect={(w) => pick('week', w, w ? `week of ${weekLabel(w)}` : '')} />
              <p className="mb-1 mt-3 text-caption font-medium text-fg-muted">Median time to quote</p>
              <WeeklyLine data={d.trend} dataKey="medianQuoteHours" name="Median time to quote" format="hours" />
            </ChartCard>
            <ChartCard title="Where applications get to" subtitle="Intake to paid · click a stage to see who stopped there" asOf={d.asOf} loading={res.loading}
              filter={sel?.kind === 'stage' ? sel.label : null} onClearFilter={() => setSel(null)}
              table={<Table caption="Funnel" rowKey={(r) => r.key} rows={d.funnel} columns={[{ key: 'l', header: 'Stage', render: (r) => r.label },
                { key: 'c', header: 'Reached', numeric: true, render: (r) => r.count }, { key: 'v', header: 'Carried on', numeric: true, render: (r) => fmt(r.conversion, 'pct') }]} />}>
              <Funnel stages={d.funnel} selected={sel?.kind === 'stage' ? sel.value : null} onSelect={(k) => pick('stage', k, `stopped at ${d.funnel.find((f) => f.key === k)?.label ?? ''}`)} />
            </ChartCard>
          </div>

          <div className="mt-5 grid gap-5 lg:grid-cols-3">
            <ChartCard title="Cover mix" subtitle="Policies issued · click a cover to list them" asOf={d.asOf} loading={res.loading} filter={cover ? d.coverMix.find((m) => m.key === cover)?.label : null}
              onClearFilter={() => setCover(null)} table={<Table caption="Cover mix" rowKey={(r) => r.key} rows={d.coverMix} columns={[{ key: 'l', header: 'Cover', render: (r) => r.label },
                { key: 'c', header: 'Policies', numeric: true, render: (r) => r.count }, { key: 'p', header: 'Premium', numeric: true, render: (r) => fmt(r.premium, 'inr') }]} />}>
              <Donut items={d.coverMix} centerLabel="policies" selected={cover} onSelect={setCover} />
            </ChartCard>
            <ChartCard title="SLA compliance" subtitle="Open applications within their target" asOf={d.asOf} loading={res.loading} filter={sel?.kind === 'sla' ? sel.label : null} onClearFilter={() => setSel(null)}>
              <Gauge value={d.sla.compliance} label={d.sla.compliance === null ? 'No open applications with an SLA' : d.sla.compliance >= 0.9 ? 'On target' : d.sla.compliance >= 0.75 ? 'Needs attention' : 'Below target'}
                detail={<span className="flex flex-wrap justify-center gap-2">
                  {(['breached', 'at_risk', 'on_track'] as const).map((k) => (
                    <button key={k} type="button" onClick={() => pick('sla', sel?.value === k ? null : k, SLA_LABEL[k] ?? k)} aria-pressed={sel?.kind === 'sla' && sel.value === k}
                      className="rounded-full border border-border px-2 py-0.5 hover:bg-surface-2">{d.sla[k === 'at_risk' ? 'atRisk' : k === 'on_track' ? 'onTrack' : 'breached']} {SLA_LABEL[k]?.toLowerCase()}</button>
                  ))}</span>} />
            </ChartCard>
            <ChartCard title="Extraction accuracy by document" subtitle="Share of fields nobody had to correct" asOf={d.asOf} loading={res.loading}
              table={<Table caption="Extraction accuracy" rowKey={(r) => r.key} rows={d.accuracy} columns={[{ key: 'l', header: 'Document', render: (r) => r.label },
                { key: 'f', header: 'Fields', numeric: true, render: (r) => r.fields }, { key: 'a', header: 'Not corrected', numeric: true, render: (r) => fmt(r.accuracy, 'pct') },
                { key: 'c', header: 'Avg confidence', numeric: true, render: (r) => fmt(r.confidence, 'pct') }]} />}>
              {d.accuracy.length ? <HBars items={d.accuracy.map((a) => ({ key: a.key, label: a.label, value: a.accuracy, extra: `${Math.round(a.confidence * 100)}% · ${a.fields} fields` }))} secondary="Average confidence" />
                : <EmptyState title="No extractions in this range" className="py-6" />}
            </ChartCard>
          </div>

          <div className="mt-5">
            <ChartCard title="Premium written" subtitle="Gross premium on policies issued, per week" asOf={d.asOf} loading={res.loading}>
              <WeeklyColumns data={d.trend} dataKey="premium" name="Premium written" format="inr" color={3} height={170} />
            </ChartCard>
          </div>

          <Card className="mt-5" padded={false} title={cover ? `Policies: ${d.coverMix.find((m) => m.key === cover)?.label}` : sel ? `Applications · ${sel.label}` : 'All applications in range'}
            subtitle={cover ? `${pols.length} policies` : `${rows.length} of ${d.rows.length}`}>
            {cover ? (
              <Table caption="Policies" rowKey={(p) => p.id} rows={pols} mobileTitle={(p) => p.id} columns={[
                { key: 'id', header: 'Policy', render: (p) => <span className="whitespace-nowrap font-mono text-small">{p.id}</span> },
                { key: 'c', header: 'Insured', render: (p) => p.customerName }, { key: 's', header: 'Cover', render: (p) => p.subject, hideOnMobile: true },
                { key: 'p', header: 'Premium', numeric: true, render: (p) => fmt(p.premium, 'inr') }, { key: 'st', header: 'Status', render: (p) => <StatusPill status={p.status} /> },
                { key: 'i', header: 'Issued', render: (p) => formatDate(p.issuedAt), hideOnMobile: true }]} />
            ) : (
              <Table caption="Applications" rowKey={(r) => r.id} rows={rows} columns={cols} mobileTitle={(r) => r.id} onRowClick={(r) => navigate(`${base}/${r.id}`)}
                empty={<EmptyState title="Nothing matches this filter" className="py-8" />} />
            )}
          </Card>
        </>
      )}
    </div>
  );
}

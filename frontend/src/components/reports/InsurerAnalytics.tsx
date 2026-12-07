/** The insurer's analytics (APA's underwriter): decisions per week, premium written by product, claims by status and the net
 *  premium each broker still owes. Every chart has a table view; clicking a week or a claim status filters the list beneath. */
import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChartCard, HBars, StackedWeekly, fmt, weekLabel } from '@/components/charts/ChartKit';
import { KpiRow } from '@/components/charts/KpiRow';
import { Card, EmptyState, StatusPill, Table } from '@/components/ui';
import { formatDate } from '@/lib/format';
import type { InsurerDashboard } from '@/lib/reportTypes';
import { useApi } from '@/lib/useApi';
import { useChartTheme } from '@/theme/ThemeProvider';
import { DEFAULT_FILTERS, FilterBar, filterQuery, type ReportFilters } from './FilterBar';

export function InsurerAnalytics({ compact = false }: { compact?: boolean }) {
  const navigate = useNavigate();
  const c = useChartTheme();
  const [filters, setFilters] = useState<ReportFilters>(DEFAULT_FILTERS);
  const res = useApi<InsurerDashboard>(`/reports/insurer${filterQuery(filters)}`);
  const [week, setWeek] = useState<string | null>(null);
  const [claimStatus, setClaimStatus] = useState<string | null>(null);
  const d = res.data;

  const rows = useMemo(() => (d?.rows ?? []).filter((r) => !week || r.week === week), [d, week]);
  const claimRows = useMemo(() => (d?.claimRows ?? []).filter((r) => !claimStatus || r.status === claimStatus), [d, claimStatus]);
  const claimMax = Math.max(1, ...(d?.claims ?? []).map((x) => x.count));

  return (
    <div>
      {!compact && <FilterBar value={filters} onChange={(f) => { setFilters(f); setWeek(null); setClaimStatus(null); }} />}
      <KpiRow kpis={d?.kpis ?? null} emphasis="pending" links={{ pending: '/underwriter/underwriting', claimsPaid: '/underwriter/claims', payoutsDue: '/underwriter/settlements' }} />
      {res.error && !d && <Card className="mt-5"><p role="alert" className="text-small text-danger">The figures could not be loaded. {res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>}
      {d && (
        <>
          <div className="mt-5 grid gap-5 xl:grid-cols-2">
            <ChartCard title="Underwriting decisions" subtitle="Per week · click a week to list its cases" asOf={d.asOf} loading={res.loading}
              filter={week ? `week of ${weekLabel(week)}` : null} onClearFilter={() => setWeek(null)}
              table={<Table caption="Decisions per week" rowKey={(r) => r.week} rows={d.decisions} columns={[{ key: 'w', header: 'Week of', render: (r) => weekLabel(r.week) },
                { key: 'a', header: 'Accepted', numeric: true, render: (r) => r.accepted }, { key: 'r', header: 'Referred', numeric: true, render: (r) => r.referred },
                { key: 'd', header: 'Declined', numeric: true, render: (r) => r.declined }]} />}>
              <StackedWeekly data={d.decisions} selected={week} onSelect={setWeek}
                series={[{ key: 'accepted', label: 'Accepted', color: 1 }, { key: 'referred', label: 'Referred back', color: 2 }, { key: 'declined', label: 'Declined', color: 4 }]} />
            </ChartCard>
            <ChartCard title="Premium written by product" subtitle="Gross premium on policies issued, per week" asOf={d.asOf} loading={res.loading}
              table={<Table caption="Premium by product" rowKey={(r) => r.week} rows={d.premium} columns={[{ key: 'w', header: 'Week of', render: (r) => weekLabel(r.week) },
                { key: 'm', header: 'Motor', numeric: true, render: (r) => fmt(r.MOTOR_PRIVATE, 'inr') }, { key: 'l', header: 'Life', numeric: true, render: (r) => fmt(r.LIFE, 'inr') }]} />}>
              <StackedWeekly data={d.premium} format="inr" series={[{ key: 'MOTOR_PRIVATE', label: 'Motor', color: 1 }, { key: 'LIFE', label: 'Life', color: 3 }]} />
            </ChartCard>
          </div>

          <div className="mt-5 grid gap-5 lg:grid-cols-2">
            <ChartCard title="Claims by status" subtitle="Click a status to list those claims" asOf={d.asOf} loading={res.loading}
              filter={claimStatus ? d.claims.find((x) => x.status === claimStatus)?.label : null} onClearFilter={() => setClaimStatus(null)}
              table={<Table caption="Claims by status" rowKey={(r) => r.status} rows={d.claims} columns={[{ key: 's', header: 'Status', render: (r) => r.label }, { key: 'c', header: 'Claims', numeric: true, render: (r) => r.count }]} />}>
              {d.claims.length ? (
                <ul className="space-y-1.5">
                  {d.claims.map((x) => {
                    const on = claimStatus === x.status;
                    return (
                      <li key={x.status}>
                        <button type="button" aria-pressed={on} onClick={() => setClaimStatus(on ? null : x.status)}
                          className={`grid w-full grid-cols-[130px_minmax(0,1fr)] items-center gap-3 rounded-input px-1 py-1 text-left hover:bg-surface-2 ${claimStatus && !on ? 'opacity-50' : ''}`}>
                          <span className="truncate text-small text-fg">{x.label}</span>
                          <span className="flex items-center gap-2">
                            <span className="block h-5 rounded-[4px]" style={{ width: `${Math.max(2, (x.count / claimMax) * 100)}%`, background: x.status === 'repudiated' ? c.status.critical : x.status === 'settled' ? c.status.good : c.series[0] }} />
                            <span className="text-small font-semibold text-fg">{x.count}</span>
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ul>
              ) : <EmptyState title="No claims in this range" className="py-6" />}
            </ChartCard>
            <ChartCard title="Broker payouts due" subtitle="Premium received by APA, payout not yet paid" asOf={d.asOf} loading={res.loading}
              table={<Table caption="By broker" rowKey={(r) => r.broker} rows={d.brokers} columns={[{ key: 'b', header: 'Broker', render: (r) => r.broker },
                { key: 'd', header: 'Due now', numeric: true, render: (r) => fmt(r.due, 'inr') }, { key: 'p', header: 'Paid', numeric: true, render: (r) => fmt(r.paid, 'inr') },
                { key: 'a', header: 'Awaiting the customer', numeric: true, render: (r) => fmt(r.awaiting, 'inr') }]} />}>
              {d.brokers.length ? <HBars format="inr" color={2} secondary="Paid" items={d.brokers.map((b) => ({ key: b.broker, label: b.broker, value: b.due, extra: fmt(b.paid, 'inr') }))} />
                : <EmptyState title="No debit notes yet" className="py-6" />}
            </ChartCard>
          </div>

          {!compact && (
            <div className="mt-5 grid gap-5 xl:grid-cols-2">
              <Card padded={false} title={week ? `Cases · week of ${weekLabel(week)}` : 'Cases that reached APA'} subtitle={`${rows.length} of ${d.rows.length}`}>
                <Table caption="Cases" rowKey={(r) => r.id} rows={rows} mobileTitle={(r) => r.id} onRowClick={(r) => navigate(`/underwriter/cases/${r.id}`)}
                  empty={<EmptyState title="Nothing matches" className="py-8" />} columns={[
                    { key: 'id', header: 'Reference', render: (r) => <span className="whitespace-nowrap font-mono text-small">{r.id}</span> },
                    { key: 'c', header: 'Insured', render: (r) => r.customerName }, { key: 'cv', header: 'Cover', render: (r) => r.coverLabel, hideOnMobile: true },
                    { key: 's', header: 'Status', render: (r) => <StatusPill status={r.status} label={r.statusLabel} /> }]} />
              </Card>
              <Card padded={false} title={claimStatus ? `Claims · ${d.claims.find((x) => x.status === claimStatus)?.label ?? ''}` : 'Claims'} subtitle={`${claimRows.length} of ${d.claimRows.length}`}>
                <Table caption="Claims" rowKey={(r) => r.id} rows={claimRows} mobileTitle={(r) => r.id} onRowClick={(r) => navigate(`/underwriter/claims/${r.id}`)}
                  empty={<EmptyState title="Nothing matches" className="py-8" />} columns={[
                    { key: 'id', header: 'Claim', render: (r) => <span className="whitespace-nowrap font-mono text-small">{r.id}</span> },
                    { key: 'c', header: 'Insured', render: (r) => r.customerName }, { key: 'e', header: 'Estimate', numeric: true, render: (r) => fmt(r.estimatedLoss, 'inr'), hideOnMobile: true },
                    { key: 'n', header: 'Net payable', numeric: true, render: (r) => fmt(r.netPayable, 'inr') }, { key: 's', header: 'Status', render: (r) => <StatusPill status={r.status} label={r.statusLabel} /> },
                    { key: 'i', header: 'Incident', render: (r) => formatDate(r.incidentDate), hideOnMobile: true }]} />
              </Card>
            </div>
          )}
        </>
      )}
    </div>
  );
}

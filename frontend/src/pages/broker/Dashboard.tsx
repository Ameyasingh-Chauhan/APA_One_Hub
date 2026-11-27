/** The broker's dashboard (docs/05 §2): KPI tiles from the report service, the trend and the funnel, the cases that need the
 *  broker now (sorted by SLA), the live integration map and quick actions. Every number links to its detail. */
import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, CreditCard, FilePlus2, LifeBuoy, Wrench } from 'lucide-react';
import { ChartCard, Funnel, WeeklyColumns, weekLabel } from '@/components/charts/ChartKit';
import { KpiRow } from '@/components/charts/KpiRow';
import { IntegrationCompact } from '@/components/reports/IntegrationMap';
import { Badge, Button, Card, EmptyState, Skeleton, StatusPill } from '@/components/ui';
import type { CaseList, CaseListItem } from '@/lib/caseTypes';
import { formatDate, formatRelative } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { BrokerDashboard as Dash } from '@/lib/reportTypes';
import { useApi } from '@/lib/useApi';
import { useAuth } from '@/store/auth';
import { PageHeader } from '../common/PageHeader';

const NEEDS_ME = 'submitted_to_broker,extracting,ocr_review,proposal_review,quote_review,issuance_review,payment_pending';
const SLA_RANK: Record<string, number> = { breached: 0, at_risk: 1, ok: 2, paused: 3, none: 4, closed: 5 };

function greeting(d = new Date()): string {
  const h = d.getHours();
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}

function slaChip(c: CaseListItem) {
  const s = c.sla.state;
  if (s === 'breached') return <Badge tone="danger" dot>SLA breached</Badge>;
  if (s === 'at_risk') return <Badge tone="warn" dot>{c.sla.remainingMinutes !== null ? `${Math.max(0, Math.round(c.sla.remainingMinutes))} min left` : 'At risk'}</Badge>;
  if (s === 'ok') return <Badge tone="ok" dot>On track</Badge>;
  return null;
}

export default function BrokerDashboard() {
  const navigate = useNavigate();
  const user = useAuth((s) => s.user);
  const ref = useEntrance<HTMLDivElement>();
  const dash = useApi<Dash>('/reports/dashboard');
  const work = useApi<CaseList>(`/cases?status=${NEEDS_ME}&pageSize=50&sort=updatedAt:desc`);
  const [week, setWeek] = useState<string | null>(null);
  const d = dash.data;
  const first = user?.displayName.split(' ')[0] ?? '';
  const queue = [...(work.data?.items ?? [])].sort((a, b) => (SLA_RANK[a.sla.state] ?? 9) - (SLA_RANK[b.sla.state] ?? 9)).slice(0, 7);

  return (
    <div ref={ref}>
      <PageHeader title={`${greeting()}, ${first}`} subtitle={`${formatDate(new Date())} · ${user?.organisation?.name ?? ''}`}
        actions={<Link to="/broker/new-submission"><Button leftIcon={<FilePlus2 size={16} />}>New submission</Button></Link>} />

      <KpiRow kpis={d?.kpis ?? null} emphasis="premium" links={{ submissions: '/broker/submissions', premium: '/broker/reports', accuracy: '/broker/reports' }} />
      {dash.error && !d && <Card className="mt-5"><p role="alert" className="text-small text-danger">The figures could not be loaded. {dash.error} <button type="button" className="font-semibold underline" onClick={() => void dash.refetch()}>Try again</button></p></Card>}

      <div className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card data-enter padded={false} title="Needs you now" subtitle={work.data ? `${work.data.total} case${work.data.total === 1 ? '' : 's'} at a broker step · most urgent first` : 'Loading…'}
          actions={<Link to="/broker/submissions" className="inline-flex items-center gap-1 text-small font-medium text-primary-text hover:underline">All submissions<ArrowRight size={14} /></Link>}>
          {!work.data && !work.error && <div className="space-y-2 p-4">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-12" />)}</div>}
          {work.error && <p role="alert" className="p-4 text-small text-danger">{work.error} <button type="button" className="font-semibold underline" onClick={() => void work.refetch()}>Try again</button></p>}
          {work.data && !queue.length && <EmptyState title="Nothing waiting on you" body="New submissions from customers will appear here." className="py-8" />}
          <ul className="divide-y divide-border">
            {queue.map((c) => (
              <li key={c.id}>
                <button type="button" onClick={() => navigate(`/broker/submissions/${c.id}`)}
                  className="grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-5 py-3 text-left hover:bg-surface-2 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_auto]">
                  <span className="min-w-0">
                    <span className="block truncate text-small font-semibold text-fg">{c.customerName ?? '—'} <span className="font-normal text-fg-subtle">· {c.subject ?? (c.product === 'LIFE' ? 'Life' : 'Motor')}</span></span>
                    <span className="block truncate font-mono text-caption text-fg-subtle">{c.id} · updated {formatRelative(c.updatedAt)}</span>
                  </span>
                  <span className="hidden sm:block"><StatusPill status={c.status} /></span>
                  <span>{slaChip(c)}</span>
                </button>
              </li>
            ))}
          </ul>
        </Card>

        <Card data-enter title="Systems" subtitle="AutomationEdge and the systems it calls, live"
          actions={<Link to="/broker/reports?tab=integration" className="inline-flex items-center gap-1 text-small font-medium text-primary-text hover:underline">Details<ArrowRight size={14} /></Link>}>
          <IntegrationCompact />
        </Card>
      </div>

      {d && (
        <div className="mt-5 grid gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <ChartCard title="Submissions per week" subtitle="Last 12 weeks · click a week to open it in Reports" asOf={d.asOf}
            filter={week ? `week of ${weekLabel(week)}` : null} onClearFilter={() => setWeek(null)}
            actions={week ? <Link to="/broker/reports"><Button size="sm" variant="outline">Open in Reports</Button></Link> : undefined}>
            <WeeklyColumns data={d.trend} dataKey="submissions" name="Submissions" selected={week} onSelect={setWeek} height={330} />
          </ChartCard>
          <ChartCard title="Where applications get to" subtitle="Intake to paid" asOf={d.asOf}>
            <Funnel stages={d.funnel} onSelect={() => navigate('/broker/reports')} />
          </ChartCard>
        </div>
      )}

      <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { to: '/broker/new-submission', Icon: FilePlus2, label: 'New submission', body: 'Motor or Life, new or renewal' },
          { to: '/broker/claims/new', Icon: Wrench, label: 'Intimate a claim', body: 'Against an active policy' },
          { to: '/broker/payments?tab=payouts', Icon: CreditCard, label: 'Your payouts', body: 'What APA has set and paid you' },
          { to: '/broker/service-requests', Icon: LifeBuoy, label: 'Service requests', body: 'Queries, complaints and corrections' },
        ].map(({ to, Icon, label, body }) => (
          <Link key={to} to={to} data-enter className="group flex items-center gap-3 rounded-card border border-border bg-surface p-4 transition-[border-color,box-shadow] hover:border-border-strong hover:shadow-md">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-input bg-primary-soft text-primary-text"><Icon size={18} aria-hidden="true" /></span>
            <span className="min-w-0"><span className="block text-small font-semibold text-fg">{label}</span><span className="block truncate text-caption text-fg-subtle">{body}</span></span>
            <ArrowRight size={16} className="ml-auto text-fg-subtle transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
          </Link>
        ))}
      </div>
    </div>
  );
}

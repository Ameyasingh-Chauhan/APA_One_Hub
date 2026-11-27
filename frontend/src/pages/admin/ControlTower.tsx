import { Link, useNavigate } from 'react-router-dom';
import { Activity, ArrowRight, Briefcase, CheckCircle2, ClipboardCheck, Loader2, ShieldCheck, UserRound, XCircle } from 'lucide-react';
import { KpiRow } from '@/components/charts/KpiRow';
import { IntegrationCompact } from '@/components/reports/IntegrationMap';
import type { WorkflowRun } from '@/components/reports/WorkflowMonitor';
import { Card, EmptyState, Skeleton } from '@/components/ui';
import { formatDate, formatRelative } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { BrokerDashboard, InsurerDashboard } from '@/lib/reportTypes';
import type { Persona } from '@/lib/types';
import { useApi } from '@/lib/useApi';
import { HOME, useAuth } from '@/store/auth';
import { PageHeader } from '../common/PageHeader';

const JOURNEY: { persona: Persona; Icon: typeof Briefcase; title: string; steps: string }[] = [
  { persona: 'customer', Icon: UserRound, title: '1 · Customer', steps: 'Buys cover, uploads documents, approves the quote, pays APA directly, files a claim.' },
  { persona: 'broker', Icon: Briefcase, title: '2 · Broker', steps: 'Extracts and reviews documents, submits to APA, sends the quote, forwards APA\'s payment link, receives its payout.' },
  { persona: 'underwriter', Icon: ClipboardCheck, title: '3 · Underwriter', steps: 'Accepts the risk, issues the policy with APA\'s payment link, sets and pays the broker\'s payout, approves the claim.' },
];

/** The administrator's landing page: the broker's and the insurer's headline figures side by side, the systems live, recent
 *  workflow runs, and the three roles to step into. Everything the admin does is audited under its own id with the role acted as. */
export default function ControlTower() {
  const navigate = useNavigate();
  const user = useAuth((s) => s.user);
  const setContext = useAuth((s) => s.setContext);
  const ref = useEntrance<HTMLDivElement>();
  const broker = useApi<BrokerDashboard>('/reports/dashboard');
  const insurer = useApi<InsurerDashboard>('/reports/insurer');
  const runs = useApi<WorkflowRun[]>('/workflows/runs?limit=8');
  const go = (p: Persona) => { setContext(p); navigate(HOME[p]); };
  const pick = (keys: string[], from: { key: string }[] | undefined) => from?.filter((k) => keys.includes(k.key));
  const kpis = broker.data && insurer.data
    ? [...(pick(['submissions', 'turnaround', 'premium'], broker.data.kpis) ?? []), ...(pick(['pending', 'acceptance', 'payoutsDue'], insurer.data.kpis) ?? [])]
    : null;

  return (
    <div ref={ref}>
      <PageHeader title={`Control tower, ${user?.displayName.split(' ')[0] ?? ''}`}
        subtitle={`${formatDate(new Date())} · Full access: every case, policy, payment and claim across all roles`} />

      <KpiRow kpis={kpis as BrokerDashboard['kpis'] | null} emphasis="premium"
        links={{ submissions: '/broker/submissions', premium: '/broker/reports', pending: '/underwriter/underwriting', payoutsDue: '/underwriter/settlements' }} />
      {(broker.error || insurer.error) && !kpis && (
        <Card className="mt-5"><p role="alert" className="text-small text-danger">The figures could not be loaded. {broker.error ?? insurer.error}{' '}
          <button type="button" className="font-semibold underline" onClick={() => { void broker.refetch(); void insurer.refetch(); }}>Try again</button></p></Card>
      )}

      <div className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card data-enter title="Systems" subtitle="AutomationEdge and the systems it calls, live"
          actions={<Link to="/broker/reports?tab=integration" className="inline-flex items-center gap-1 text-small font-medium text-primary-text hover:underline">Details<ArrowRight size={14} /></Link>}>
          <IntegrationCompact />
        </Card>
        <Card data-enter padded={false} title="Recent workflow runs" subtitle="Correlation ids, steps and logs in the monitor"
          actions={<Link to="/admin/monitor" className="inline-flex items-center gap-1 text-small font-medium text-primary-text hover:underline">Monitor<ArrowRight size={14} /></Link>}>
          {!runs.data && !runs.error && <div className="space-y-2 p-4">{Array.from({ length: 5 }, (_, i) => <Skeleton key={i} className="h-10" />)}</div>}
          {runs.error && <p role="alert" className="p-4 text-small text-danger">{runs.error} <button type="button" className="font-semibold underline" onClick={() => void runs.refetch()}>Try again</button></p>}
          {runs.data && !runs.data.length && <EmptyState icon={<Activity size={20} />} title="No runs yet" className="py-8" />}
          <ul className="divide-y divide-border">
            {(runs.data ?? []).map((r) => (
              <li key={r.id}>
                <Link to="/admin/monitor" className="flex items-center gap-3 px-5 py-2.5 hover:bg-surface-2">
                  {r.status === 'completed' ? <CheckCircle2 size={16} className="shrink-0 text-ok" aria-hidden="true" /> : r.status === 'failed' ? <XCircle size={16} className="shrink-0 text-danger" aria-hidden="true" />
                    : <Loader2 size={16} className="shrink-0 animate-spin text-primary" aria-hidden="true" />}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-small text-fg"><span className="font-mono text-fg-muted">{r.workflowId}</span> · {r.workflowName}</span>
                    <span className="block truncate font-mono text-caption text-fg-subtle">{r.entityId} · {r.correlationId}</span>
                  </span>
                  <span className="shrink-0 text-caption text-fg-subtle">{formatRelative(r.startedAt)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <Card data-enter className="mt-5" title="Run the whole journey from this login"
        subtitle="Step into each role in turn. Every action is audited under your name with the role you acted as.">
        <div className="grid gap-3 md:grid-cols-3">
          {JOURNEY.map(({ persona, Icon, title, steps }) => (
            <button key={persona} type="button" onClick={() => go(persona)}
              className="rounded-card border border-border bg-surface p-4 text-left transition-[border-color,box-shadow] hover:border-[#8b5cf6] hover:shadow-md">
              <span className="flex items-center gap-2 font-semibold"><Icon size={18} aria-hidden="true" />{title}</span>
              <span className="mt-1.5 block text-small text-fg-muted">{steps}</span>
            </button>
          ))}
        </div>
        <p className="mt-4 flex items-center gap-2 text-small text-fg-subtle">
          <ShieldCheck size={16} aria-hidden="true" />As admin you can also open any case, approve or reject at any gate, and read the <Link to="/admin/audit" className="font-medium text-primary-text hover:underline">audit trail</Link>.
        </p>
      </Card>
    </div>
  );
}

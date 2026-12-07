import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AlertTriangle, FilePlus2, Wrench } from 'lucide-react';
import { ClaimSla } from '@/components/claims/ClaimBits';
import { Badge, Button, Card, CopyRef, EmptyState, NewBadge, StatusPill, Tabs, Table, type Column } from '@/components/ui';
import type { ClaimRow } from '@/lib/claimTypes';
import { formatDate, formatINR } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { useApi } from '@/lib/useApi';
import { PageHeader } from '../common/PageHeader';

const VIEWS: { id: string; label: string; statuses?: string[] }[] = [
  { id: 'all', label: 'All' },
  { id: 'docs', label: 'Awaiting documents', statuses: ['intimated', 'registered', 'awaiting_documents'] },
  { id: 'assess', label: 'Under assessment', statuses: ['under_assessment'] },
  { id: 'apa', label: 'With APA', statuses: ['lodged', 'awaiting_checker'] },
  { id: 'approved', label: 'Approved', statuses: ['approved'] },
  { id: 'settled', label: 'Settled', statuses: ['settled'] },
  { id: 'repudiated', label: 'Repudiated', statuses: ['repudiated'] },
];

/** The claims queue (docs/05 §7): broker and insurer. The insurer's default view is what is waiting for APA. */
export default function ClaimsList({ mode }: { mode: 'broker' | 'underwriter' }) {
  const ref = useEntrance<HTMLDivElement>();
  const navigate = useNavigate();
  const list = useApi<ClaimRow[]>('/claims');
  const [view, setView] = useState(mode === 'underwriter' ? 'apa' : 'all');
  const base = mode === 'underwriter' ? '/underwriter/claims' : '/broker/claims';
  const rows = useMemo(() => {
    const st = VIEWS.find((v) => v.id === view)?.statuses;
    return (list.data ?? []).filter((c) => !st || st.includes(c.status));
  }, [list.data, view]);
  const counts = Object.fromEntries(VIEWS.map((v) => [v.id, (list.data ?? []).filter((c) => !v.statuses || v.statuses.includes(c.status)).length]));

  const cols: Column<ClaimRow>[] = [
    { key: 'id', header: 'Claim', render: (c) => <span className="flex items-center gap-2 whitespace-nowrap"><CopyRef value={c.id} /><NewBadge at={c.updatedAt ?? c.intimatedAt} />
      {(c.duplicateFlag || c.fraudReferral) && <AlertTriangle size={14} className="text-warn" aria-label="Has signals to review" />}</span> },
    { key: 'policy', header: 'Policy', render: (c) => <span className="whitespace-nowrap">{c.policyId}<span className="block text-caption text-fg-subtle">{c.subject}</span></span> },
    { key: 'insured', header: 'Insured', render: (c) => c.customerName, hideOnMobile: true },
    { key: 'date', header: 'Incident', render: (c) => <span className="whitespace-nowrap">{formatDate(c.incidentDate)}</span>, hideOnMobile: true },
    { key: 'type', header: 'Type', render: (c) => c.claimTypeLabel, hideOnMobile: true },
    { key: 'loss', header: 'Estimated loss', numeric: true, render: (c) => formatINR(c.estimatedLoss) },
    { key: 'net', header: 'Net payable', numeric: true, render: (c) => (c.netPayable === null || c.netPayable === undefined ? <span className="text-fg-subtle">—</span> : formatINR(c.netPayable)), hideOnMobile: true },
    { key: 'status', header: 'Status', render: (c) => <StatusPill status={c.status} /> },
    { key: 'sla', header: 'SLA', render: (c) => <ClaimSla sla={c.sla} />, hideOnMobile: true },
  ];

  return (
    <div ref={ref}>
      <PageHeader title="Claims" subtitle={mode === 'underwriter' ? 'Claims lodged by brokers for APA’s approval, and the whole book.' : 'Every claim on your book, from intimation to settlement.'}
        actions={mode === 'broker' && <Link to="/broker/claims/new"><Button leftIcon={<FilePlus2 size={16} />}>Intimate a claim</Button></Link>} />
      <Tabs label="Claim views" value={view} onChange={setView} className="mb-4" items={VIEWS.map((v) => ({ id: v.id, label: v.label, count: v.id === 'all' ? undefined : counts[v.id] }))} />
      <Card padded={false}>
        {list.error ? <EmptyState title="We couldn't load the claims" body={list.error} action={<Button variant="outline" onClick={() => void list.refetch()}>Try again</Button>} /> : (
          <Table columns={cols} rows={rows} rowKey={(c) => c.id} loading={list.loading && !list.data} onRowClick={(c) => navigate(`${base}/${encodeURIComponent(c.id)}`)}
            mobileTitle={(c) => c.id} caption="Claims"
            empty={<EmptyState icon={<Wrench size={22} />} title="No claims here" body={view === 'apa' ? 'Nothing is waiting for APA’s decision.' : 'Nothing in this view.'} />} />
        )}
      </Card>
      {mode === 'underwriter' && (counts.apa ?? 0) > 0 && view !== 'apa' && <p className="mt-3 text-small text-fg-muted"><Badge tone="info">{counts.apa}</Badge> waiting for APA’s decision.</p>}
    </div>
  );
}

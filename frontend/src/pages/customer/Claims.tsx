import { Link } from 'react-router-dom';
import { ArrowRight, FilePlus2, Wrench } from 'lucide-react';
import { Badge, Button, Card, EmptyState, NewBadge, Skeleton } from '@/components/ui';
import type { ClaimRow } from '@/lib/claimTypes';
import { CLAIM_STATUS_TONE } from '@/lib/claimTypes';
import { formatDate, formatKES } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { useApi } from '@/lib/useApi';
import { PageHeader } from '../common/PageHeader';

/** The customer's claims: each with where it is, in plain words, and what (if anything) is needed from them. */
export default function CustomerClaims() {
  const ref = useEntrance<HTMLDivElement>();
  const list = useApi<ClaimRow[]>('/claims');
  const rows = list.data ?? [];
  return (
    <div ref={ref} className="mx-auto max-w-3xl">
      <PageHeader title="Claims" subtitle="File a claim in a few steps and follow it to settlement."
        actions={<Link to="/customer/claims/new"><Button leftIcon={<FilePlus2 size={16} />}>File a claim</Button></Link>} />
      {list.loading && !list.data ? <Skeleton className="h-40" /> : list.error ? (
        <Card><EmptyState title="We couldn't load your claims" body={list.error} action={<Button variant="outline" onClick={() => void list.refetch()}>Try again</Button>} /></Card>
      ) : rows.length === 0 ? (
        <Card><EmptyState icon={<Wrench size={22} />} title="No claims" body="If something happens to your vehicle, file a claim here. It takes a few minutes."
          action={<Link to="/customer/claims/new"><Button leftIcon={<FilePlus2 size={16} />}>File a claim</Button></Link>} /></Card>
      ) : (
        <ul className="space-y-3">
          {rows.map((c) => (
            <li key={c.id} data-enter>
              <Link to={`/customer/claims/${encodeURIComponent(c.id)}`} className="block rounded-card border border-border bg-surface p-4 shadow-sm transition-colors hover:border-border-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="flex flex-wrap items-center gap-2 font-semibold text-fg">{c.claimTypeLabel} · {c.subject ?? c.policyId}<NewBadge at={c.updatedAt ?? c.intimatedAt} label="Updated" /></p>
                    <p className="text-caption text-fg-subtle">{c.id} · {formatDate(c.incidentDate)}</p>
                  </div>
                  <Badge tone={c.status === 'awaiting_documents' ? 'warn' : CLAIM_STATUS_TONE[c.status] ?? 'neutral'} dot>
                    {c.status === 'awaiting_documents' ? 'Documents needed' : c.step.label}</Badge>
                </div>
                <div className="mt-2 flex items-center justify-between text-small text-fg-muted">
                  <span>{c.netPayable !== null && c.netPayable !== undefined && ['approved', 'settled'].includes(c.status) ? `You receive ${formatKES(c.netPayable)}` : `Estimated ${formatKES(c.estimatedLoss)}`}</span>
                  <ArrowRight size={16} aria-hidden="true" />
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

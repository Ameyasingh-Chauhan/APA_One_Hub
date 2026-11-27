import { cn } from '@/lib/cn';
import type { ProductId, SlaInfo } from '@/lib/caseTypes';
import { formatMinutes } from '@/lib/docs';
import { PRODUCT_META } from '@/lib/products';
import { Badge } from '@/components/ui';

/** Eight dots, one per HITL gate; filled up to the gate the case is at (docs/05 §3). */
export function StageDots({ stage, status }: { stage: number; status: string }) {
  const closed = ['policy_active'].includes(status);
  const dead = ['withdrawn', 'uw_rejected', 'expired'].includes(status);
  return (
    <span className="inline-flex items-center gap-1" role="img" aria-label={closed ? 'All 8 stages complete' : `Stage ${stage} of 8`}>
      {Array.from({ length: 8 }, (_, i) => {
        const n = i + 1;
        const done = closed || n < stage;
        const current = !closed && !dead && n === stage;
        return (
          <span key={n} className={cn('h-2 w-2 rounded-full', done ? 'bg-ok' : current ? 'bg-primary ring-2 ring-primary ring-offset-1 ring-offset-surface' : 'bg-surface-3',
            dead && n === stage && 'bg-danger ring-0')} />
        );
      })}
    </span>
  );
}

export function SlaChip({ sla }: { sla: SlaInfo }) {
  if (sla.state === 'none' || sla.state === 'closed') return <span className="text-fg-subtle">—</span>;
  if (sla.state === 'paused') return <Badge tone="neutral">Paused</Badge>;
  const m = sla.remainingMinutes ?? 0;
  if (sla.state === 'breached') return <Badge tone="danger" dot>Breached {formatMinutes(m)}</Badge>;
  return <Badge tone={sla.state === 'at_risk' ? 'warn' : 'ok'} dot>{formatMinutes(m)} left</Badge>;
}

export function BusinessTypeBadge({ type }: { type: 'new_business' | 'renewal' }) {
  return <Badge tone={type === 'renewal' ? 'info' : 'primary'}>{type === 'renewal' ? 'Renewal' : 'New business'}</Badge>;
}

/** Motor / Life, with the product's own icon, so a mixed queue reads at a glance. */
export function ProductBadge({ product }: { product: ProductId }) {
  const m = PRODUCT_META[product] ?? PRODUCT_META.MOTOR_PRIVATE;
  return <Badge tone={product === 'LIFE' ? 'info' : 'primary'}><m.Icon size={12} aria-hidden="true" />{m.label}</Badge>;
}

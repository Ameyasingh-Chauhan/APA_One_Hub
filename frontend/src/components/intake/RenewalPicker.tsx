import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Check, Search } from 'lucide-react';
import { Avatar, Badge, Card, EmptyState, Field, Skeleton } from '@/components/ui';
import type { ProductId, RenewalRow } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { formatDate, formatINR } from '@/lib/format';
import { anime, animate, D, E } from '@/lib/motion';
import { PRODUCT_META } from '@/lib/products';
import { useApi } from '@/lib/useApi';

const initials = (name: string | null) => (name ?? '?').split(/\s+/).slice(0, 2).map((p) => p.charAt(0).toUpperCase()).join('');

function expiry(r: RenewalRow): { text: string; tone: 'danger' | 'warn' | 'neutral' } {
  if (r.expired) return { text: `Lapsed ${Math.abs(r.daysToExpiry)} day${Math.abs(r.daysToExpiry) === 1 ? '' : 's'} ago · reinstatement`, tone: 'danger' };
  if (r.dueSoon) return { text: r.daysToExpiry === 0 ? 'Expires today' : `Expires in ${r.daysToExpiry} day${r.daysToExpiry === 1 ? '' : 's'}`, tone: 'warn' };
  return { text: `Expires in ${r.daysToExpiry} days`, tone: 'neutral' };
}

type Filter = 'all' | 'due' | 'lapsed';

/** Renewal: the customers whose policies can be renewed, each with the policy that would be. Choosing a row
 *  chooses both the customer and the policy. */
export function RenewalPicker({ product, selected, onSelect, own = false, preselectId = null }: {
  /** a policy to choose as soon as the list arrives (Renew from a policy page) */
  preselectId?: string | null;
  product: ProductId;
  selected: RenewalRow | null;
  onSelect: (r: RenewalRow) => void;
  /** a customer sees only their own policies, so the wording drops the customer name */
  own?: boolean;
}) {
  const [q, setQ] = useState('');
  const [dq, setDq] = useState('');
  const [filter, setFilter] = useState<Filter>('all');
  useEffect(() => {
    const id = window.setTimeout(() => setDq(q.trim()), 250);
    return () => window.clearTimeout(id);
  }, [q]);
  const list = useApi<RenewalRow[]>(`/renewals?product=${product}&q=${encodeURIComponent(dq)}`);
  const meta = PRODUCT_META[product];
  useEffect(() => {
    if (!preselectId || selected || !list.data) return;
    const hit = list.data.find((r) => r.policyId === preselectId);
    if (hit) onSelect(hit);
  }, [preselectId, selected, list.data, onSelect]);

  const rows = useMemo(() => (list.data ?? []).filter((r) => (filter === 'due' ? r.dueSoon : filter === 'lapsed' ? r.expired : true)), [list.data, filter]);
  const ul = useRef<HTMLUListElement>(null);
  useEffect(() => {
    const items = ul.current?.querySelectorAll('[data-row]');
    if (items?.length) animate({ targets: items, opacity: [0, 1], translateY: [8, 0], delay: anime.stagger(45), duration: D.base, easing: E.out });
  }, [list.data, filter]);

  const counts = { all: list.data?.length ?? 0, due: list.data?.filter((r) => r.dueSoon).length ?? 0, lapsed: list.data?.filter((r) => r.expired).length ?? 0 };

  return (
    <Card data-enter title={own ? `Which ${meta.label.toLowerCase()} policy are you renewing?` : `Which ${meta.label.toLowerCase()} policy is being renewed?`}
      subtitle={own ? 'Your policies that can be renewed' : 'Customers with a policy in force or recently lapsed. Choose one to carry on.'}>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-[220px] flex-1"><Field label="Search" value={q} onChange={(e) => setQ(e.target.value)} leftIcon={<Search size={16} />}
          placeholder={product === 'LIFE' ? 'Name, policy number or PIN' : 'Name, registration or policy number'} /></div>
        <div role="group" aria-label="Show" className="flex gap-1.5 pb-0.5">
          {([['all', 'All'], ['due', 'Due soon'], ['lapsed', 'Lapsed']] as const).map(([id, label]) => (
            <button key={id} type="button" aria-pressed={filter === id} onClick={() => setFilter(id)}
              className={cn('h-9 rounded-full border px-3 text-small font-medium transition-colors', filter === id ? 'border-transparent bg-fg text-surface' : 'border-border text-fg-muted hover:bg-surface-2')}>
              {label} <span className="tabular opacity-70">{counts[id]}</span>
            </button>
          ))}
        </div>
      </div>

      <div className="mt-3" role="radiogroup" aria-label="Policies to renew" aria-busy={list.loading}>
        {list.loading && !list.data && [0, 1, 2].map((i) => <Skeleton key={i} className="mb-2 h-[72px]" />)}
        {list.error && <p role="alert" className="text-small text-danger">{list.error} <button type="button" className="font-semibold underline" onClick={() => void list.refetch()}>Retry</button></p>}
        {list.data && rows.length === 0 && (
          <EmptyState title={`No ${meta.label.toLowerCase()} policies to renew`} className="py-8"
            body={filter !== 'all' || dq ? 'Nothing matches. Try a different filter or search.' : 'There is no policy of this type in force or recently lapsed. Choose "New" to start a new one instead.'} />
        )}
        <ul ref={ul} className="space-y-2">
          {rows.map((r) => {
            const on = selected?.policyId === r.policyId;
            const ex = expiry(r);
            const blocked = r.openCaseId !== null;
            return (
              <li key={r.policyId} data-row>
                <button type="button" role="radio" aria-checked={on} disabled={blocked} onClick={() => onSelect(r)}
                  className={cn('flex w-full items-center gap-3 rounded-input border p-3 text-left transition-colors duration-150',
                    on ? 'border-primary bg-primary-soft' : 'border-border hover:bg-surface-2', blocked && 'cursor-not-allowed opacity-70 hover:bg-transparent')}>
                  <span className={cn('grid h-5 w-5 shrink-0 place-items-center rounded-full border-2', on ? 'border-primary bg-primary text-primary-fg' : 'border-border-strong')}>
                    {on && <Check size={12} strokeWidth={3} aria-hidden="true" />}
                  </span>
                  {!own && <Avatar initials={initials(r.customerName)} size={36} tone={product === 'LIFE' ? 'blue' : 'primary'} />}
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium text-fg">{own ? (r.subject ?? r.policyId) : (r.customerName ?? 'Unknown customer')}</span>
                    <span className="block truncate text-caption text-fg-subtle">
                      {own ? '' : `${r.subject ?? ''} · `}<span className="font-mono">{r.policyId}</span>
                      {r.vehicle ? ` · ${r.vehicle}` : ''}{product === 'MOTOR_PRIVATE' && r.sumInsured ? ` · ${formatINR(r.sumInsured)}` : ''}
                    </span>
                    <span className="block truncate text-caption text-fg-subtle">Ends {formatDate(r.periodTo)}{r.grossPremium ? ` · premium ${formatINR(r.grossPremium)} a year` : ''}</span>
                  </span>
                  <span className="flex shrink-0 flex-col items-end gap-1">
                    <Badge tone={ex.tone} dot>{ex.text}</Badge>
                    {blocked && <Link to={`${own ? '/customer/applications' : '/broker/submissions'}/${r.openCaseId}`} onClick={(e) => e.stopPropagation()} className="text-caption font-semibold text-primary-text hover:underline">Renewal in progress</Link>}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </Card>
  );
}

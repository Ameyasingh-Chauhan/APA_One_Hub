import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Search, ShieldCheck, Wallet, Wrench } from 'lucide-react';
import { ProductBadge } from '@/components/cases/CaseBits';
import { DocList, DocViewer } from '@/components/policy/PolicyDocs';
import { PolicyStatusBadge } from '@/components/policy/PolicyCard';
import { Button, Card, EmptyState, NewBadge, Field, Skeleton } from '@/components/ui';
import { cn } from '@/lib/cn';
import { formatDate, formatKES } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { PolicyDocLink, PolicyRow, PolicyView } from '@/lib/policyTypes';
import { useApi } from '@/lib/useApi';
import { PageHeader } from './PageHeader';

const FILTERS = [{ id: '', label: 'All' }, { id: 'active', label: 'Active' }, { id: 'pending_payment', label: 'Awaiting payment' }, { id: 'lapsed', label: 'Lapsed' }];

function Row({ p, on, onPick, mode }: { p: PolicyRow; on: boolean; onPick: () => void; mode: 'broker' | 'underwriter' | 'customer' }) {
  return (
    <li>
      <button type="button" onClick={onPick} aria-current={on ? 'true' : undefined}
        className={cn('w-full rounded-input border p-3 text-left transition-colors duration-150', on ? 'border-primary bg-primary-soft' : 'border-border hover:bg-surface-2')}>
        <span className="flex items-center justify-between gap-2"><span className="flex items-center gap-1.5"><span className="font-mono text-caption text-fg-muted">{p.id}</span><NewBadge at={p.issuedAt} /></span><PolicyStatusBadge status={p.status} /></span>
        <span className="mt-1 block truncate font-medium text-fg">{mode === 'customer' ? p.subject : p.customerName}</span>
        <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-caption text-fg-subtle"><ProductBadge product={p.product} />{mode !== 'customer' && p.subject}
          <span className="tabular">{formatKES(p.grossPremium)}</span> · to {formatDate(p.periodTo)}</span>
      </button>
    </li>
  );
}

function Detail({ id, mode }: { id: string; mode: 'broker' | 'underwriter' | 'customer' }) {
  const api = useApi<PolicyView>(`/policies/${id}`);
  const [doc, setDoc] = useState<PolicyDocLink | null>(null);
  const p = api.data;
  if (api.error) return <Card><p role="alert" className="text-small text-danger">{api.error} <button type="button" className="font-semibold underline" onClick={() => void api.refetch()}>Retry</button></p></Card>;
  if (!p) return <Skeleton className="h-72" />;
  const v = p.vehicle ?? {};
  const l = p.life ?? {};
  return (
    <Card title={p.id} subtitle={p.subject ?? ''} actions={<PolicyStatusBadge status={p.status} />}>
      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-3">
        <div><dt className="text-caption text-fg-subtle">Premium (with GST)</dt><dd className="tabular text-h3 font-semibold">{formatKES(p.grossPremium)}</dd></div>
        <div><dt className="text-caption text-fg-subtle">{p.product === 'LIFE' ? 'Sum assured' : 'IDV'}</dt><dd className="tabular text-h3 font-semibold">{p.sumInsured ? formatKES(p.sumInsured) : 'Third-party only'}</dd></div>
        <div><dt className="text-caption text-fg-subtle">Period</dt><dd className="text-small font-medium">{formatDate(p.periodFrom)} to {formatDate(p.periodTo)}</dd></div>
        <div><dt className="text-caption text-fg-subtle">Cover</dt><dd className="text-small font-medium">{p.optionName ?? String(p.coverType ?? '').replace(/_/g, ' ')}</dd></div>
        {p.product === 'LIFE'
          ? <div><dt className="text-caption text-fg-subtle">Plan</dt><dd className="text-small font-medium">{String(l.planType ?? '').replace(/_/g, ' ')}</dd></div>
          : <div><dt className="text-caption text-fg-subtle">Vehicle</dt><dd className="text-small font-medium">{[v.make, v.model].filter(Boolean).join(' ') || '—'} {v.registrationNo ? `· ${String(v.registrationNo)}` : ''}</dd></div>}
        {mode !== 'customer' && p.commission !== undefined && <div><dt className="text-caption text-fg-subtle">Broker payout / APA's share</dt><dd className="tabular text-small font-medium">{formatKES(p.debitNote?.brokerPayout?.amount ?? p.commission)} / {formatKES(p.debitNote?.netAmount ?? p.netToInsurer ?? 0)}
          <span className="block text-caption font-normal text-fg-subtle">{p.debitNote?.brokerPayout?.status === 'paid' ? 'Payout paid by APA' : p.debitNote?.brokerPayout?.status === 'decided' ? 'Payout set by APA' : 'Suggested; APA decides once the premium is received'}</span></dd></div>}
      </dl>
      {p.debitNote && (
        <p className="mt-4 text-small text-fg-muted">Debit note <span className="font-mono text-fg">{p.debitNote.id}</span> · {p.debitNote.status.replace(/_/g, ' ')}
          {p.debitNote.paymentLink ? ` · APA's payment link sent to the customer ${formatDate(p.debitNote.paymentLink.sentAt)}` : ''}
          {p.debitNote.customerLeg?.status === 'paid' ? ' · premium received by APA' : ''}.</p>
      )}
      <h3 className="mb-2 mt-5 text-small font-semibold text-fg">Documents</h3>
      <DocList docs={p.documents} onOpen={setDoc} />
      {mode === 'customer' && p.status === 'pending_payment' && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          {p.debitNote?.paymentLink && <Link to={`/customer/pay/${encodeURIComponent(p.debitNote.id)}`}><Button leftIcon={<Wallet size={16} />}>Pay {formatKES(p.grossPremium)}</Button></Link>}
          <p className="text-caption text-fg-subtle">Your policy documents appear here as soon as your premium is paid.</p>
        </div>
      )}
      {mode !== 'underwriter' && p.status === 'active' && p.product !== 'LIFE' && (
        <Link to={`/${mode}/claims/new?policy=${encodeURIComponent(p.id)}`} className="mr-2 mt-3 inline-block"><Button variant="outline" leftIcon={<Wrench size={16} />}>File a claim</Button></Link>
      )}
      {mode === 'broker' && p.debitNote?.customerLeg?.status === 'paid' && (
        <Link to="/broker/payments?tab=payouts" className="mt-3 inline-block"><Button variant="outline" leftIcon={<Wallet size={16} />}>
          {p.debitNote.brokerPayout?.status === 'paid' ? 'Payout received' : 'See your payout'}</Button></Link>
      )}
      {mode === 'underwriter' && p.debitNote?.customerLeg?.status === 'paid' && p.debitNote.brokerPayout?.status !== 'paid' && (
        <Link to="/underwriter/settlements" className="mt-3 inline-block"><Button variant="outline" leftIcon={<Wallet size={16} />}>Decide and pay the broker's payout</Button></Link>
      )}
      <DocViewer doc={doc} onClose={() => setDoc(null)} />
    </Card>
  );
}

/** The policies a person may see, with the documents of each. Same page for the broker, the insurer and the customer; the server
 *  decides what each sees (a customer sees no commission and no draft). */
export default function PoliciesPage({ mode }: { mode: 'broker' | 'underwriter' | 'customer' }) {
  const ref = useEntrance<HTMLDivElement>();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState('');
  const [dq, setDq] = useState('');
  const [status, setStatus] = useState('');
  useEffect(() => {
    const t = window.setTimeout(() => setDq(q.trim()), 250);
    return () => window.clearTimeout(t);
  }, [q]);
  const list = useApi<PolicyRow[]>(`/policies?q=${encodeURIComponent(dq)}${status ? `&status=${status}` : ''}`);
  const selected = params.get('id');
  const subtitle = mode === 'customer' ? 'Your policies and their documents' : mode === 'underwriter' ? 'Policies APA has issued, with schedule, certificate and debit note' : 'Policies placed through you, with their documents';

  return (
    <div ref={ref}>
      <PageHeader title={mode === 'underwriter' ? 'Policies issued' : mode === 'customer' ? 'My policies' : 'Policies'} subtitle={subtitle} />
      <div className="grid gap-4 xl:grid-cols-[360px_minmax(0,1fr)]">
        <aside aria-label="Policies" className="xl:sticky xl:top-20 xl:max-h-[calc(100vh-7rem)] xl:self-start xl:overflow-y-auto">
          <Card data-enter padded={false}>
            <div className="border-b border-border p-3">
              <Field label="Search" value={q} onChange={(e) => setQ(e.target.value)} leftIcon={<Search size={16} />} placeholder="Policy number, name or registration" />
              <div role="tablist" aria-label="Status" className="mt-2 flex flex-wrap gap-1">
                {FILTERS.map((f) => (
                  <button key={f.id} type="button" role="tab" aria-selected={status === f.id} onClick={() => setStatus(f.id)}
                    className={cn('h-8 rounded-full px-3 text-small font-medium transition-colors', status === f.id ? 'bg-fg text-surface' : 'text-fg-muted hover:bg-surface-2')}>{f.label}</button>
                ))}
              </div>
            </div>
            <div className="p-2.5">
              {list.error && <p role="alert" className="p-3 text-small text-danger">{list.error} <button type="button" className="font-semibold underline" onClick={() => void list.refetch()}>Retry</button></p>}
              {list.loading && !list.data && [0, 1, 2].map((i) => <Skeleton key={i} className="mb-2 h-20" />)}
              {list.data?.length === 0 && <EmptyState icon={<ShieldCheck size={22} />} title="No policies" body={dq || status ? 'Nothing matches. Clear the search or the filter.' : 'Policies appear here once they are issued.'} className="py-8" />}
              <ul className="space-y-2">{list.data?.map((p) => <Row key={p.id} p={p} mode={mode} on={p.id === selected} onPick={() => setParams({ id: p.id }, { replace: true })} />)}</ul>
            </div>
          </Card>
        </aside>
        <section aria-label="Policy" className="min-w-0">
          {selected ? <Detail key={selected} id={selected} mode={mode} />
            : <Card><EmptyState icon={<ShieldCheck size={22} />} title="Choose a policy" body="Select a policy on the left to see what it covers and to open its documents." /></Card>}
        </section>
      </div>
    </div>
  );
}

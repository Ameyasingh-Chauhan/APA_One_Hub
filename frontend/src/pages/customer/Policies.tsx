import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, Download, FileText, MessageSquare, RefreshCw, ShieldCheck, Wallet, Wrench, XCircle } from 'lucide-react';
import { ProductBadge } from '@/components/cases/CaseBits';
import { DocViewer } from '@/components/policy/PolicyDocs';
import { Badge, Button, Card, EmptyState, NewBadge, Skeleton, Tabs } from '@/components/ui';
import { formatDate, formatINR } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { PolicyDocLink, PolicyRow, PolicyView } from '@/lib/policyTypes';
import { useApi } from '@/lib/useApi';
import { PageHeader } from '../common/PageHeader';

const COVER: Record<string, string> = { comprehensive: 'Comprehensive (package)', own_damage: 'Standalone own damage', third_party: 'Third-party only' };
const PAST = ['lapsed', 'expired', 'cancelled'];
const DOC_LABEL: Record<string, string> = { schedule: 'Policy schedule', policy: 'Policy document', certificate: 'Certificate', debit_note: 'Premium invoice' };
const LIMIT_LABEL: Record<string, string> = { idv: 'Your vehicle (IDV)', thirdPartyProperty: "Damage to other people's property", thirdPartyInjury: 'Injury to other people',
  ownerDriverPA: 'Personal accident cover for you as owner-driver' };
const EXCESS_LABEL: Record<string, string> = { compulsoryDeductible: 'Compulsory deductible on each claim', partsDepreciation: 'Depreciation on replaced parts' };

function daysTo(d: string): number {
  return Math.round((new Date(`${d}T00:00:00`).getTime() - Date.now()) / 86_400_000);
}

/** What the cover does and does not do, in plain words, from the cover type and the policy's own limits. */
function coverLists(p: PolicyView): { yes: string[]; no: string[] } {
  if (p.product === 'LIFE') {
    return { yes: [`A payment of ${formatINR(p.sumInsured)} to your beneficiaries`, 'Death by accident from the first day', 'Death by natural causes after the waiting period', ...(p.extrasLabels ?? [])],
      no: ['Natural death in the first 12 months', 'Anything not disclosed on the application', 'Death while taking part in a hazardous activity you did not declare'] };
  }
  const limits = Object.entries(p.limits ?? {}).map(([k, v]) => (typeof v === 'number' ? `${LIMIT_LABEL[k] ?? k}: up to ${formatINR(v)}` : `${LIMIT_LABEL[k] ?? k}: ${String(v)}`));
  const base = p.coverType === 'comprehensive' || p.coverType === 'own_damage' ? ['Accidental damage to your vehicle', 'Theft of your vehicle', 'Fire, flood and natural calamities'] : [];
  return { yes: [...base, ...limits, ...(p.extrasLabels ?? [])],
    no: ['Wear and tear, and mechanical or electrical breakdown', 'Driving under the influence of alcohol or drugs', 'A driver without a valid licence',
      'Use the policy does not allow (for example hire, if not declared)', ...(p.coverType === 'third_party' ? ['Damage to your own vehicle, or its theft'] : []),
      ...(p.coverType === 'own_damage' ? ['Claims by other people (they are on your separate third-party policy)'] : [])] };
}

/** My policies (docs/06 §5): current and past, each with its documents, what it covers, the excess, and what you can do next. */
export default function CustomerPolicies() {
  const ref = useEntrance<HTMLDivElement>();
  const [params, setParams] = useSearchParams();
  const id = params.get('id');
  const [tab, setTab] = useState('current');
  const list = useApi<PolicyRow[]>('/policies');
  const rows = (list.data ?? []).filter((p) => (tab === 'past' ? PAST.includes(p.status) : !PAST.includes(p.status)));

  if (id) return <PolicyDetail id={id} onBack={() => setParams({}, { replace: false })} />;
  return (
    <div ref={ref} className="mx-auto max-w-3xl">
      <PageHeader title="My policies" subtitle="Your cover, its documents, and what you can do with it" />
      <Tabs label="Policies" value={tab} onChange={setTab} className="mb-4"
        items={[{ id: 'current', label: 'Current' }, { id: 'past', label: 'Past policies', count: (list.data ?? []).filter((p) => PAST.includes(p.status)).length || undefined }]} />
      {list.error && <Card><p role="alert" className="text-small text-danger">We couldn't load your policies. {list.error} <button type="button" className="font-semibold underline" onClick={() => void list.refetch()}>Try again</button></p></Card>}
      {list.loading && !list.data && <div className="space-y-3"><Skeleton className="h-28" /><Skeleton className="h-28" /></div>}
      {list.data && rows.length === 0 && <Card><EmptyState icon={<ShieldCheck size={22} />} title={tab === 'past' ? 'No past policies' : 'No current policies'}
        action={tab === 'current' ? <Link to="/customer/buy"><Button>Buy insurance</Button></Link> : undefined} /></Card>}
      <ul className="space-y-3">
        {rows.map((p) => {
          const days = daysTo(p.periodTo);
          return (
            <li key={p.id} data-enter>
              <button type="button" onClick={() => setParams({ id: p.id })}
                className="w-full rounded-card border border-border bg-surface p-4 text-left shadow-sm transition-colors hover:border-border-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
                <span className="flex flex-wrap items-start justify-between gap-2">
                  <span className="min-w-0"><span className="flex items-center gap-2"><ProductBadge product={p.product} /><span className="truncate font-semibold text-fg">{p.subject}</span><NewBadge at={p.issuedAt} /></span>
                    <span className="mt-0.5 block text-caption text-fg-subtle">{p.product === 'LIFE' ? 'Life cover' : COVER[p.coverType ?? ''] ?? 'Motor cover'} · {p.id}</span></span>
                  {p.status === 'pending_payment' ? <Badge tone="warn" dot>Payment due</Badge> : PAST.includes(p.status) ? <Badge tone="neutral">{p.status === 'lapsed' ? 'Lapsed' : p.status === 'cancelled' ? 'Cancelled' : 'Expired'}</Badge>
                    : days <= 60 ? <Badge tone={days <= 14 ? 'danger' : 'warn'} dot>Renew in {Math.max(0, days)} days</Badge> : <Badge tone="ok" dot>Active</Badge>}
                </span>
                <span className="mt-3 flex flex-wrap justify-between gap-2 text-small text-fg-muted">
                  <span>{formatDate(p.periodFrom)} to {formatDate(p.periodTo)}</span><span className="tabular">{formatINR(p.grossPremium)} a year</span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function PolicyDetail({ id, onBack }: { id: string; onBack: () => void }) {
  const ref = useEntrance<HTMLDivElement>();
  const res = useApi<PolicyView>(`/policies/${id}`);
  const [doc, setDoc] = useState<PolicyDocLink | null>(null);
  const p = res.data;
  if (res.error && !p) return <Card className="mx-auto max-w-lg"><EmptyState icon={<XCircle size={22} />} title="We couldn't open that policy" body={res.error}
    action={<Button variant="outline" leftIcon={<ArrowLeft size={16} />} onClick={onBack}>My policies</Button>} /></Card>;
  if (!p) return <div className="mx-auto max-w-3xl space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-40" /><Skeleton className="h-60" /></div>;
  const lists = coverLists(p);
  const days = daysTo(p.periodTo);
  const v = (p.vehicle ?? {}) as Record<string, unknown>;
  const motor = p.product !== 'LIFE';
  const active = p.status === 'active';
  const summary = motor
    ? `${COVER[p.coverType ?? ''] ?? 'Motor'} cover for your ${[v.make, v.model].filter(Boolean).join(' ') || 'vehicle'}${v.registrationNo ? ` (${String(v.registrationNo)})` : ''}, insured for ${formatINR(p.sumInsured)}, from ${formatDate(p.periodFrom)} to ${formatDate(p.periodTo)}.`
    : `Life cover of ${formatINR(p.sumInsured)} from ${formatDate(p.periodFrom)} to ${formatDate(p.periodTo)}.`;
  return (
    <div ref={ref} className="mx-auto max-w-3xl space-y-5">
      <button type="button" onClick={onBack} className="inline-flex items-center gap-1 text-small text-fg-subtle hover:text-fg"><ArrowLeft size={14} aria-hidden="true" />My policies</button>
      <PageHeader title={p.subject ?? p.id} subtitle={<span className="flex flex-wrap items-center gap-2"><ProductBadge product={p.product} /><span>{p.id}</span></span>} />

      <Card data-enter>
        <p className="text-body text-fg">{summary}</p>
        <p className="mt-1 text-small text-fg-muted">Premium {formatINR(p.grossPremium)} a year.{active && days <= 60 ? ` It ends in ${Math.max(0, days)} days.` : ''}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          {p.status === 'pending_payment' && p.debitNote?.paymentLink && <Link to={`/customer/pay/${encodeURIComponent(p.debitNote.id)}`}><Button leftIcon={<Wallet size={16} />}>Pay {formatINR(p.grossPremium)}</Button></Link>}
          {active && motor && <Link to={`/customer/claims/new?policy=${encodeURIComponent(p.id)}`}><Button variant="outline" leftIcon={<Wrench size={16} />}>File a claim</Button></Link>}
          {(active || p.status === 'lapsed') && <Link to={`/customer/buy?renew=${encodeURIComponent(p.id)}&product=${p.product}`}><Button variant="outline" leftIcon={<RefreshCw size={16} />}>Renew</Button></Link>}
          <Link to={p.caseId ? `/customer/messages?thread=${p.caseId}` : '/customer/messages'}><Button variant="ghost" leftIcon={<MessageSquare size={16} />}>Ask about this policy</Button></Link>
        </div>
        {(active || p.status === 'lapsed') && <p className="mt-2 text-caption text-fg-subtle">Renew starts a renewal application already filled in from this policy.</p>}
      </Card>

      <Card data-enter title="Your documents" subtitle={p.status === 'pending_payment' ? 'The policy documents appear here as soon as your premium is paid.' : 'Open or download any of them.'}>
        {p.documents.length === 0 ? <p className="text-small text-fg-subtle">No documents yet.</p> : (
          <ul className="grid gap-3 sm:grid-cols-2">
            {p.documents.map((d) => (
              <li key={d.kind}>
                <button type="button" onClick={() => setDoc({ ...d, label: DOC_LABEL[d.kind] ?? d.label })}
                  className="flex w-full items-center gap-3 rounded-card border border-border p-3 text-left hover:border-border-strong hover:bg-surface-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-input bg-primary-soft text-primary-text"><FileText size={18} aria-hidden="true" /></span>
                  <span className="min-w-0 flex-1"><span className="block font-medium text-fg">{DOC_LABEL[d.kind] ?? d.label}</span><span className="block text-caption text-fg-subtle">PDF · tap to open</span></span>
                  <Download size={16} className="text-fg-subtle" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <div data-enter className="grid gap-5 sm:grid-cols-2">
        <Card title="What's covered">
          <ul className="space-y-2">{lists.yes.map((x) => <li key={x} className="flex items-start gap-2 text-small text-fg"><CheckCircle2 size={16} className="mt-0.5 shrink-0 text-ok" aria-hidden="true" />{x}</li>)}</ul>
        </Card>
        <Card title="What's not covered">
          <ul className="space-y-2">{lists.no.map((x) => <li key={x} className="flex items-start gap-2 text-small text-fg"><XCircle size={16} className="mt-0.5 shrink-0 text-danger" aria-hidden="true" />{x}</li>)}</ul>
        </Card>
      </div>

      {motor && Object.keys(p.excesses ?? {}).length > 0 && (
        <Card data-enter title="What comes off a claim" subtitle="The part of an own-damage claim you pay yourself">
          <dl className="divide-y divide-border text-small">
            {Object.entries(p.excesses).map(([k, val]) => (
              <div key={k} className="flex flex-wrap justify-between gap-2 py-2"><dt className="text-fg-muted">{EXCESS_LABEL[k] ?? k}</dt>
                <dd className="font-medium text-fg">{typeof val === 'number' ? formatINR(val) : String(val)}</dd></div>
            ))}
          </dl>
        </Card>
      )}
      <DocViewer doc={doc} onClose={() => setDoc(null)} />
    </div>
  );
}

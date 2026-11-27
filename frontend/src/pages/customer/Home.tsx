import { useCallback, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Bell, CheckCircle2, FileText, FileUp, MessageSquare, RefreshCw, ShieldCheck, ShoppingBag, Wallet, Wrench } from 'lucide-react';
import { ProductBadge } from '@/components/cases/CaseBits';
import { Tracker } from '@/components/customer/Tracker';
import { PaymentModal } from '@/components/payment/PaymentModal';
import { Avatar, Badge, Button, Card, CopyRef, Skeleton } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDate, formatRelative } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { HomeAction, HomeData } from '@/lib/meTypes';
import type { DebitNoteView } from '@/lib/paymentTypes';
import { useApi } from '@/lib/useApi';
import { useAuth } from '@/store/auth';
import { toast } from '@/store/toast';

function greeting(d = new Date()): string {
  const h = d.getHours();
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? '' : 's'}`;
const ACTION_ICON = { documents: FileUp, quote: FileText, payment: Wallet, claim_documents: FileUp } as const;
const COVER: Record<string, string> = { comprehensive: 'Comprehensive (package)', own_damage: 'Standalone own damage', third_party: 'Third-party only' };

/** Customer home (docs/06 §1): one column of cards in priority order. What they need to do, where their application is, their policies,
 *  and what has happened lately, all in plain words. */
export default function CustomerHome() {
  const user = useAuth((s) => s.user);
  const ref = useEntrance<HTMLDivElement>();
  const home = useApi<HomeData>('/me/home');
  const [paying, setPaying] = useState<DebitNoteView | null>(null);
  const [opening, setOpening] = useState<string | null>(null);
  const [paidNow, setPaidNow] = useState(false);
  const first = user?.displayName.split(' ')[0] ?? '';
  const d = home.data;
  const { refetch } = home;

  const openPay = useCallback(async (a: HomeAction) => {
    setOpening(a.ref);
    try {
      setPaying(await api.get<DebitNoteView>(`/debit-notes/${encodeURIComponent(a.ref)}`));
    } catch (e) {
      toast.error('Could not open the payment', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setOpening(null);
    }
  }, []);

  const status = d ? [d.counts.applications ? `${plural(d.counts.applications, 'application')} in progress` : 'No applications in progress',
    d.counts.activePolicies ? `${d.counts.activePolicies === 1 ? '1 policy' : `${d.counts.activePolicies} policies`} active` : null,
    d.counts.openClaims ? `${plural(d.counts.openClaims, 'claim')} open` : null].filter(Boolean).join(' · ') : '';

  return (
    <div ref={ref} className="mx-auto max-w-3xl space-y-4">
      <div data-enter>
        <h1 className="text-h1 font-semibold">{greeting()}, {first}</h1>
        <p className="mt-1 text-fg-subtle">{formatDate(new Date())}{status ? ` · ${status}` : ''}</p>
      </div>

      {home.error && !d && (
        <Card><p role="alert" className="text-small text-danger">We couldn't load your home page. {home.error} <button type="button" className="font-semibold underline" onClick={() => void refetch()}>Try again</button></p></Card>
      )}
      {!d && !home.error && <><Skeleton className="h-24" /><Skeleton className="h-48" /><Skeleton className="h-32" /></>}

      {d && (d.actions.length > 0 ? d.actions.map((a) => {
        const Icon = ACTION_ICON[a.kind];
        return (
          <section key={`${a.kind}-${a.ref}`} data-enter aria-label="Action required"
            className={cn('rounded-card border p-5', a.overdue ? 'border-danger bg-danger-soft' : 'border-warn bg-warn-soft')}>
            <p className="text-caption font-semibold uppercase tracking-wide text-fg-muted">Action required</p>
            <div className="mt-1 flex flex-wrap items-center justify-between gap-4">
              <div className="flex min-w-0 items-start gap-3">
                <Icon size={20} className={cn('mt-0.5 shrink-0', a.overdue ? 'text-danger' : 'text-warn')} aria-hidden="true" />
                <div className="min-w-0">
                  <p className="text-h3 font-semibold text-fg">{a.title}{a.overdue && <span className="ml-2 text-small font-semibold text-danger">Overdue</span>}</p>
                  <p className="text-small text-fg-muted">{a.body}</p>
                </div>
              </div>
              {a.kind === 'payment'
                ? <Button size="lg" leftIcon={<Wallet size={18} />} loading={opening === a.ref} onClick={() => void openPay(a)}>{a.label}</Button>
                : <Link to={a.href}><Button size="lg" leftIcon={<Icon size={18} />}>{a.label}</Button></Link>}
            </div>
          </section>
        );
      }) : (
        <Card data-enter className={cn('border-ok bg-ok-soft', paidNow && 'flip-pulse')}>
          <div className="flex items-center gap-3">
            <CheckCircle2 size={22} className="shrink-0 text-ok" aria-hidden="true" />
            <div>
              <p className="font-semibold text-fg">{paidNow ? 'Paid. Your policy is active' : "You're all set"}</p>
              <p className="text-small text-fg-muted">{paidNow ? 'Your documents are ready in My policies.' : 'Nothing needs your attention right now.'}</p>
            </div>
          </div>
        </Card>
      ))}

      {d?.tracker && (
        <Card data-enter title={`Your ${d.tracker.businessType === 'renewal' ? 'renewal' : 'application'}: ${d.tracker.subject ?? 'insurance'}`}
          subtitle={<span className="flex flex-wrap items-center gap-2"><CopyRef value={d.tracker.caseId} /><ProductBadge product={d.tracker.product} /></span>}
          actions={<Link to={`/customer/applications/${d.tracker.caseId}`} className="text-small font-medium text-primary-text hover:underline">Open</Link>}>
          <Tracker steps={d.tracker.steps} current={Math.max(0, d.tracker.step.index)} now={d.tracker.now} />
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
            <span className="flex items-center gap-3"><Avatar initials="SB" size={36} />
              <span><span className="block text-small font-semibold text-fg">{d.tracker.broker.name ?? 'Your broker'}</span>
                <span className="block text-caption text-fg-subtle">is handling your application</span></span></span>
            <Link to={`/customer/messages?thread=${d.tracker.caseId}`}><Button variant="outline" size="sm" leftIcon={<MessageSquare size={14} />}>Message your broker</Button></Link>
          </div>
          {d.tracker.others > 0 && <p className="mt-3 text-caption text-fg-subtle"><Link to="/customer/applications" className="font-medium text-primary-text hover:underline">{plural(d.tracker.others, 'other application')}</Link> in progress.</p>}
        </Card>
      )}

      {d && (
        <section data-enter aria-labelledby="pol-h">
          <div className="mb-2 flex items-center justify-between">
            <h2 id="pol-h" className="text-h3 font-semibold text-fg">My policies</h2>
            <Link to="/customer/policies" className="text-small font-medium text-primary-text hover:underline">All policies</Link>
          </div>
          {d.policies.length === 0 ? (
            <Card><p className="text-small text-fg-muted">No active policies yet. <Link to="/customer/buy" className="font-medium text-primary-text hover:underline">Buy insurance</Link></p></Card>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {d.policies.map((p) => (
                <Card key={p.id} className="flex flex-col">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-fg">{p.subject ?? p.id}</p>
                      <p className="text-caption text-fg-subtle">{p.product === 'LIFE' ? 'Life cover' : COVER[p.coverType ?? ''] ?? 'Motor cover'} · {p.id}</p>
                    </div>
                    {p.status === 'pending_payment' ? <Badge tone="warn" dot>Payment due</Badge>
                      : p.renewalDue ? <Badge tone={(p.daysToExpiry ?? 0) <= 14 ? 'danger' : 'warn'} dot>{(p.daysToExpiry ?? 0) <= 0 ? 'Expired' : `Renew in ${p.daysToExpiry} days`}</Badge>
                        : <Badge tone="ok" dot>Active</Badge>}
                  </div>
                  <p className="mt-2 text-small text-fg-muted">{formatDate(p.periodFrom)} to {formatDate(p.periodTo)}</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <Link to={`/customer/policies?id=${encodeURIComponent(p.id)}`}><Button size="sm" variant="outline" leftIcon={<ShieldCheck size={14} />}>View documents</Button></Link>
                    {p.status === 'active' && p.product !== 'LIFE' && <Link to={`/customer/claims/new?policy=${encodeURIComponent(p.id)}`}><Button size="sm" variant="ghost" leftIcon={<Wrench size={14} />}>File a claim</Button></Link>}
                    {p.renewalDue && <Link to={`/customer/buy?renew=${encodeURIComponent(p.id)}&product=${p.product}`}><Button size="sm" variant="ghost" leftIcon={<RefreshCw size={14} />}>Renew</Button></Link>}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </section>
      )}

      {d && d.activity.length > 0 && (
        <Card data-enter title="Recent activity" actions={<Link to="/customer/notifications" className="text-small font-medium text-primary-text hover:underline">All</Link>}>
          <ul className="divide-y divide-border">
            {d.activity.map((a) => (
              <li key={a.id}>
                <Link to={a.href ?? '/customer/notifications'} className="flex items-start gap-3 py-2.5 hover:bg-surface-2">
                  <Bell size={16} className="mt-0.5 shrink-0 text-fg-subtle" aria-hidden="true" />
                  <span className="min-w-0 flex-1"><span className="block text-small font-medium text-fg">{a.title}</span>
                    <span className="block truncate text-caption text-fg-subtle">{a.body}</span></span>
                  <span className="shrink-0 text-caption text-fg-subtle">{formatRelative(a.at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {d && (
        <Card data-enter title="Buy or renew insurance" subtitle="Motor or Life. Upload your documents and we'll read most of the details from them.">
          <Link to="/customer/buy"><Button leftIcon={<ShoppingBag size={16} />} rightIcon={<ArrowRight size={16} />}>Buy or renew</Button></Link>
        </Card>
      )}

      <PaymentModal open={!!paying} onClose={() => setPaying(null)} leg="customer_to_insurer" notes={paying ? [paying] : []}
        payeeLabel="ACMA Insurance"
        onPaid={() => { setPaidNow(true); void refetch(); }} />
      {d && <p className="sr-only" aria-live="polite">{d.actions.length ? `${plural(d.actions.length, 'thing')} need your attention` : 'Nothing needs your attention'}</p>}
    </div>
  );
}

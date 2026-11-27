import { Link } from 'react-router-dom';
import { ArrowRight, BarChart3, ClipboardCheck, CreditCard, Wrench } from 'lucide-react';
import { InsurerAnalytics } from '@/components/reports/InsurerAnalytics';
import { Button } from '@/components/ui';
import { formatDate } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import { useAuth } from '@/store/auth';
import { PageHeader } from '../common/PageHeader';

/** ACMA Insurance's view: what needs a decision, what has been written, what claims and premium are outstanding. */
export default function UnderwriterDashboard() {
  const user = useAuth((s) => s.user);
  const ref = useEntrance<HTMLDivElement>();
  return (
    <div ref={ref}>
      <PageHeader title={`Welcome, ${user?.displayName.split(' ')[0] ?? ''}`}
        subtitle={`${formatDate(new Date())} · ACMA Insurance · Underwriting`}
        actions={<Link to="/underwriter/underwriting"><Button leftIcon={<ClipboardCheck size={16} />}>Open workbench</Button></Link>} />
      <InsurerAnalytics compact />
      <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { to: '/underwriter/underwriting', Icon: ClipboardCheck, label: 'Underwriting workbench', body: 'Accept, refer or decline (gate 4)' },
          { to: '/underwriter/claims', Icon: Wrench, label: 'Claims to approve', body: 'Settlement decisions (gate 8)' },
          { to: '/underwriter/settlements', Icon: CreditCard, label: 'Premiums and payouts', body: 'See what customers paid; set and pay broker payouts' },
          { to: '/underwriter/reports', Icon: BarChart3, label: 'Reports', body: 'Decisions, production, claims, exports' },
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

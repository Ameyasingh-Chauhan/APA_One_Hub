import { Link, useSearchParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { ClaimWizard } from '@/components/claims/ClaimWizard';
import { useEntrance } from '@/lib/hooks';
import { PageHeader } from '../common/PageHeader';

/** "File a claim" (customer) and "Intimate a claim" (broker): the same wizard. `?policy=` preselects a policy. */
export default function NewClaim({ mode }: { mode: 'customer' | 'broker' }) {
  const ref = useEntrance<HTMLDivElement>();
  const [params] = useSearchParams();
  const base = mode === 'customer' ? '/customer/claims' : '/broker/claims';
  return (
    <div ref={ref} className={mode === 'customer' ? 'mx-auto max-w-4xl' : ''}>
      <div data-enter className="mb-4"><Link to={base} className="inline-flex items-center gap-1 text-small text-fg-subtle hover:text-fg"><ArrowLeft size={14} aria-hidden="true" />{mode === 'customer' ? 'My claims' : 'All claims'}</Link></div>
      <PageHeader title={mode === 'customer' ? 'File a claim' : 'Intimate a claim'}
        subtitle={mode === 'customer' ? 'Four short steps. You can add documents later if you do not have them now.' : 'On behalf of a policyholder. The policy, period and cover are checked as you go.'} />
      <ClaimWizard mode={mode} initialPolicyId={params.get('policy')} base={base} />
    </div>
  );
}

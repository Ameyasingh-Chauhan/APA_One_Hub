/** Users and roles: the accounts, what each may do, and who may act as whom. The four demo logins cannot be deactivated. */
import { useState } from 'react';
import { Lock } from 'lucide-react';
import { Avatar, Badge, Card, Switch, Table } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

interface UserRow { id: string; username: string; displayName: string; initials: string; email: string; roles: string[]; jobTitle?: string; organisationId?: string; active: boolean; demo: boolean }
const ROLE: Record<string, string> = { system_admin: 'System admin', broker_admin: 'Broker', underwriter: 'Underwriter', customer: 'Customer' };
const MAY: Record<string, string> = {
  system_admin: 'Everything; acts as customer, broker or underwriter from the header',
  broker_admin: 'Submissions, gates 1-3, 5a and 7, claims lodging, payments, reports, administration',
  underwriter: 'Underwriting (gate 4), policy issuance (gate 6), claim approval (gate 8), settlements',
  customer: 'Buys insurance, accepts a quote (gate 5b), pays, files claims',
};

export default function UsersPage() {
  const res = useApi<UserRow[]>('/admin/users');
  const [busy, setBusy] = useState<string | null>(null);
  const toggle = async (u: UserRow, active: boolean) => {
    setBusy(u.id);
    try {
      await api.patch(`/admin/users/${u.id}`, { active });
      toast.success(`${u.displayName} ${active ? 'activated' : 'deactivated'}`);
      await res.refetch();
    } catch (e) {
      toast.error('Not changed', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBusy(null);
    }
  };
  const main = (u: UserRow) => (u.roles.includes('system_admin') ? 'system_admin' : u.roles[0] ?? 'customer');

  return (
    <div>
      <PageHeader title="Users & roles" subtitle="Separate logins per role; only the system admin can act as another role" />
      {res.error && !res.data && <Card><p role="alert" className="text-small text-danger">{res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>}
      <Card padded={false}>
        <Table caption="Users" loading={!res.data && !res.error} rowKey={(u) => u.id} rows={res.data ?? []} mobileTitle={(u) => u.displayName} columns={[
          { key: 'u', header: 'User', render: (u) => <span className="flex items-center gap-3"><Avatar initials={u.initials} size={32} /><span className="min-w-0"><span className="block font-medium text-fg">{u.displayName}</span><span className="block text-caption text-fg-subtle">{u.jobTitle ?? u.email}</span></span></span> },
          { key: 'r', header: 'Roles', render: (u) => <span className="flex flex-wrap gap-1">{u.roles.map((r) => <Badge key={r} tone={r === 'system_admin' ? 'primary' : r === 'underwriter' ? 'info' : r === 'broker_admin' ? 'warn' : 'neutral'}>{ROLE[r] ?? r}</Badge>)}</span> },
          { key: 'm', header: 'May do', render: (u) => <span className="text-small text-fg-muted">{MAY[main(u)]}</span>, hideOnMobile: true },
          { key: 'a', header: 'Active', render: (u) => u.demo
            ? <span className="inline-flex items-center gap-1.5 text-caption text-fg-subtle" title="The demo depends on this login"><Lock size={13} aria-hidden="true" />Demo login</span>
            : <span className={busy === u.id ? 'opacity-50' : ''}><Switch checked={u.active} onChange={(v) => void toggle(u, v)} label={`${u.displayName} active`} hideLabel /></span> },
        ]} />
      </Card>
    </div>
  );
}

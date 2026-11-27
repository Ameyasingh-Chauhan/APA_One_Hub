/** Profile for staff (broker, underwriter, admin): who you are, your organisation and roles, and your theme. */
import { Monitor, Moon, Sun } from 'lucide-react';
import { Avatar, Badge, Card } from '@/components/ui';
import { cn } from '@/lib/cn';
import { personaOf, useAuth } from '@/store/auth';
import { useTheme } from '@/theme/ThemeProvider';
import { PageHeader } from './PageHeader';

const ROLE: Record<string, string> = { system_admin: 'System admin', broker_admin: 'Broker', underwriter: 'Underwriter', customer: 'Customer' };

export default function StaffProfile() {
  const user = useAuth((s) => s.user);
  const context = useAuth((s) => s.context);
  const { pref, setPref } = useTheme();
  if (!user) return null;
  const persona = personaOf(user, context);
  const org = persona === 'underwriter' ? 'ACMA Insurance' : user.organisation?.name ?? 'Platform';
  return (
    <div>
      <PageHeader title="Profile" subtitle="Your account and preferences" />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Account">
          <div className="flex items-center gap-4">
            <Avatar initials={user.initials} size={56} tone={user.primaryRole === 'admin' ? 'violet' : persona === 'underwriter' ? 'blue' : 'primary'} />
            <div className="min-w-0">
              <p className="text-h3 font-semibold text-fg">{user.displayName}</p>
              <p className="text-small text-fg-muted">{user.jobTitle ?? ROLE[user.roles[0] ?? ''] ?? ''} · {org}</p>
              <div className="mt-1.5 flex flex-wrap gap-1">{[...new Set(user.roles)].map((r) => <Badge key={r}>{ROLE[r] ?? r}</Badge>)}</div>
            </div>
          </div>
          <dl className="mt-5 grid gap-3 text-small sm:grid-cols-2">
            <div><dt className="text-caption text-fg-subtle">Username</dt><dd className="text-fg">{user.username}</dd></div>
            <div><dt className="text-caption text-fg-subtle">Email</dt><dd className="break-all text-fg">{user.email}</dd></div>
            <div><dt className="text-caption text-fg-subtle">Phone</dt><dd className="text-fg">{user.phone}</dd></div>
            <div><dt className="text-caption text-fg-subtle">Working as</dt><dd className="capitalize text-fg">{persona}</dd></div>
          </dl>
        </Card>
        <Card title="Appearance" subtitle="Applies on this device">
          <div role="radiogroup" aria-label="Theme" className="grid grid-cols-3 gap-2">
            {([['light', 'Light', Sun], ['dark', 'Dark', Moon], ['system', 'System', Monitor]] as const).map(([id, label, Icon]) => (
              <button key={id} type="button" role="radio" aria-checked={pref === id} onClick={() => setPref(id)}
                className={cn('flex flex-col items-center gap-1.5 rounded-card border p-4 text-small transition-colors', pref === id ? 'border-primary bg-primary-soft font-semibold text-primary-text' : 'border-border text-fg-muted hover:bg-surface-2')}>
                <Icon size={20} aria-hidden="true" />{label}
              </button>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}

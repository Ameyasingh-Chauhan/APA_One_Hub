import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Info, LogOut, RotateCcw, UserRound } from 'lucide-react';
import { Avatar, Button, Dropdown, Modal } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { HOME, useAuth, usePersona } from '@/store/auth';
import { toast } from '@/store/toast';
import { useUi } from '@/store/ui';

export function UserMenu() {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const persona = usePersona();
  const refreshCounts = useUi((s) => s.refreshCounts);
  const [confirmReset, setConfirmReset] = useState(false);
  const [resetting, setResetting] = useState(false);
  if (!user) return null;
  const isAdmin = user.primaryRole === 'admin';
  const base = persona === 'customer' ? '/customer' : persona === 'underwriter' ? '/underwriter' : '/broker';
  const roleLabel = isAdmin
    ? `System administrator · acting as ${persona === 'admin' ? 'admin' : persona}`
    : user.jobTitle ?? persona;
  const org = persona === 'customer' ? (user.broker ? `Broker: ${user.broker.name}` : undefined)
    : persona === 'underwriter' ? 'ACMA Insurance' : user.organisation?.name;
  const tone = isAdmin ? 'violet' : persona === 'broker' ? 'primary' : 'blue';
  const canReset = persona === 'broker' || persona === 'admin';

  const doReset = async () => {
    setResetting(true);
    try {
      await api.post('/admin/reset-demo');
      setConfirmReset(false);
      await refreshCounts();
      toast.success('Demo reset', 'All data has been restored to the starting state.');
      navigate(HOME[persona], { replace: true });
    } catch (e) {
      toast.error('Reset failed', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setResetting(false);
    }
  };

  const signOut = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <>
      <Dropdown label="Account" width="w-64"
        trigger={({ open, toggle, id }) => (
          <button type="button" onClick={toggle} aria-haspopup="menu" aria-expanded={open} aria-controls={id}
            aria-label={`Account menu for ${user.displayName}`} className="grid h-10 w-10 place-items-center rounded-full">
            <Avatar initials={user.initials} size={36} tone={tone} />
          </button>
        )}
        header={
          <div className="flex items-center gap-3 border-b border-border px-4 py-3">
            <Avatar initials={user.initials} size={40} tone={tone} />
            <div className="min-w-0">
              <p className="truncate font-semibold">{user.displayName}</p>
              <p className="truncate text-caption text-fg-subtle">{roleLabel}</p>
              {org && <p className="truncate text-caption text-fg-subtle">{org}</p>}
            </div>
          </div>
        }
        items={[
          { id: 'profile', label: 'Profile', icon: <UserRound size={16} />, onSelect: () => navigate(`${base}/profile`) },
          { id: 'about', label: 'About this demo', icon: <Info size={16} />, onSelect: () => navigate('/about') },
          ...(canReset ? [{ id: 'reset', label: 'Reset demo', icon: <RotateCcw size={16} />, onSelect: () => setConfirmReset(true), divider: true }] : []),
          { id: 'out', label: 'Sign out', icon: <LogOut size={16} />, onSelect: () => void signOut(), danger: true, divider: !canReset },
        ]}
      />
      <Modal open={confirmReset} onClose={() => !resetting && setConfirmReset(false)} dismissible={!resetting} size="sm"
        title="Reset the demo?"
        description="Every case, policy, payment, claim and message goes back to the seeded starting state. Uploaded files and generated documents are deleted. You stay signed in."
        footer={
          <>
            <Button variant="outline" onClick={() => setConfirmReset(false)} disabled={resetting}>Cancel</Button>
            <Button variant="primary" onClick={() => void doReset()} loading={resetting} leftIcon={<RotateCcw size={16} />}>Reset demo</Button>
          </>
        }
      >
        <p className="text-small text-fg-muted">This cannot be undone.</p>
      </Modal>
    </>
  );
}

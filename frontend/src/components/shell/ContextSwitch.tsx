import { useLayoutEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Briefcase, Gauge, ShieldCheck, UserRound } from 'lucide-react';
import { cn } from '@/lib/cn';
import type { Persona } from '@/lib/types';
import { toast } from '@/store/toast';
import { HOME, useAuth } from '@/store/auth';

const OPTS: { id: Persona; label: string; Icon: typeof Briefcase; hint: string }[] = [
  { id: 'admin', label: 'Admin', Icon: Gauge, hint: 'Control tower: every record, every portal.' },
  { id: 'customer', label: 'Customer', Icon: UserRound, hint: 'Buying cover, paying and filing claims, as the customer sees it.' },
  { id: 'broker', label: 'Broker', Icon: Briefcase, hint: 'Processing submissions, quoting and collecting premium.' },
  { id: 'underwriter', label: 'Underwriter', Icon: ShieldCheck, hint: 'ACMA Insurance: underwriting, issuing policies, approving claims.' },
];

const ACCENT: Record<Persona, string> = { admin: 'bg-[#7c3aed]', customer: 'bg-info', broker: 'bg-primary-solid', underwriter: 'bg-info' };

/** "Acting as" switch, for the system admin only. Switching changes which portal the admin sees and
 *  which role the server applies to each request; it never logs out or reloads. Broker, underwriter
 *  and customer accounts have no switch: each is its own login. */
export function ContextSwitch() {
  const navigate = useNavigate();
  const { user, context, setContext } = useAuth();
  const wrap = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState<{ x: number; w: number } | null>(null);

  useLayoutEffect(() => {
    const el = wrap.current?.querySelector<HTMLElement>(`[data-ctx="${context}"]`);
    if (el) setThumb({ x: el.offsetLeft, w: el.offsetWidth });
  }, [context, user]);

  if (user?.primaryRole !== 'admin') return null;

  const pick = (p: Persona) => {
    if (p === context) return;
    setContext(p);
    navigate(HOME[p]);
    const o = OPTS.find((x) => x.id === p);
    toast.info(`Acting as ${o?.label.toLowerCase()}`, o?.hint ?? '');
  };

  return (
    <div ref={wrap} role="radiogroup" aria-label="Acting as"
      className="relative hidden h-10 items-center rounded-full border border-border bg-surface-2 p-1 md:flex">
      {thumb && (
        <span aria-hidden="true"
          className={cn('absolute left-0 top-1 h-8 rounded-full shadow-sm transition-[transform,background-color] ease-out', ACCENT[context])}
          style={{ width: thumb.w, transform: `translateX(${thumb.x}px)`, transitionDuration: '240ms' }} />
      )}
      {OPTS.map(({ id, label, Icon, hint }) => {
        const active = context === id;
        return (
          <button key={id} type="button" role="radio" aria-checked={active} data-ctx={id} title={hint} onClick={() => pick(id)}
            className={cn('relative z-[1] inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-small font-semibold transition-colors duration-200',
              active ? 'text-white' : 'text-fg-muted hover:text-fg')}>
            <Icon size={14} aria-hidden="true" />
            <span className="hidden xl:inline">{label}</span>
          </button>
        );
      })}
    </div>
  );
}

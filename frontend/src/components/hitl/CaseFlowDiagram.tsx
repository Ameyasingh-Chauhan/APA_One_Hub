import { useEffect, useRef } from 'react';
import { Briefcase, Check, ShieldCheck, UserRound, X, type LucideIcon } from 'lucide-react';
import { cn } from '@/lib/cn';
import type { GateRow, GatesView } from '@/lib/gateTypes';
import { animate, D, E, prefersReducedMotion } from '@/lib/motion';

const ACTOR_ICON: Record<GateRow['actor'], LucideIcon> = { broker: Briefcase, underwriter: ShieldCheck, customer: UserRound };
const ACTOR_LABEL: Record<GateRow['actor'], string> = { broker: 'Broker', underwriter: 'Insurer', customer: 'Customer' };

/** The eight gates as one line, so the person deciding always sees where the case is in the journey: who owns
 *  each gate, which are done, which is open now, and which are still ahead. Generated from the server's gate view. */
export function CaseFlowDiagram({ view, className }: { view: GatesView; className?: string }) {
  const nodes = useRef<Record<number, HTMLLIElement | null>>({});
  const seen = useRef<Record<number, string>>({});

  useEffect(() => {
    // A node that has just become done pops once; nothing moves while the diagram just sits there.
    for (const g of view.gates) {
      const before = seen.current[g.stage];
      seen.current[g.stage] = g.status;
      const el = nodes.current[g.stage]?.querySelector('[data-dot]');
      if (before && before !== g.status && el && !prefersReducedMotion()) {
        animate({ targets: el, scale: [1, 1.35, 1], duration: D.slow, easing: E.spring });
      }
    }
  }, [view]);

  return (
    <ol className={cn('flex items-start overflow-x-auto pb-1', className)} aria-label="Where this case is in the journey">
      {view.gates.map((g, i) => {
        const done = g.status === 'approved';
        const rejected = g.status === 'rejected';
        const current = view.openStage === g.stage;
        const Icon = ACTOR_ICON[g.actor];
        return (
          <li key={g.stage} ref={(el) => { nodes.current[g.stage] = el; }} aria-current={current ? 'step' : undefined}
            className="relative flex min-w-[88px] flex-1 flex-col items-center text-center">
            {i < view.gates.length - 1 && (
              <span aria-hidden="true" className="absolute left-1/2 right-[-50%] top-[17px] h-0.5 overflow-hidden rounded bg-border">
                <span className="block h-full w-full origin-left bg-ok transition-transform duration-500 ease-out" style={{ transform: `scaleX(${done ? 1 : 0})` }} />
              </span>
            )}
            <span data-dot className={cn('relative z-[1] grid h-9 w-9 place-items-center rounded-full border-2',
              done ? 'border-ok bg-ok text-surface' : rejected ? 'border-danger bg-danger text-surface' : current ? 'border-primary bg-surface text-primary-text shadow-md' : 'border-border-strong bg-surface text-fg-subtle')}>
              {done ? <Check size={16} strokeWidth={3} aria-hidden="true" /> : rejected ? <X size={16} strokeWidth={3} aria-hidden="true" /> : <Icon size={16} aria-hidden="true" />}
              {current && <span aria-hidden="true" className="absolute -inset-1 animate-ping rounded-full border border-primary opacity-40 [animation-duration:2s]" />}
            </span>
            <span className={cn('mt-1.5 text-caption leading-tight', current ? 'font-semibold text-fg' : done ? 'text-fg-muted' : 'text-fg-subtle')}>{g.name}</span>
            <span className="text-[10px] uppercase tracking-wide text-fg-subtle">{ACTOR_LABEL[g.actor]}</span>
            <span className="sr-only">{done ? ', approved' : rejected ? ', rejected' : current ? ', open now' : ', not yet'}</span>
          </li>
        );
      })}
    </ol>
  );
}

import { useEffect, useRef } from 'react';
import { AlertTriangle, Check } from 'lucide-react';
import { AutomationEdgeLogo } from '@/components/shell/AutomationEdgeLogo';
import { cn } from '@/lib/cn';
import { anime, prefersReducedMotion } from '@/lib/motion';
import type { SystemState } from '@/lib/workflow';

export const SYSTEM_LABEL: Record<string, string> = {
  VERTEX_AI: 'Vertex AI · Gemini', APAG_CORE: 'APAG Core', DMS: 'Document store', PAYMENT_GATEWAY: 'Payment gateway',
  MAIL: 'Mail', SMS: 'SMS', DMVIC: 'DMVIC', KRA: 'KRA iTax', AUTOMATION_EDGE: 'AutomationEdge',
};

/** One spoke of the diagram: a track from the orchestrator to a system. While the system is being called a
 *  pulse runs along the track (anime.js, only while calling); done fills it green; an error turns it red. */
function Track({ name, state }: { name: string; state?: SystemState }) {
  const pulse = useRef<HTMLSpanElement>(null);
  const calling = state === 'calling';
  useEffect(() => {
    if (!calling || prefersReducedMotion() || !pulse.current) return;
    const inst = anime({ targets: pulse.current, left: ['0%', '100%'], opacity: [0, 1, 1, 0], duration: 1100, easing: 'easeInOutSine', loop: true });
    return () => inst.pause();
  }, [calling]);

  return (
    <li className="flex items-center gap-3">
      <span className="relative h-0.5 flex-1 rounded bg-border" aria-hidden="true">
        <span className={cn('absolute inset-y-0 left-0 rounded transition-[width,background-color] duration-500',
          state === 'done' ? 'w-full bg-ok' : state === 'error' ? 'w-full bg-danger' : calling ? 'w-full bg-info' : 'w-0')} />
        {calling && <span ref={pulse} className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary shadow-[0_0_10px_2px_var(--primary)]" />}
      </span>
      <span className={cn('inline-flex h-7 min-w-[148px] items-center gap-2 rounded-full border px-3 text-caption font-medium transition-colors duration-300',
        calling ? 'border-info bg-info-soft text-info' : state === 'done' ? 'border-ok text-ok' : state === 'error' ? 'border-danger text-danger' : 'border-border text-fg-subtle')}>
        {state === 'done' ? <Check size={13} strokeWidth={3} aria-hidden="true" /> : state === 'error' ? <AlertTriangle size={13} aria-hidden="true" />
          : <span className={cn('h-1.5 w-1.5 rounded-full bg-current', calling && 'animate-pulse')} aria-hidden="true" />}
        {SYSTEM_LABEL[name] ?? name}
        <span className="sr-only">{calling ? ' in use' : state === 'done' ? ' done' : state === 'error' ? ' failed' : ' not used yet'}</span>
      </span>
    </li>
  );
}

/** The integration map for this run: AutomationEdge in the centre, every system it touched on its own spoke.
 *  It only shows what the server reports (`system` events), never a scripted tour. */
export function SystemFlow({ systems, states }: { systems: string[]; states: Record<string, SystemState> }) {
  if (systems.length === 0) return null;
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-center" aria-label="Systems">
      <div className="flex shrink-0 flex-col items-center gap-1.5 rounded-card border border-border bg-surface-2 px-5 py-3 sm:w-44">
        <span className="text-caption text-fg-subtle">Orchestrated by</span>
        <AutomationEdgeLogo className="h-6" />
      </div>
      <ul className="flex flex-1 flex-col gap-2.5">{systems.map((s) => <Track key={s} name={s} state={states[s]} />)}</ul>
    </div>
  );
}

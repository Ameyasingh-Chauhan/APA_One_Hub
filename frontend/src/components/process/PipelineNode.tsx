import { useEffect, useRef } from 'react';
import type { LucideIcon } from 'lucide-react';
import { cn } from '@/lib/cn';
import { anime, animate, drawPath, prefersReducedMotion } from '@/lib/motion';
import type { StepStatus } from '@/lib/workflow';

const RING_MASK = 'radial-gradient(farthest-side, transparent calc(100% - 3px), black calc(100% - 3px))';

/** One stage of the pipeline. Pending: hollow with its icon. Running: filled, a spinning arc and two ripples
 *  that expand and fade (anime.js, looping only while the step is running). Done: green, a drawn tick and a
 *  one-off burst ring. Failed: red. */
export function PipelineNode({ status, index, Icon }: { status: StepStatus; index: number; Icon: LucideIcon }) {
  const tick = useRef<SVGPathElement>(null);
  const ripples = useRef<HTMLSpanElement[]>([]);
  const burst = useRef<HTMLSpanElement>(null);
  const prev = useRef<StepStatus>(status);

  useEffect(() => {
    const before = prev.current;
    prev.current = status;
    if (status === 'running' && !prefersReducedMotion()) {
      const inst = anime({
        targets: ripples.current.filter(Boolean), scale: [1, 2.1], opacity: [0.45, 0], duration: 1500, easing: 'easeOutSine',
        loop: true, delay: anime.stagger(550),
      });
      return () => inst.pause();
    }
    if (status === 'done' && before !== 'done') {
      drawPath(tick.current, 260);
      if (burst.current) animate({ targets: burst.current, scale: [0.8, 1.9], opacity: [0.55, 0], duration: 620, easing: 'easeOutCubic' });
    }
    return undefined;
  }, [status]);

  const base = 'relative grid h-11 w-11 shrink-0 place-items-center rounded-full';
  if (status === 'running') {
    return (
      <span className={cn(base, 'bg-primary-solid text-primary-solid-fg shadow-md')} aria-hidden="true">
        {[0, 1].map((i) => (
          <span key={i} ref={(el) => { if (el) ripples.current[i] = el; }} className="pointer-events-none absolute inset-0 rounded-full bg-primary opacity-0" />
        ))}
        <span className="absolute -inset-1.5 animate-spin-ring rounded-full"
          style={{ background: 'conic-gradient(from 0deg, transparent 0%, transparent 40%, var(--primary) 100%)', mask: RING_MASK, WebkitMask: RING_MASK }} />
        <Icon size={20} strokeWidth={2.2} />
      </span>
    );
  }
  if (status === 'done') {
    return (
      <span className={cn(base, 'bg-ok text-surface')} aria-hidden="true">
        <span ref={burst} className="pointer-events-none absolute inset-0 rounded-full border-2 border-ok opacity-0" />
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
          <path ref={tick} d="M5 12.5l4.5 4.5L19 7.5" />
        </svg>
      </span>
    );
  }
  if (status === 'failed') {
    return <span className={cn(base, 'bg-danger text-surface')} aria-hidden="true"><Icon size={20} /><span className="absolute -right-0.5 -top-0.5 grid h-4 w-4 place-items-center rounded-full bg-surface text-[11px] font-bold text-danger">!</span></span>;
  }
  return (
    <span className={cn(base, 'border-2 border-border-strong bg-surface text-fg-subtle')} aria-hidden="true">
      <Icon size={19} />
      <span className="absolute -right-1 -top-1 grid h-4 w-4 place-items-center rounded-full bg-surface-3 text-[10px] font-semibold text-fg-muted">{index + 1}</span>
    </span>
  );
}

/** The line to the next node. It fills green as the previous step completes; while the next step runs, glowing
 *  pulses travel along it (horizontal from md; a soft pulse on the vertical mobile layout). */
export function Connector({ filled, active }: { filled: boolean; active: boolean }) {
  return (
    <span
      aria-hidden="true"
      className="absolute bottom-0 left-[21px] top-12 w-0.5 overflow-hidden rounded bg-border md:bottom-auto md:left-[calc(50%+30px)] md:right-[calc(-50%+30px)] md:top-[21px] md:h-0.5 md:w-auto"
    >
      <span className="absolute inset-0 origin-top bg-ok transition-transform duration-500 ease-out md:hidden" style={{ transform: `scaleY(${filled ? 1 : 0})` }} />
      <span className="absolute inset-0 hidden origin-left bg-ok transition-transform duration-500 ease-out md:block" style={{ transform: `scaleX(${filled ? 1 : 0})` }} />
      {active && <span className="absolute inset-0 animate-pulse bg-primary opacity-60 md:hidden" />}
      {active && (
        <span className="absolute inset-0 hidden animate-travel md:block">
          <span className="absolute right-0 top-1/2 h-1 w-10 -translate-y-1/2 rounded-full bg-gradient-to-r from-transparent to-primary" />
          <span className="absolute right-0 top-1/2 h-2.5 w-2.5 -translate-y-1/2 rounded-full bg-primary shadow-[0_0_8px_var(--primary)]" />
        </span>
      )}
    </span>
  );
}

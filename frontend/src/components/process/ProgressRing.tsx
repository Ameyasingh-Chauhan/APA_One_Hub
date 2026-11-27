import { useEffect, useRef, useState } from 'react';
import { animate, countUp, D, E } from '@/lib/motion';

/** Overall progress as a ring. The arc eases to each new value and the number counts up with it (anime.js),
 *  so the ring is always moving toward what the server has actually reported. */
export function ProgressRing({ value, size = 112, stroke = 9, tone = 'primary', done = false, failed = false }: {
  value: number;
  size?: number;
  stroke?: number;
  tone?: 'primary' | 'ok';
  done?: boolean;
  failed?: boolean;
}) {
  const arc = useRef<SVGCircleElement>(null);
  const shown = useRef(0);
  const [pct, setPct] = useState(0);
  const r = (size - stroke) / 2;
  const c = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(1, value));

  useEffect(() => {
    const el = arc.current;
    if (!el) return;
    const inst = animate({ targets: el, strokeDashoffset: c * (1 - clamped), duration: D.slow + 200, easing: E.out });
    const stop = countUp(shown.current, Math.round(clamped * 100), (v) => setPct(v), D.slow + 200);
    shown.current = Math.round(clamped * 100);
    return () => {
      inst.pause();
      stop();
    };
  }, [clamped, c]);

  const colour = failed ? 'var(--danger)' : done || tone === 'ok' ? 'var(--ok)' : 'var(--primary)';
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={`${pct}% complete`}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--border)" strokeWidth={stroke} />
        <circle ref={arc} cx={size / 2} cy={size / 2} r={r} fill="none" stroke={colour} strokeWidth={stroke} strokeLinecap="round"
          strokeDasharray={c} strokeDashoffset={c} style={{ transition: 'stroke 200ms' }} />
      </svg>
      <div className="absolute inset-0 grid place-items-center">
        <span className="tabular text-h2 font-semibold text-fg">{pct}<span className="text-small font-medium text-fg-subtle">%</span></span>
      </div>
    </div>
  );
}

/** The three marks of the payment modal (docs/08 §2): the processing ring, and the success tick / failure cross that the ring
 *  turns into. Only transform and opacity move; under reduced motion each mark simply appears (opacity only, no draw). */
import { useEffect, useRef } from 'react';
import { anime, prefersReducedMotion } from '@/lib/motion';

const SIZE = 88;

/** Orange conic ring, 1.1 s rotation, with a soft pulsing glow behind it. */
export function ProcessingRing() {
  return (
    <div className="relative grid place-items-center" style={{ width: SIZE, height: SIZE }} aria-hidden="true">
      <span className="pay-glow absolute inset-0 rounded-full" />
      <span
        className="absolute inset-0 animate-spin-ring rounded-full motion-reduce:animate-none"
        style={{
          background: 'conic-gradient(from 0deg, transparent 0deg, var(--primary) 300deg, transparent 360deg)',
          WebkitMask: 'radial-gradient(farthest-side, transparent calc(100% - 7px), #000 calc(100% - 6px))',
          mask: 'radial-gradient(farthest-side, transparent calc(100% - 7px), #000 calc(100% - 6px))',
        }}
      />
      <span className="absolute inset-[7px] rounded-full bg-surface" />
    </div>
  );
}

/** The ring contracts into a filled circle (scale 1 → 0.85 → 1, 320 ms, easeOutBack), the mark draws inside it 120 ms after the
 *  circle settles (260 ms, easeOutCubic), and one soft ripple expands and fades (500 ms). `onSettled` fires when the mark is drawn,
 *  so the text below can follow it. */
export function ResultMark({ kind, onSettled }: { kind: 'success' | 'failure'; onSettled?: () => void }) {
  const ring = useRef<HTMLSpanElement>(null);
  const disc = useRef<HTMLSpanElement>(null);
  const ripple = useRef<HTMLSpanElement>(null);
  const paths = useRef<(SVGPathElement | null)[]>([]);
  const settled = useRef(onSettled);
  settled.current = onSettled;

  useEffect(() => {
    const strokes = paths.current.filter((p): p is SVGPathElement => !!p);
    for (const p of strokes) {
      const len = p.getTotalLength();
      p.style.strokeDasharray = `${len}`;
      p.style.strokeDashoffset = `${len}`;
    }
    if (prefersReducedMotion()) {
      for (const p of strokes) p.style.strokeDashoffset = '0';
      if (ring.current) ring.current.style.opacity = '0';
      const tl = anime({ targets: disc.current, opacity: [0, 1], duration: 160, easing: 'linear', complete: () => settled.current?.() });
      return () => tl.pause();
    }
    const tl = anime.timeline({ autoplay: true });
    tl.add({ targets: [ring.current, disc.current], scale: [1, 0.85], duration: 110, easing: 'easeInQuad' })
      .add({ targets: disc.current, opacity: [0, 1], duration: 90, easing: 'linear' }, 20)
      .add({ targets: ring.current, opacity: [1, 0], duration: 120, easing: 'linear' }, 60)
      .add({ targets: disc.current, scale: [0.85, 1], duration: 210, easing: 'easeOutBack' }, 110)
      .add({ targets: strokes, strokeDashoffset: (el: SVGPathElement) => [el.getTotalLength(), 0], duration: kind === 'success' ? 260 : 200,
             delay: anime.stagger(90), easing: 'easeOutCubic', complete: () => settled.current?.() }, 440)
      .add({ targets: ripple.current, scale: [1, 1.9], opacity: [0.45, 0], duration: 500, easing: 'easeOutCubic' }, 330);
    return () => tl.pause();
  }, [kind]);

  const ok = kind === 'success';
  return (
    <div className="relative grid place-items-center" style={{ width: SIZE, height: SIZE }} aria-hidden="true">
      <span ref={ripple} className={`absolute inset-0 rounded-full opacity-0 ${ok ? 'bg-ok' : 'bg-danger'}`} />
      <span ref={ring} className="absolute inset-0 rounded-full"
        style={{ background: 'conic-gradient(var(--primary), var(--primary))',
                 WebkitMask: 'radial-gradient(farthest-side, transparent calc(100% - 7px), #000 calc(100% - 6px))',
                 mask: 'radial-gradient(farthest-side, transparent calc(100% - 7px), #000 calc(100% - 6px))' }} />
      <span ref={disc} className={`absolute inset-0 grid place-items-center rounded-full opacity-0 ${ok ? 'bg-ok' : 'bg-danger'}`}>
        <svg width="44" height="44" viewBox="0 0 44 44" fill="none" className="text-surface">
          {ok ? (
            <path ref={(el) => { paths.current[0] = el; }} d="M12 22.5l6.5 6.5L32 15.5" stroke="currentColor" strokeWidth="4.2" strokeLinecap="round" strokeLinejoin="round" />
          ) : (
            <>
              <path ref={(el) => { paths.current[0] = el; }} d="M15 15l14 14" stroke="currentColor" strokeWidth="4.2" strokeLinecap="round" />
              <path ref={(el) => { paths.current[1] = el; }} d="M29 15L15 29" stroke="currentColor" strokeWidth="4.2" strokeLinecap="round" />
            </>
          )}
        </svg>
      </span>
    </div>
  );
}

/** A brief, restrained burst: 18 particles, orange and green, 700 ms. Customer leg only; skipped under reduced motion. */
export function Confetti({ fire }: { fire: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!fire || prefersReducedMotion() || !box.current) return;
    const bits = Array.from(box.current.children) as HTMLElement[];
    const inst = anime({
      targets: bits,
      translateX: () => anime.random(-120, 120),
      translateY: () => anime.random(-110, 30),
      rotate: () => anime.random(-180, 180),
      scale: [{ value: 1, duration: 120 }, { value: 0.6, duration: 580 }],
      opacity: [{ value: 1, duration: 80 }, { value: 0, duration: 620, delay: 0 }],
      duration: 700,
      easing: 'easeOutCubic',
      delay: anime.stagger(8),
    });
    return () => inst.pause();
  }, [fire]);
  return (
    <div ref={box} className="pointer-events-none absolute left-1/2 top-1/2 h-0 w-0" aria-hidden="true">
      {Array.from({ length: 18 }, (_, i) => (
        <span key={i} className={`absolute block rounded-[2px] opacity-0 ${i % 2 ? 'bg-ok' : 'bg-primary'}`}
          style={{ width: i % 3 ? 6 : 8, height: i % 3 ? 10 : 6, left: -3, top: -4 }} />
      ))}
    </div>
  );
}

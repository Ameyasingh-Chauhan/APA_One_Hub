/** Motion presets and the reduced-motion-safe anime.js wrapper (docs/02 §5).
 *
 *  anime.js  → stateful sequences: indicator slide, icon rotate, count-up, mount stagger,
 *              checkmark draw, reject shake, pipelines.
 *  motion/react → enter/exit presence (modal, drawer, toast, dropdown), under
 *              <MotionConfig reducedMotion="user">.
 *  Only transform and opacity are ever animated. */
import anime from 'animejs';

export const D = { fast: 150, base: 240, slow: 400, pipeline: 600 } as const;
export const E = { out: 'easeOutCubic', inOut: 'easeInOutQuad', spring: 'spring(1, 80, 12, 0)' } as const;

/** Cubic-bezier equivalents for motion/react and CSS. */
export const EASE = {
  out: [0.33, 1, 0.68, 1] as [number, number, number, number],
  in: [0.32, 0, 0.67, 0] as [number, number, number, number],
  inOut: [0.45, 0, 0.55, 1] as [number, number, number, number],
};

export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

type AnimeParams = anime.AnimeParams;

/** anime() that, under reduced motion, completes instantly at its final values. */
export function animate(params: AnimeParams): anime.AnimeInstance {
  if (prefersReducedMotion()) {
    return anime({ ...params, duration: 0, delay: 0, endDelay: 0, loop: false });
  }
  return anime(params);
}

/** Count a number up (or from a previous value) and hand each frame to `render`. */
export function countUp(from: number, to: number, render: (v: number) => void, duration: number = D.pipeline): () => void {
  if (prefersReducedMotion() || from === to) {
    // Synchronous: no frame where the old value is visible.
    render(to);
    return () => undefined;
  }
  const state = { v: from };
  const inst = animate({
    targets: state,
    v: to,
    round: 1,
    duration,
    easing: E.out,
    update: () => render(state.v),
  });
  return () => inst.pause();
}

/** Fade-up entrance with a stagger — call once on mount, never on re-render. */
export function entrance(targets: Element[] | NodeListOf<Element>, stagger = 30): void {
  if (!targets || (targets as Element[]).length === 0) return;
  animate({
    targets,
    opacity: [0, 1],
    translateY: [8, 0],
    duration: D.base,
    easing: E.out,
    delay: anime.stagger(stagger),
  });
}

/** Reject feedback: a 4px horizontal shake, 3 cycles, 300 ms. */
export function shake(el: Element | null): void {
  if (!el) return;
  animate({ targets: el, translateX: [0, -4, 4, -4, 4, -4, 4, 0], duration: 300, easing: 'linear' });
}

/** Draw an SVG stroke from nothing (checkmark, cross). */
export function drawPath(path: SVGPathElement | null, duration = 220, delay = 0): void {
  if (!path) return;
  const len = path.getTotalLength();
  path.style.strokeDasharray = `${len}`;
  animate({ targets: path, strokeDashoffset: [len, 0], duration, delay, easing: E.out });
}

export { anime };

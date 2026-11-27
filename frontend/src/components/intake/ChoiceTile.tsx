import { useEffect, useRef, type ReactNode } from 'react';
import type { LucideIcon } from 'lucide-react';
import { cn } from '@/lib/cn';
import { anime, animate, D, E, prefersReducedMotion } from '@/lib/motion';

/** A large selectable tile (radio semantics). Selecting it pops the icon (anime.js spring) and draws the
 *  tick; nothing animates while it just sits there. */
export function ChoiceTile({ title, body, Icon, selected, onSelect, tint, ring, footer, disabled = false }: {
  title: string;
  body: string;
  Icon: LucideIcon;
  selected: boolean;
  onSelect: () => void;
  /** classes for the icon plate, e.g. `bg-primary-soft text-primary-text` */
  tint: string;
  /** border colour class when selected, e.g. `border-primary` */
  ring: string;
  footer?: ReactNode;
  disabled?: boolean;
}) {
  const icon = useRef<HTMLSpanElement>(null);
  const tick = useRef<SVGPathElement>(null);
  const first = useRef(true);

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    if (!selected || prefersReducedMotion()) return;
    if (icon.current) animate({ targets: icon.current, scale: [1, 1.22, 1], rotate: [0, -6, 0], duration: 520, easing: E.spring });
    const p = tick.current;
    if (p) {
      const len = p.getTotalLength();
      p.style.strokeDasharray = `${len}`;
      anime({ targets: p, strokeDashoffset: [len, 0], duration: 260, easing: 'easeOutCubic' });
    }
  }, [selected]);

  return (
    <button type="button" role="radio" aria-checked={selected} disabled={disabled} onClick={onSelect} data-tile
      className={cn('group relative flex min-h-[172px] flex-col rounded-card border-2 bg-surface p-5 text-left shadow-sm',
        'transition-[border-color,box-shadow,transform] duration-200 ease-out hover:-translate-y-0.5 hover:shadow-md active:translate-y-0',
        'disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:translate-y-0',
        selected ? cn(ring, 'shadow-md') : 'border-border hover:border-border-strong')}>
      <span className="flex items-start justify-between gap-3">
        <span ref={icon} className={cn('grid h-14 w-14 place-items-center rounded-card', tint)} aria-hidden="true">
          <Icon size={28} strokeWidth={1.8} />
        </span>
        <span className={cn('grid h-6 w-6 place-items-center rounded-full border-2 transition-colors duration-150',
          selected ? 'border-transparent bg-ok text-surface' : 'border-border-strong')} aria-hidden="true">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round"
            className={selected ? 'opacity-100' : 'opacity-0'}>
            <path ref={tick} d="M5 12.5l4.5 4.5L19 7.5" />
          </svg>
        </span>
      </span>
      <span className="mt-4 block text-h3 font-semibold text-fg">{title}</span>
      <span className="mt-1 block text-small text-fg-muted">{body}</span>
      {footer && <span className="mt-3 block">{footer}</span>}
      <span className="sr-only">{selected ? 'Selected' : ''}</span>
    </button>
  );
}

/** Row of tiles: they rise in once, staggered, when the step first appears. */
export function TileGrid({ label, children, cols = 2 }: { label: string; children: ReactNode; cols?: 2 | 3 }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const tiles = ref.current?.querySelectorAll('[data-tile]');
    if (tiles?.length) animate({ targets: tiles, opacity: [0, 1], translateY: [14, 0], scale: [0.97, 1], delay: anime.stagger(90), duration: D.slow, easing: E.out });
  }, []);
  return (
    <div ref={ref} role="radiogroup" aria-label={label} className={cn('grid gap-4', cols === 3 ? 'sm:grid-cols-3' : 'sm:grid-cols-2')}>
      {children}
    </div>
  );
}

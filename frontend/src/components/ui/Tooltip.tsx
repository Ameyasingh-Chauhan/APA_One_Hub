import { useId, useLayoutEffect, useRef, useState, type ReactElement, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { cn } from '@/lib/cn';

const GAP = 8;
const EDGE = 8;

/** Hover and keyboard-focus tooltip. Wraps a single focusable trigger.
 *  The bubble is portalled to <body> with fixed positioning and kept inside the viewport, so a card with
 *  overflow-hidden (or a scrolling panel) can never cut it off. */
export function Tooltip({ content, children, side = 'top', className }: {
  content: ReactNode;
  children: ReactElement;
  side?: 'top' | 'bottom' | 'right';
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  const trigger = useRef<HTMLSpanElement>(null);
  const bubble = useRef<HTMLSpanElement>(null);
  const id = useId();

  useLayoutEffect(() => {
    if (!open) { setPos(null); return; }
    const place = () => {
      const t = trigger.current?.getBoundingClientRect();
      const b = bubble.current?.getBoundingClientRect();
      if (!t || !b) return;
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      let left: number;
      let top: number;
      if (side === 'right' && t.right + GAP + b.width <= vw - EDGE) {
        left = t.right + GAP;
        top = t.top + t.height / 2 - b.height / 2;
      } else {
        left = t.left + t.width / 2 - b.width / 2;
        const above = t.top - GAP - b.height;
        const below = t.bottom + GAP;
        // Prefer the requested side; flip when it would leave the viewport.
        top = side === 'bottom' ? (below + b.height <= vh - EDGE ? below : above) : (above >= EDGE ? above : below);
      }
      left = Math.min(Math.max(EDGE, left), vw - b.width - EDGE);
      top = Math.min(Math.max(EDGE, top), vh - b.height - EDGE);
      setPos({ left, top });
    };
    place();
    window.addEventListener('scroll', place, true);
    window.addEventListener('resize', place);
    return () => { window.removeEventListener('scroll', place, true); window.removeEventListener('resize', place); };
  }, [open, side, content]);

  return (
    <span ref={trigger} className={cn('relative inline-flex', className)}
      onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
      onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}
      aria-describedby={open ? id : undefined}>
      {children}
      {open && createPortal(
        <span ref={bubble} role="tooltip" id={id}
          style={{ left: pos?.left ?? 0, top: pos?.top ?? 0, visibility: pos ? 'visible' : 'hidden' }}
          className="pointer-events-none fixed z-tooltip w-max max-w-[260px] rounded-input bg-fg px-2.5 py-1.5 text-caption font-medium text-surface shadow-md">
          {content}
        </span>,
        document.body,
      )}
    </span>
  );
}

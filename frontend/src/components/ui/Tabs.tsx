import { useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { cn } from '@/lib/cn';
import { CountBadge } from './Badge';

export interface TabItem {
  id: string;
  label: string;
  count?: number;
  disabled?: boolean;
}

interface TabsProps {
  items: TabItem[];
  value: string;
  onChange: (id: string) => void;
  className?: string;
  /** aria label for the tablist */
  label: string;
}

/** Underline tabs; the indicator slides via transform (no width animation — it is scaled). */
export function Tabs({ items, value, onChange, className, label }: TabsProps) {
  const listRef = useRef<HTMLDivElement>(null);
  const [ind, setInd] = useState<{ x: number; w: number } | null>(null);

  useLayoutEffect(() => {
    const el = listRef.current?.querySelector<HTMLElement>(`[data-tab="${CSS.escape(value)}"]`);
    if (el) setInd({ x: el.offsetLeft, w: el.offsetWidth });
  }, [value, items]);

  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
    e.preventDefault();
    const enabled = items.filter((i) => !i.disabled);
    const idx = enabled.findIndex((i) => i.id === value);
    const next =
      e.key === 'Home' ? enabled[0] : e.key === 'End' ? enabled[enabled.length - 1]
        : enabled[(idx + (e.key === 'ArrowRight' ? 1 : -1) + enabled.length) % enabled.length];
    if (next) {
      onChange(next.id);
      listRef.current?.querySelector<HTMLElement>(`[data-tab="${CSS.escape(next.id)}"]`)?.focus();
    }
  };

  return (
    <div ref={listRef} role="tablist" aria-label={label} onKeyDown={onKey}
      className={cn('relative flex gap-1 overflow-x-auto border-b border-border', className)}>
      {items.map((t) => {
        const active = t.id === value;
        return (
          <button key={t.id} type="button" role="tab" data-tab={t.id} aria-selected={active} tabIndex={active ? 0 : -1}
            disabled={t.disabled} onClick={() => onChange(t.id)}
            className={cn('relative inline-flex h-11 shrink-0 items-center gap-2 px-3 text-body transition-colors duration-150',
              active ? 'font-semibold text-fg' : 'text-fg-muted hover:text-fg', t.disabled && 'cursor-not-allowed opacity-40')}>
            {t.label}
            <CountBadge count={t.count} />
          </button>
        );
      })}
      {ind && (
        <span aria-hidden="true" className="absolute bottom-0 left-0 h-0.5 w-px origin-left bg-primary transition-transform ease-out"
          style={{ transform: `translateX(${ind.x}px) scaleX(${ind.w})`, transitionDuration: '240ms' }} />
      )}
    </div>
  );
}

export function TabPanel({ id, value, children }: { id: string; value: string; children: ReactNode }) {
  if (id !== value) return null;
  return <div role="tabpanel">{children}</div>;
}

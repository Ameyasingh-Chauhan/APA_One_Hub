import { useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { cn } from '@/lib/cn';
import { useClickOutside, useEscape } from '@/lib/hooks';
import { EASE } from '@/lib/motion';

export interface DropdownItem {
  id: string;
  label: ReactNode;
  icon?: ReactNode;
  onSelect?: () => void;
  danger?: boolean;
  disabled?: boolean;
  /** render a divider before this item */
  divider?: boolean;
}

interface DropdownProps {
  trigger: (props: { open: boolean; toggle: () => void; id: string }) => ReactNode;
  items?: DropdownItem[];
  /** Custom panel content instead of a menu (e.g. the notification panel). */
  children?: ReactNode | ((close: () => void) => ReactNode);
  align?: 'left' | 'right';
  width?: string;
  header?: ReactNode;
  label: string;
}

export function Dropdown({ trigger, items, children, align = 'right', width = 'w-56', header, label }: DropdownProps) {
  const [open, setOpen] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const id = `dd-${label.replace(/\s+/g, '-').toLowerCase()}`;
  const close = () => setOpen(false);
  useClickOutside([wrap], close, open);
  useEscape(close, open);

  const onMenuKey = (e: KeyboardEvent) => {
    if (!['ArrowDown', 'ArrowUp'].includes(e.key) || !menu.current) return;
    e.preventDefault();
    const els = Array.from(menu.current.querySelectorAll<HTMLElement>('[role="menuitem"]:not([disabled])'));
    const i = els.indexOf(document.activeElement as HTMLElement);
    els[(i + (e.key === 'ArrowDown' ? 1 : -1) + els.length) % els.length]?.focus();
  };

  return (
    <div ref={wrap} className="relative">
      {trigger({ open, toggle: () => setOpen((o) => !o), id })}
      <AnimatePresence>
        {open && (
          <motion.div
            ref={menu} id={id} role={items ? 'menu' : 'dialog'} aria-label={label} onKeyDown={onMenuKey}
            className={cn('absolute top-full z-palette mt-2 origin-top overflow-hidden rounded-card border border-border bg-surface shadow-lg',
              align === 'right' ? 'right-0 origin-top-right' : 'left-0 origin-top-left', width)}
            initial={{ opacity: 0, transform: 'translateY(-4px) scale(0.98)' }}
            animate={{ opacity: 1, transform: 'translateY(0px) scale(1)' }}
            exit={{ opacity: 0, transform: 'translateY(-4px) scale(0.98)', transition: { duration: 0.1 } }}
            transition={{ duration: 0.14, ease: EASE.out }}
          >
            {header}
            {items && (
              <div className="py-1">
                {items.map((it) => (
                  <div key={it.id}>
                    {it.divider && <div className="my-1 h-px bg-border" role="separator" />}
                    <button type="button" role="menuitem" disabled={it.disabled}
                      onClick={() => { close(); it.onSelect?.(); }}
                      className={cn('flex h-10 w-full items-center gap-2.5 px-3 text-left text-body transition-colors duration-100',
                        it.danger ? 'text-danger hover:bg-danger-soft' : 'text-fg hover:bg-surface-2', 'disabled:opacity-40')}>
                      {it.icon && <span className="shrink-0 text-fg-subtle" aria-hidden="true">{it.icon}</span>}
                      {it.label}
                    </button>
                  </div>
                ))}
              </div>
            )}
            {typeof children === 'function' ? children(close) : children}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

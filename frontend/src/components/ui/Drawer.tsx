import { useId, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion } from 'motion/react';
import { X } from 'lucide-react';
import { cn } from '@/lib/cn';
import { useEscape, useFocusTrap, useScrollLock } from '@/lib/hooks';
import { EASE } from '@/lib/motion';

interface DrawerProps {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  width?: 'md' | 'lg';
}

/** Right slide-over — used for Modify at every gate and for case peeks. */
export function Drawer(props: DrawerProps) {
  return createPortal(<AnimatePresence>{props.open && <DrawerInner {...props} />}</AnimatePresence>, document.body);
}

function DrawerInner({ onClose, title, description, children, footer, width = 'md' }: DrawerProps) {
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useFocusTrap(panel, true);
  useScrollLock(true);
  useEscape(onClose, true);

  return (
    <div className="fixed inset-0 z-drawer">
      <motion.div className="absolute inset-0 bg-overlay" aria-hidden="true" onClick={onClose}
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }} />
      <motion.aside
        ref={panel} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1}
        className={cn('absolute inset-y-0 right-0 flex w-full flex-col bg-surface shadow-lg outline-none',
          width === 'md' ? 'sm:max-w-md' : 'sm:max-w-2xl')}
        initial={{ transform: 'translateX(100%)' }}
        animate={{ transform: 'translateX(0%)' }}
        exit={{ transform: 'translateX(100%)', transition: { duration: 0.18, ease: EASE.in } }}
        transition={{ duration: 0.26, ease: EASE.out }}
      >
        <header className="flex items-start justify-between gap-4 border-b border-border px-5 py-4 sm:px-6">
          <div>
            <h2 id={titleId} className="text-h2 font-semibold">{title}</h2>
            {description && <p className="mt-1 text-small text-fg-subtle">{description}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Close panel"
            className="-mr-2 grid h-11 w-11 shrink-0 place-items-center rounded-input text-fg-subtle hover:bg-surface-2 hover:text-fg">
            <X size={18} />
          </button>
        </header>
        <div className="flex-1 overflow-y-auto px-5 py-5 sm:px-6">{children}</div>
        {footer && <footer className="flex flex-wrap justify-end gap-2 border-t border-border px-5 py-4 sm:px-6">{footer}</footer>}
      </motion.aside>
    </div>
  );
}

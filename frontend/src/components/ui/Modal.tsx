import { useId, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { AnimatePresence, motion } from 'motion/react';
import { X } from 'lucide-react';
import { cn } from '@/lib/cn';
import { useEscape, useFocusTrap, useScrollLock } from '@/lib/hooks';
import { EASE } from '@/lib/motion';

interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  size?: 'sm' | 'md' | 'lg';
  /** Block Esc / backdrop / close button (e.g. while a payment is processing). */
  dismissible?: boolean;
}

const WIDTH = { sm: 'sm:max-w-sm', md: 'sm:max-w-lg', lg: 'sm:max-w-3xl' };

export function Modal(props: ModalProps) {
  return createPortal(<AnimatePresence>{props.open && <ModalInner {...props} />}</AnimatePresence>, document.body);
}

function ModalInner({ onClose, title, description, children, footer, size = 'md', dismissible = true }: ModalProps) {
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const descId = useId();
  useFocusTrap(panel, true);
  useScrollLock(true);
  useEscape(() => dismissible && onClose(), true);

  return (
    <div className="fixed inset-0 z-modal flex items-end justify-center sm:items-center sm:p-6">
      <motion.div
        className="absolute inset-0 bg-overlay backdrop-blur-[4px]"
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
        transition={{ duration: 0.18 }}
        onClick={() => dismissible && onClose()}
        aria-hidden="true"
      />
      <motion.div
        ref={panel}
        role="dialog" aria-modal="true" aria-labelledby={titleId} aria-describedby={description ? descId : undefined}
        tabIndex={-1}
        className={cn(
          'relative flex max-h-[92vh] w-full flex-col bg-surface shadow-lg outline-none',
          'rounded-t-modal sm:rounded-modal', WIDTH[size],
        )}
        initial={{ opacity: 0, transform: 'scale(0.96)' }}
        animate={{ opacity: 1, transform: 'scale(1)' }}
        exit={{ opacity: 0, transform: 'scale(0.98)', transition: { duration: 0.12, ease: EASE.in } }}
        transition={{ duration: 0.18, ease: EASE.out }}
      >
        <div className="mx-auto mt-2 h-1 w-10 rounded-full bg-border-strong sm:hidden" aria-hidden="true" />
        <header className="flex items-start justify-between gap-4 px-5 pb-2 pt-4 sm:px-6 sm:pt-5">
          <div>
            <h2 id={titleId} className="text-h2 font-semibold">{title}</h2>
            {description && <p id={descId} className="mt-1 text-small text-fg-subtle">{description}</p>}
          </div>
          {dismissible && (
            <button type="button" onClick={onClose} aria-label="Close dialog"
              className="-mr-2 grid h-11 w-11 shrink-0 place-items-center rounded-input text-fg-subtle hover:bg-surface-2 hover:text-fg">
              <X size={18} />
            </button>
          )}
        </header>
        <div className="overflow-y-auto px-5 pb-5 sm:px-6">{children}</div>
        {footer && <footer className="flex flex-wrap justify-end gap-2 border-t border-border px-5 py-4 sm:px-6">{footer}</footer>}
      </motion.div>
    </div>
  );
}

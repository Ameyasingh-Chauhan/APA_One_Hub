import { AnimatePresence, motion } from 'motion/react';
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react';
import { cn } from '@/lib/cn';
import { useToasts, type ToastTone } from '@/store/toast';

const ICON: Record<ToastTone, typeof Info> = { success: CheckCircle2, error: XCircle, info: Info, warning: AlertTriangle };
const TONE: Record<ToastTone, string> = { success: 'text-ok', error: 'text-danger', info: 'text-info', warning: 'text-warn' };

/** Bottom-right stack of at most three; slides in from the right with a 6px overshoot. */
export function Toaster() {
  const items = useToasts((s) => s.items);
  const dismiss = useToasts((s) => s.dismiss);
  return (
    <div aria-live="polite" aria-relevant="additions" className="pointer-events-none fixed inset-x-4 bottom-4 z-toast flex flex-col items-end gap-2 sm:inset-x-auto sm:right-6 sm:w-[380px]">
      <AnimatePresence initial={false}>
        {items.map((t) => {
          const Icon = ICON[t.tone];
          return (
            <motion.div
              key={t.id}
              layout
              role={t.tone === 'error' ? 'alert' : 'status'}
              className="pointer-events-auto flex w-full items-start gap-3 rounded-card border border-border bg-surface p-4 shadow-lg"
              initial={{ opacity: 0, x: 40 }}
              animate={{ opacity: 1, x: [40, -6, 0] }}
              exit={{ opacity: 0, x: 24, transition: { duration: 0.15 } }}
              transition={{ duration: 0.32, times: [0, 0.7, 1], ease: 'easeOut' }}
            >
              <Icon size={20} className={cn('mt-0.5 shrink-0', TONE[t.tone])} aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="font-semibold text-fg">{t.title}</p>
                {t.body && <p className="mt-0.5 text-small text-fg-muted">{t.body}</p>}
                {t.action && (
                  <button type="button" onClick={() => { t.action?.onClick(); dismiss(t.id); }}
                    className="mt-2 text-small font-semibold text-primary-text underline-offset-2 hover:underline">
                    {t.action.label}
                  </button>
                )}
              </div>
              <button type="button" onClick={() => dismiss(t.id)} aria-label="Dismiss notification"
                className="-m-2 grid h-9 w-9 shrink-0 place-items-center rounded-input text-fg-subtle hover:bg-surface-2 hover:text-fg">
                <X size={16} />
              </button>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}

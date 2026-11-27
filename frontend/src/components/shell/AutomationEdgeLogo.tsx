import { cn } from '@/lib/cn';

/** AutomationEdge logo that follows the theme.
 *  light → white-background artwork (sits on --surface, which is white in light mode)
 *  dark  → transparent artwork
 *  Both images are in the DOM and swapped with CSS (the `dark:` variant keys off
 *  [data-theme="dark"]), so the right one shows from first paint with no flicker.
 *  `variant="dark"` forces the transparent artwork for always-dark backgrounds. */
export function AutomationEdgeLogo({ className, variant = 'auto' }: { className?: string; variant?: 'auto' | 'dark' }) {
  if (variant === 'dark') {
    return <img src="/automationedge-logo-dark.png" alt="AutomationEdge" className={cn('w-auto select-none', className)} draggable={false} />;
  }
  return (
    <span className="inline-flex">
      <img src="/automationedge-logo-light.png" alt="AutomationEdge" className={cn('w-auto select-none dark:hidden', className)} draggable={false} />
      <img src="/automationedge-logo-dark.png" alt="AutomationEdge" className={cn('hidden w-auto select-none dark:block', className)} draggable={false} />
    </span>
  );
}

export function AutomationEdgeMark({ className }: { className?: string }) {
  return <img src="/automationedge-mark.png" alt="AutomationEdge" className={cn('w-auto select-none', className)} draggable={false} />;
}

import { cn } from '@/lib/cn';

/** "ACMA Insurance" wordmark with the "One Hub · Intermediary Portal" caption (no icon mark). */
export function Logo({ compact = false, className }: { compact?: boolean; className?: string }) {
  return (
    <span className={cn('inline-flex flex-col leading-tight', className)}>
      <span className="text-h3 font-bold tracking-tight text-fg">
        ACMA <span className="text-primary">Insurance</span>
      </span>
      {!compact && <span className="text-caption text-fg-subtle">One Hub · Intermediary Portal</span>}
    </span>
  );
}

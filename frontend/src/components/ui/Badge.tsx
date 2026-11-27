import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';
import { statusLabel, statusToTone, TONE_CLASSES, type Tone } from '@/lib/status';

export function Badge({ tone = 'neutral', children, dot = false, className }: {
  tone?: Tone;
  children: ReactNode;
  dot?: boolean;
  className?: string;
}) {
  const t = TONE_CLASSES[tone];
  return (
    <span className={cn('inline-flex h-6 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 text-caption font-semibold', t.pill, className)}>
      {dot && <span aria-hidden="true" className={cn('h-1.5 w-1.5 rounded-full', t.dot)} />}
      {children}
    </span>
  );
}

/** A status always renders with the same colour and label everywhere — and always with text,
 *  never colour alone. Pass `label` to override the wording (e.g. customer-facing copy). */
export function StatusPill({ status, label, className }: { status: string | null | undefined; label?: string; className?: string }) {
  return (
    <Badge tone={statusToTone(status)} dot className={className}>
      {label ?? statusLabel(status)}
    </Badge>
  );
}

/** Orange count pill for menu items; fixed min-width so counts never shift the layout. */
export function CountBadge({ count, className, label }: { count: number | undefined; className?: string; label?: string }) {
  if (!count) return null;
  return (
    <span
      aria-label={label ?? `${count} items`}
      className={cn(
        'inline-flex h-5 min-w-[22px] items-center justify-center rounded-full bg-primary-solid px-1.5 text-caption font-semibold tabular text-primary-solid-fg',
        className,
      )}
    >
      {count > 99 ? '99+' : count}
    </span>
  );
}

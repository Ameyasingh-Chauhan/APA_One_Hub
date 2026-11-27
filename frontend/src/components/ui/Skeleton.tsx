import { cn } from '@/lib/cn';

/** Shimmer placeholder. The shine is a transformed overlay (no width/background animation). */
export function Skeleton({ className }: { className?: string }) {
  return (
    <span aria-hidden="true" className={cn('relative block overflow-hidden rounded-md bg-skeleton', className)}>
      <span className="absolute inset-0 -translate-x-full animate-shimmer bg-gradient-to-r from-transparent via-skeleton-shine to-transparent opacity-70" />
    </span>
  );
}

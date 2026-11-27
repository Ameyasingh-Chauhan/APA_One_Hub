import { formatClock } from '@/lib/format';
import { useNow } from '@/lib/hooks';

/** "Thu, 13 Nov 2026 · 14:32" — ticks every second, seconds hidden; hidden below lg. */
export function LiveClock() {
  const now = useNow(1000);
  return (
    <time dateTime={now.toISOString()} className="hidden whitespace-nowrap text-small tabular text-fg-subtle lg:block">
      {formatClock(now)}
    </time>
  );
}

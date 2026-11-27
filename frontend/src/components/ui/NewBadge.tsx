import { Badge } from './Badge';

/** How long something counts as new: anything that arrived or changed in the last day. */
export const NEW_WINDOW_HOURS = 24;

export function isRecent(at: string | null | undefined, hours = NEW_WINDOW_HOURS): boolean {
  if (!at) return false;
  const t = Date.parse(at);
  return Number.isFinite(t) && Date.now() - t < hours * 3_600_000 && t <= Date.now() + 60_000;
}

/** A small "New" marker for list rows that arrived or changed recently, so fresh work is visible without the bell. */
export function NewBadge({ at, label = 'New' }: { at: string | null | undefined; label?: string }) {
  if (!isRecent(at)) return null;
  return <Badge tone="info" dot>{label}</Badge>;
}

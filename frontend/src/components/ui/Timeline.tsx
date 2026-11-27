import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';
import { formatDateTime, formatRelative } from '@/lib/format';
import { TONE_CLASSES, type Tone } from '@/lib/status';

export interface TimelineItem {
  id: string;
  at: string;
  title: ReactNode;
  meta?: ReactNode;
  tone?: Tone;
  icon?: ReactNode;
}

/** Vertical activity list for case activity and audit. */
export function Timeline({ items, relative = false, className }: { items: TimelineItem[]; relative?: boolean; className?: string }) {
  return (
    <ol className={cn('relative', className)}>
      {items.map((it, i) => {
        const t = TONE_CLASSES[it.tone ?? 'neutral'];
        return (
          <li key={it.id} className="relative flex gap-3 pb-5 last:pb-0">
            {i < items.length - 1 && <span aria-hidden="true" className="absolute left-[11px] top-6 h-[calc(100%-16px)] w-px bg-border" />}
            <span className={cn('relative z-[1] mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full', it.icon ? t.pill : 'bg-surface')}>
              {it.icon ?? <span className={cn('h-2.5 w-2.5 rounded-full ring-4 ring-surface', t.dot)} />}
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-body text-fg">{it.title}</p>
              <p className="mt-0.5 text-caption text-fg-subtle">
                <time dateTime={it.at} title={formatDateTime(it.at)}>{relative ? formatRelative(it.at) : formatDateTime(it.at)}</time>
                {it.meta && <> · {it.meta}</>}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

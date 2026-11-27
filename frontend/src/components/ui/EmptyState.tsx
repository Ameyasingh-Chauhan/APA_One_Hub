import type { ReactNode } from 'react';
import { Inbox } from 'lucide-react';
import { cn } from '@/lib/cn';

export function EmptyState({ icon, title, body, action, className }: {
  icon?: ReactNode;
  title: string;
  body?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn('flex flex-col items-center px-6 py-10 text-center', className)}>
      <span className="grid h-12 w-12 place-items-center rounded-full bg-surface-2 text-fg-subtle" aria-hidden="true">
        {icon ?? <Inbox size={22} />}
      </span>
      <p className="mt-4 text-h3 font-semibold text-fg">{title}</p>
      {body && <p className="mt-1 max-w-sm text-small text-fg-subtle">{body}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

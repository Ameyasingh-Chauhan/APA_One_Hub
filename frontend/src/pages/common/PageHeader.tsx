import type { ReactNode } from 'react';

/** Page title (h1 semibold) with the subtitle in --fg-subtle beside/below it (docs/02 §2). */
export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div data-enter className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-h1 font-semibold text-fg">{title}</h1>
        {subtitle && <p className="mt-1 text-fg-subtle">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

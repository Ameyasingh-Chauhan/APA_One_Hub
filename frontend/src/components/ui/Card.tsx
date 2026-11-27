import type { HTMLAttributes, ReactNode } from 'react';
import { cn } from '@/lib/cn';

interface CardProps extends Omit<HTMLAttributes<HTMLElement>, 'title'> {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  footer?: ReactNode;
  /** false for edge-to-edge content such as tables. */
  padded?: boolean;
  as?: 'section' | 'div' | 'article';
}

export function Card({ title, subtitle, actions, footer, padded = true, as: Tag = 'section', className, children, ...rest }: CardProps) {
  const hasHeader = title || subtitle || actions;
  return (
    <Tag className={cn('min-w-0 rounded-card border border-border bg-surface shadow-sm', className)} {...rest}>
      {hasHeader && (
        <header className={cn('flex flex-wrap items-start justify-between gap-3', padded ? 'px-5 pt-5 sm:px-6' : 'border-b border-border px-5 py-4 sm:px-6')}>
          <div className="min-w-0">
            {title && <h2 className="text-h3 font-semibold text-fg">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-small text-fg-subtle">{subtitle}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn(padded && 'p-5 sm:p-6', padded && hasHeader && 'pt-4 sm:pt-4')}>{children}</div>
      {footer && <footer className="border-t border-border px-5 py-3 text-small text-fg-subtle sm:px-6">{footer}</footer>}
    </Tag>
  );
}

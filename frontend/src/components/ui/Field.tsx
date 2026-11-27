import { forwardRef, useId, type InputHTMLAttributes, type ReactNode } from 'react';
import { cn } from '@/lib/cn';

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hint?: ReactNode;
  error?: string | null;
  leftIcon?: ReactNode;
  rightSlot?: ReactNode;
}

/** Labelled input with helper text and an error placed next to the field. */
export const Field = forwardRef<HTMLInputElement, FieldProps>(function Field(
  { label, hint, error, leftIcon, rightSlot, className, id, ...rest },
  ref,
) {
  const autoId = useId();
  const inputId = id ?? autoId;
  const describedBy = [hint ? `${inputId}-hint` : null, error ? `${inputId}-err` : null].filter(Boolean).join(' ') || undefined;
  return (
    <div className={className}>
      <label htmlFor={inputId} className="mb-1.5 block text-small font-medium text-fg">{label}</label>
      <div className="relative">
        {leftIcon && <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-fg-subtle" aria-hidden="true">{leftIcon}</span>}
        <input
          ref={ref} id={inputId} aria-invalid={error ? true : undefined} aria-describedby={describedBy}
          className={cn(
            'h-11 w-full rounded-input border bg-surface px-3 text-body text-fg placeholder:text-fg-subtle',
            'transition-[border-color,box-shadow] duration-150 focus:outline-none focus:ring-[3px] focus:ring-[color-mix(in_srgb,var(--ring)_30%,transparent)]',
            error ? 'border-danger' : 'border-border-strong focus:border-ring',
            leftIcon && 'pl-10', rightSlot && 'pr-12',
          )}
          {...rest}
        />
        {rightSlot && <span className="absolute right-1 top-1/2 -translate-y-1/2">{rightSlot}</span>}
      </div>
      {hint && !error && <p id={`${inputId}-hint`} className="mt-1.5 text-caption text-fg-subtle">{hint}</p>}
      {error && <p id={`${inputId}-err`} role="alert" className="mt-1.5 text-caption font-medium text-danger">{error}</p>}
    </div>
  );
});

export function Switch({ checked, onChange, label, hideLabel = false }: { checked: boolean; onChange: (v: boolean) => void; label: string; hideLabel?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)}
      className="inline-flex min-h-[44px] items-center gap-3 text-body text-fg">
      <span className={cn('relative h-6 w-11 rounded-full transition-colors duration-200', checked ? 'bg-primary-solid' : 'bg-surface-3')}>
        <span className="absolute left-0.5 top-0.5 h-5 w-5 rounded-full bg-surface shadow-sm transition-transform duration-200 ease-out"
          style={{ transform: `translateX(${checked ? 20 : 0}px)` }} />
      </span>
      {hideLabel ? <span className="sr-only">{label}</span> : label}
    </button>
  );
}

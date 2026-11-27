import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { cn } from '@/lib/cn';
import { Spinner } from './Spinner';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'success' | 'outline';
export type ButtonSize = 'sm' | 'md' | 'lg';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
  fullWidth?: boolean;
}

const VARIANTS: Record<ButtonVariant, string> = {
  primary: 'bg-primary-solid text-primary-solid-fg hover:bg-primary-solid-hover shadow-sm',
  secondary: 'bg-surface-2 text-fg hover:bg-surface-3',
  ghost: 'bg-transparent text-fg-muted hover:bg-surface-2 hover:text-fg',
  // Reject is outline red — never the visually dominant control (docs/07 §1).
  danger: 'bg-surface text-danger border border-danger hover:bg-danger-soft',
  success: 'bg-ok text-surface hover:brightness-95 shadow-sm',
  // Modify: white / outline, neutral.
  outline: 'bg-surface text-fg border border-border-strong hover:bg-surface-2',
};

// sm keeps a 36px visual height but a 44px hit area via the ::after overlay.
const SIZES: Record<ButtonSize, string> = {
  sm: 'h-9 px-3 text-small gap-1.5 after:absolute after:-inset-y-1 after:inset-x-0',
  md: 'h-10 px-4 text-body gap-2',
  lg: 'h-12 px-5 text-h3 gap-2',
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'primary', size = 'md', loading = false, leftIcon, rightIcon, fullWidth, className, children, disabled, type, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type ?? 'button'}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(
        'relative inline-flex select-none items-center justify-center whitespace-nowrap rounded-input font-semibold',
        'transition-[background-color,color,border-color,filter,transform] duration-150 ease-out active:scale-[0.98]',
        'disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100',
        VARIANTS[variant],
        SIZES[size],
        fullWidth && 'w-full',
        className,
      )}
      {...rest}
    >
      {loading ? <Spinner size={size === 'lg' ? 18 : 16} /> : leftIcon}
      {children}
      {!loading && rightIcon}
    </button>
  );
});

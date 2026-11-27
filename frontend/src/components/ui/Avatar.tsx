import { cn } from '@/lib/cn';

const TONES = {
  primary: 'bg-primary-soft text-primary-text ring-1 ring-apa-200',
  blue: 'bg-info-soft text-info ring-1 ring-blue-300',
  violet: 'bg-[#ede9fe] text-[#6d28d9] ring-1 ring-[#c4b5fd]',
} as const;

export function Avatar({ initials, size = 36, tone = 'primary', className, label }: {
  initials: string;
  size?: number;
  tone?: 'primary' | 'blue' | 'violet';
  className?: string;
  label?: string;
}) {
  return (
    <span role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true}
      className={cn('inline-grid shrink-0 place-items-center rounded-full font-semibold tracking-wide',
        TONES[tone], className)}
      style={{ width: size, height: size, fontSize: Math.max(11, Math.round(size * 0.38)) }}>
      {initials}
    </span>
  );
}

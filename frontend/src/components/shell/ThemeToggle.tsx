import { useEffect, useRef } from 'react';
import { Moon, Sun } from 'lucide-react';
import { cn } from '@/lib/cn';
import { animate, D, E } from '@/lib/motion';
import { useTheme } from '@/theme/ThemeProvider';

/** One click flips light ⇄ dark — no menu. The icon rotates 180° and crossfades (anime.js);
 *  the page colours fade over 320 ms and theme-aware logos swap with it. */
export function ThemeToggle({ className }: { className?: string }) {
  const { resolved, toggle } = useTheme();
  const icon = useRef<HTMLSpanElement>(null);
  const first = useRef(true);

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    animate({ targets: icon.current, rotate: [-180, 0], opacity: [0, 1], scale: [0.7, 1], duration: D.slow, easing: E.out });
  }, [resolved]);

  const next = resolved === 'dark' ? 'light' : 'dark';
  return (
    <button type="button" onClick={toggle} aria-label={`Switch to ${next} theme`} title={`Switch to ${next} theme`}
      className={cn('grid h-10 w-10 place-items-center rounded-input text-fg-muted hover:bg-surface-2 hover:text-fg', className)}>
      <span ref={icon} className="inline-flex">{resolved === 'dark' ? <Moon size={18} /> : <Sun size={18} />}</span>
    </button>
  );
}

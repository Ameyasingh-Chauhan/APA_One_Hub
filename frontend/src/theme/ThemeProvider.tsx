import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { prefersReducedMotion } from '@/lib/motion';

export type ThemePref = 'light' | 'dark' | 'system';
export type ResolvedTheme = 'light' | 'dark';

interface ThemeCtx {
  pref: ThemePref;
  resolved: ResolvedTheme;
  setPref: (p: ThemePref) => void;
  /** Flip light ⇄ dark (stores an explicit choice). */
  toggle: () => void;
}

const Ctx = createContext<ThemeCtx | null>(null);
const KEY = 'apa.theme';
const media = () => window.matchMedia('(prefers-color-scheme: dark)');

function readPref(): ThemePref {
  try {
    const v = localStorage.getItem(KEY);
    return v === 'light' || v === 'dark' ? v : 'system';
  } catch {
    return 'system';
  }
}

const resolve = (p: ThemePref): ResolvedTheme => (p === 'system' ? (media().matches ? 'dark' : 'light') : p);

/** Applies data-theme to <html>. The pre-paint script in index.html already set it before
 *  first paint; this keeps it in sync and animates subsequent switches (320 ms colour fade). */
function apply(theme: ResolvedTheme, animate: boolean) {
  const root = document.documentElement;
  if (root.getAttribute('data-theme') === theme) return;
  if (animate && !prefersReducedMotion()) {
    root.classList.add('theme-transition');
    window.setTimeout(() => root.classList.remove('theme-transition'), 320);
  }
  root.setAttribute('data-theme', theme);
  root.style.colorScheme = theme;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [pref, setPrefState] = useState<ThemePref>(readPref);
  const [resolved, setResolved] = useState<ResolvedTheme>(() => resolve(readPref()));

  const setPref = useCallback((p: ThemePref) => {
    try {
      localStorage.setItem(KEY, p);
    } catch {
      /* ignore */
    }
    setPrefState(p);
    const r = resolve(p);
    setResolved(r);
    apply(r, true);
  }, []);

  const toggle = useCallback(() => setPref(resolve(pref) === 'dark' ? 'light' : 'dark'), [pref, setPref]);

  useEffect(() => {
    apply(resolved, false);
    if (pref !== 'system') return;
    const mq = media();
    const onChange = () => {
      const r: ResolvedTheme = mq.matches ? 'dark' : 'light';
      setResolved(r);
      apply(r, true);
    };
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, [pref, resolved]);

  const value = useMemo(() => ({ pref, resolved, setPref, toggle }), [pref, resolved, setPref, toggle]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useTheme(): ThemeCtx {
  const v = useContext(Ctx);
  if (!v) throw new Error('useTheme must be used inside <ThemeProvider>');
  return v;
}

/** Read computed custom properties so charts re-theme with the app (docs/02 §1). */
export function useChartTheme() {
  const { resolved } = useTheme();
  return useMemo(() => {
    const css = getComputedStyle(document.documentElement);
    const get = (n: string) => css.getPropertyValue(`--${n}`).trim();
    return {
      theme: resolved,
      primary: get('primary'),
      blue: get('blue-500'),
      ok: get('ok'),
      danger: get('danger'),
      warn: get('warn'),
      info: get('info'),
      grid: get('border'),
      axis: get('fg-subtle'),
      fg: get('fg'),
      surface: get('surface'),
      muted: get('fg-muted'),
      /** categorical slots in their fixed, validated order: assign by entity, never by rank */
      series: [1, 2, 3, 4, 5, 6].map((i) => get(`series-${i}`)),
      /** one-hue ordinal ramp, the step nearest the surface first */
      seq: [1, 2, 3, 4, 5, 6].map((i) => get(`seq-${i}`)),
      chartGrid: get('chart-grid'),
      chartAxis: get('chart-axis'),
      status: { good: get('status-good'), warning: get('status-warning'), serious: get('status-serious'), critical: get('status-critical') },
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resolved]);
}

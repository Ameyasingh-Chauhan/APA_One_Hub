import type { Config } from 'tailwindcss';

/** Every colour reads a CSS custom property from src/theme/tokens.css, so both themes
 *  work with no conditional classes in components. No hex values here. */
const v = (name: string) => `var(--${name})`;

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        bg: v('bg'),
        surface: { DEFAULT: v('surface'), 2: v('surface-2'), 3: v('surface-3') },
        border: { DEFAULT: v('border'), strong: v('border-strong') },
        fg: { DEFAULT: v('fg'), muted: v('fg-muted'), subtle: v('fg-subtle') },
        primary: {
          DEFAULT: v('primary'), fg: v('primary-fg'), soft: v('primary-soft'),
          solid: v('primary-solid'), 'solid-hover': v('primary-solid-hover'), 'solid-fg': v('primary-solid-fg'),
          text: v('primary-text'),
        },
        menu: {
          bg: v('menu-bg'), fg: v('menu-fg'), active: v('menu-active'), hover: v('menu-hover'),
          'active-bg': v('menu-active-bg'), muted: v('menu-muted'), divider: v('menu-divider'),
        },
        ok: { DEFAULT: v('ok'), soft: v('ok-soft') },
        danger: { DEFAULT: v('danger'), soft: v('danger-soft') },
        warn: { DEFAULT: v('warn'), soft: v('warn-soft') },
        info: { DEFAULT: v('info'), soft: v('info-soft') },
        neutral: { soft: v('neutral-soft') },
        overlay: v('overlay'),
        skeleton: { DEFAULT: v('skeleton'), shine: v('skeleton-shine') },
        brand: { panel: v('brand-panel'), 'panel-2': v('brand-panel-2'), fg: v('brand-panel-fg'), muted: v('brand-panel-muted') },
        ring: v('ring'),
        apa: {
          50: v('apa-50'), 100: v('apa-100'), 200: v('apa-200'), 300: v('apa-300'), 400: v('apa-400'),
          500: v('apa-500'), 600: v('apa-600'), 700: v('apa-700'), 800: v('apa-800'), 900: v('apa-900'),
        },
        blue: { 50: v('blue-50'), 100: v('blue-100'), 300: v('blue-300'), 500: v('blue-500'),
                600: v('blue-600'), 800: v('blue-800'), 900: v('blue-900') },
      },
      fontFamily: {
        sans: ['Inter', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'Consolas', 'monospace'],
      },
      fontSize: {
        display: ['32px', '40px'], h1: ['24px', '32px'], h2: ['20px', '28px'], h3: ['16px', '24px'],
        body: ['14px', '20px'], small: ['13px', '18px'], caption: ['12px', '16px'],
        overline: ['11px', { lineHeight: '16px', letterSpacing: '.06em' }],
      },
      borderRadius: { input: '8px', card: '12px', modal: '16px' },
      boxShadow: { sm: v('shadow-sm'), md: v('shadow-md'), lg: v('shadow-lg') },
      maxWidth: { content: '1440px' },
      // One z-index scale for the whole app — never arbitrary values.
      zIndex: { header: '30', menu: '40', drawer: '50', modal: '60', palette: '65', toast: '70', tooltip: '80' },
      spacing: { header: '64px', menu: '248px', rail: '72px' },
      keyframes: {
        shimmer: { '0%': { transform: 'translateX(-100%)' }, '100%': { transform: 'translateX(100%)' } },
        'spin-ring': { to: { transform: 'rotate(360deg)' } },
        travel: { from: { transform: 'translateX(-100%)' }, to: { transform: 'translateX(0)' } },
        indeterminate: { '0%': { transform: 'translateX(-100%)' }, '100%': { transform: 'translateX(300%)' } },
      },
      animation: {
        shimmer: 'shimmer 1.4s ease-in-out infinite',
        'spin-ring': 'spin-ring 1.1s linear infinite',
        travel: 'travel 1.1s linear infinite',
        indeterminate: 'indeterminate 1.4s ease-in-out infinite',
      },
    },
  },
  plugins: [],
} satisfies Config;

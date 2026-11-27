import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { ArrowRight, Eye, EyeOff, FileSearch, HandCoins, Lock, ShieldCheck, UserRound } from 'lucide-react';
import { AutomationEdgeLogo } from '@/components/shell/AutomationEdgeLogo';
import { ThemeToggle } from '@/components/shell/ThemeToggle';
import { Avatar, Button, Field, Skeleton, Spinner } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { useEntrance } from '@/lib/hooks';
import { shake } from '@/lib/motion';
import type { DemoTile } from '@/lib/types';
import { homePathFor, useAuth } from '@/store/auth';

const TILE_TONE = { primary: 'primary', blue: 'blue', info: 'blue', violet: 'violet' } as const;

const POINTS = [
  { Icon: FileSearch, title: 'Reads the documents for you', body: 'RCs, Aadhaar and PAN cards, licences and handwritten proposal forms are extracted by Google Gemini, with a confidence score on every field.' },
  { Icon: ShieldCheck, title: 'A person approves every step', body: 'Eight human-in-the-loop gates, from intake to claim settlement. Nothing moves without a decision.' },
  { Icon: HandCoins, title: 'Money moves the Indian way', body: 'The customer pays APA directly through its payment link, APA decides and pays the broker’s payout, and reconciliation shows it matched.' },
];

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, status, login } = useAuth();
  const [tiles, setTiles] = useState<DemoTile[] | null>(null);
  const [tilesError, setTilesError] = useState<string | null>(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [busy, setBusy] = useState<string | null>(null); // 'form' | tile username
  const [error, setError] = useState<string | null>(null);
  const card = useRef<HTMLDivElement>(null);
  const page = useEntrance<HTMLDivElement>();
  const expired = (location.state as { expired?: boolean } | null)?.expired;

  const loadTiles = useCallback(async () => {
    setTilesError(null);
    try {
      setTiles(await api.get<DemoTile[]>('/auth/demo-users'));
    } catch (e) {
      setTilesError(e instanceof ApiError ? e.message : 'Could not load the demo accounts.');
    }
  }, []);

  useEffect(() => {
    void loadTiles();
  }, [loadTiles]);

  if (status === 'ready' && user) return <Navigate to={homePathFor(user)} replace />;

  const signIn = async (u: string, p: string, source: string) => {
    setBusy(source);
    setError(null);
    try {
      const signed = await login(u, p);
      const from = (location.state as { from?: string } | null)?.from;
      navigate(from && from.startsWith(homePathFor(signed)) ? from : homePathFor(signed), { replace: true });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Sign-in failed. Please try again.');
      shake(card.current);
      setBusy(null);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) {
      setError('Enter a username and password, or use one of the demo tiles above.');
      shake(card.current);
      return;
    }
    void signIn(username.trim(), password, 'form');
  };

  /** One click: fill both fields so the audience sees what happened, then sign in. */
  const pickTile = (t: DemoTile) => {
    if (busy) return;
    setUsername(t.username);
    setPassword(t.password);
    void signIn(t.username, t.password, t.username);
  };

  return (
    <div ref={page} className="flex h-[100dvh] flex-col overflow-hidden bg-bg lg:flex-row">
      {/* Brand panel */}
      <section aria-label="About ACMA One Hub"
        className="relative hidden overflow-hidden bg-gradient-to-br from-brand-panel to-brand-panel-2 px-10 py-10 text-brand-fg lg:flex lg:w-[46%] lg:flex-col xl:px-14">
        <BrandPattern />
        <div className="relative">
          <AutomationEdgeLogo variant="dark" className="h-7" />
        </div>

        <div className="relative my-auto max-w-lg py-8">
          <p data-enter className="text-overline font-semibold uppercase text-brand-muted">Insurance</p>
          <h1 data-enter className="mt-3 text-[30px] font-semibold leading-[38px] tracking-tight xl:text-[34px] xl:leading-[42px]">
            Insurance, end to end, from proposal to policy to payment.
          </h1>
          <p data-enter className="mt-4 text-body text-brand-muted">
            One portal for the customer, the broker, the underwriter and the administrator, with AI doing the reading and people making the decisions.
          </p>
          <ul className="mt-8 space-y-5">
            {POINTS.map(({ Icon, title, body }) => (
              <li data-enter key={title} className="flex gap-4">
                <span className="grid h-10 w-10 shrink-0 place-items-center rounded-input bg-[color-mix(in_srgb,var(--primary)_22%,transparent)] text-primary">
                  <Icon size={20} aria-hidden="true" />
                </span>
                <span>
                  <span className="block font-semibold">{title}</span>
                  <span className="mt-0.5 block text-small text-brand-muted">{body}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>

      </section>

      {/* Sign-in */}
      <section className="relative flex min-h-0 flex-1 flex-col">
        <ThemeToggle className="absolute right-3 top-3 z-[1]" />
        <div className="flex min-h-0 flex-1 items-center justify-center px-4 sm:px-6">
          <div ref={card} className="w-full max-w-[440px]">
            <div data-enter>
              <h2 className="text-h1 font-semibold">Sign in</h2>
              <p className="mt-1 text-fg-subtle">Choose a demo persona: one click signs you in.</p>
            </div>

            {expired && (
              <p data-enter role="status" className="mt-4 rounded-input border border-warn bg-warn-soft px-3 py-2 text-small text-warn">
                Your session ended. Please sign in again.
              </p>
            )}

            <div data-enter className="mt-4 grid gap-2.5">
              {!tiles && !tilesError && [0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-[84px] rounded-card" />)}
              {tilesError && (
                <div role="alert" className="rounded-card border border-danger bg-danger-soft p-4 text-small text-danger">
                  <p className="font-semibold">Couldn't reach the server</p>
                  <p className="mt-0.5">{tilesError}</p>
                  <Button variant="outline" size="sm" className="mt-3" onClick={() => void loadTiles()}>Retry</Button>
                </div>
              )}
              {tiles?.map((t) => {
                const loading = busy === t.username;
                return (
                  <button key={t.username} type="button" onClick={() => pickTile(t)} disabled={!!busy}
                    aria-label={`Sign in as ${t.displayName}, ${t.roleLabel}`}
                    className={cn('group flex w-full items-center gap-3.5 rounded-card border bg-surface px-4 py-3 text-left shadow-sm',
                      'transition-[border-color,box-shadow,transform] duration-150 ease-out hover:-translate-y-px hover:shadow-md active:translate-y-0',
                      'disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:translate-y-0',
                      t.accent === 'primary' ? 'border-border hover:border-primary' : t.accent === 'violet' ? 'border-border hover:border-[#8b5cf6]' : 'border-border hover:border-info',
                      loading && (t.accent === 'primary' ? 'border-primary' : t.accent === 'violet' ? 'border-[#8b5cf6]' : 'border-info'))}>
                    <Avatar initials={t.initials} size={44} tone={TILE_TONE[t.accent]} />
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-fg">{t.displayName}</span>
                        <span className={cn('rounded-full px-2 py-0.5 text-caption font-semibold',
                          t.accent === 'primary' ? 'bg-primary-soft text-primary-text' : t.accent === 'violet' ? 'bg-[#ede9fe] text-[#6d28d9]' : 'bg-info-soft text-info')}>{t.roleLabel}</span>
                      </span>
                      <span className="mt-1 block text-small text-fg-subtle">{t.description}</span>
                    </span>
                    {loading ? <Spinner size={18} className="text-fg-subtle" label="Signing in" />
                      : <ArrowRight size={18} aria-hidden="true" className="shrink-0 text-fg-subtle transition-transform duration-150 group-hover:translate-x-0.5" />}
                  </button>
                );
              })}
            </div>

            <div data-enter className="my-4 flex items-center gap-3 text-caption text-fg-subtle">
              <span className="h-px flex-1 bg-border" />or sign in manually<span className="h-px flex-1 bg-border" />
            </div>

            <form data-enter onSubmit={onSubmit} noValidate className="space-y-3">
              <Field label="Username" name="username" autoComplete="username" value={username}
                onChange={(e) => setUsername(e.target.value)} leftIcon={<UserRound size={16} />} placeholder="e.g. Piraji" />
              <Field label="Password" name="password" type={showPw ? 'text' : 'password'} autoComplete="current-password"
                value={password} onChange={(e) => setPassword(e.target.value)} leftIcon={<Lock size={16} />}
                rightSlot={
                  <button type="button" onClick={() => setShowPw((s) => !s)} aria-label={showPw ? 'Hide password' : 'Show password'}
                    className="grid h-9 w-9 place-items-center rounded-md text-fg-subtle hover:bg-surface-2 hover:text-fg">
                    {showPw ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                } />
              {error && <p role="alert" className="rounded-input border border-danger bg-danger-soft px-3 py-2 text-small text-danger">{error}</p>}
              <Button type="submit" fullWidth size="lg" loading={busy === 'form'} disabled={!!busy && busy !== 'form'}>Sign in</Button>
            </form>

            <p data-enter className="mt-4 text-center text-caption text-fg-subtle">
              Demonstration build: all names, vehicles and figures are fictitious.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}

/** Quiet geometric texture for the brand panel: static, decorative only. */
function BrandPattern() {
  return (
    <svg aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.07]">
      <defs>
        <pattern id="apa-grid" width="32" height="32" patternUnits="userSpaceOnUse">
          <path d="M32 0H0V32" fill="none" stroke="currentColor" strokeWidth="1" />
        </pattern>
      </defs>
      <rect width="100%" height="100%" fill="url(#apa-grid)" />
    </svg>
  );
}

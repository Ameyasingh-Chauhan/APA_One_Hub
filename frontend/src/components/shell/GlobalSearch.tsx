import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowRight, Clock, CornerDownLeft, FilePlus2, FileText, Search, ShieldCheck, Wallet, Wrench, Users, Folder } from 'lucide-react';
import { Spinner, StatusPill } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { useEscape, useFocusTrap, useScrollLock } from '@/lib/hooks';
import { EASE } from '@/lib/motion';
import type { SearchItem, SearchResult, SearchType } from '@/lib/types';
import { usePersona } from '@/store/auth';
import { useUi } from '@/store/ui';

const RECENT_KEY = 'apa.recentSearches';
const TYPE_META: Record<SearchType, { label: string; Icon: typeof FileText }> = {
  cases: { label: 'Cases', Icon: FileText },
  policies: { label: 'Policies', Icon: ShieldCheck },
  claims: { label: 'Claims', Icon: Wrench },
  payments: { label: 'Payments', Icon: Wallet },
  documents: { label: 'Documents', Icon: Folder },
  people: { label: 'People', Icon: Users },
};

function readRecent(): string[] {
  try {
    return JSON.parse(localStorage.getItem(RECENT_KEY) ?? '[]') as string[];
  } catch {
    return [];
  }
}

function saveRecent(q: string) {
  try {
    const next = [q, ...readRecent().filter((x) => x !== q)].slice(0, 6);
    localStorage.setItem(RECENT_KEY, JSON.stringify(next));
  } catch {
    /* ignore */
  }
}

/** The header's search trigger (looks like an input; opens the palette). */
export function SearchTrigger() {
  const setPalette = useUi((s) => s.setPalette);
  const isCustomer = usePersona() === 'customer';
  const isMac = typeof navigator !== 'undefined' && /Mac/i.test(navigator.platform);
  return (
    <button type="button" onClick={() => setPalette(true)}
      className="flex h-10 w-full max-w-[520px] items-center gap-2.5 rounded-input border border-border bg-surface-2 px-3 text-left text-body text-fg-subtle transition-colors hover:border-border-strong">
      <Search size={16} aria-hidden="true" />
      <span className="flex-1 truncate">
        <span className="hidden sm:inline">{isCustomer ? 'Search your policies, applications, payments…' : 'Search reference, name, reg. no…'}</span>
        <span className="sm:hidden">Search</span>
      </span>
      <kbd className="hidden rounded border border-border bg-surface px-1.5 py-0.5 font-sans text-caption text-fg-subtle sm:inline">
        {isMac ? '⌘' : 'Ctrl'} K
      </kbd>
    </button>
  );
}

/** Command palette — ⌘K / Ctrl+K anywhere. Searches everything, scoped server-side. */
export function GlobalSearch() {
  const open = useUi((s) => s.paletteOpen);
  const setPalette = useUi((s) => s.setPalette);

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPalette(!useUi.getState().paletteOpen);
      }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [setPalette]);

  return createPortal(<AnimatePresence>{open && <Palette onClose={() => setPalette(false)} />}</AnimatePresence>, document.body);
}

function Palette({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const persona = usePersona();
  const isCustomer = usePersona() === 'customer';
  const panel = useRef<HTMLDivElement>(null);
  const [q, setQ] = useState('');
  const [filter, setFilter] = useState<SearchType | 'all'>('all');
  const [res, setRes] = useState<SearchResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const recent = useMemo(readRecent, []);
  useFocusTrap(panel, true);
  useScrollLock(true);
  useEscape(onClose, true);

  const run = useCallback(async (query: string, f: SearchType | 'all') => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ q: query });
      if (f !== 'all') params.set('types', f);
      setRes(await api.get<SearchResult>(`/search?${params.toString()}`));
      setActive(0);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Search failed.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (q.trim().length < 2) {
      setRes(null);
      return;
    }
    const id = window.setTimeout(() => void run(q.trim(), filter), 250);
    return () => window.clearTimeout(id);
  }, [q, filter, run]);

  const flat: SearchItem[] = useMemo(() => res?.groups.flatMap((g) => g.items) ?? [], [res]);

  const go = (item: SearchItem) => {
    saveRecent(q.trim());
    onClose();
    navigate(item.href);
  };

  const quick = persona === 'underwriter'
    ? [{ label: 'Underwriting workbench', href: '/underwriter/underwriting', Icon: ShieldCheck }, { label: 'Claims to approve', href: '/underwriter/claims', Icon: Wrench }, { label: 'Premiums and payouts', href: '/underwriter/settlements', Icon: Wallet }]
    : isCustomer
    ? [{ label: 'Buy or renew insurance', href: '/customer/buy', Icon: FilePlus2 }, { label: 'File a claim', href: '/customer/claims', Icon: Wrench }, { label: 'Pay a premium', href: '/customer/payments', Icon: Wallet }]
    : [{ label: 'New submission', href: '/broker/new-submission', Icon: FilePlus2 }, { label: 'Intimate a claim', href: '/broker/claims', Icon: Wrench }, { label: 'Pay a debit note', href: '/broker/payments', Icon: Wallet }, { label: 'Renewals due', href: '/broker/policies', Icon: ShieldCheck }];

  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, flat.length - 1)); }
    if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
    if (e.key === 'Enter' && flat[active]) { e.preventDefault(); go(flat[active] as SearchItem); }
  };

  useEffect(() => {
    panel.current?.querySelector(`[data-idx="${active}"]`)?.scrollIntoView({ block: 'nearest' });
  }, [active]);

  const chips: (SearchType | 'all')[] = ['all', 'cases', 'policies', 'claims', 'payments', 'documents', ...(isCustomer ? [] : ['people' as const])];
  let idx = -1;

  return (
    <div className="fixed inset-0 z-palette flex items-start justify-center px-4 pt-[10vh]">
      <motion.div className="absolute inset-0 bg-overlay backdrop-blur-[4px]" aria-hidden="true" onClick={onClose}
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }} />
      <motion.div ref={panel} role="dialog" aria-modal="true" aria-label="Search everything" onKeyDown={onKey}
        className="relative flex max-h-[75vh] w-full max-w-2xl flex-col overflow-hidden rounded-modal border border-border bg-surface shadow-lg"
        initial={{ opacity: 0, transform: 'translateY(-8px) scale(0.98)' }} animate={{ opacity: 1, transform: 'translateY(0px) scale(1)' }}
        exit={{ opacity: 0, transform: 'translateY(-8px) scale(0.98)', transition: { duration: 0.1 } }}
        transition={{ duration: 0.18, ease: EASE.out }}>
        <div className="flex items-center gap-3 border-b border-border px-4">
          {loading ? <Spinner size={18} className="text-fg-subtle" /> : <Search size={18} className="text-fg-subtle" aria-hidden="true" />}
          <input data-autofocus value={q} onChange={(e) => setQ(e.target.value)}
            placeholder={isCustomer ? 'Search your policies, applications and payments…' : 'Reference, name, registration or PIN (try reg:KDA)'}
            aria-label="Search" role="combobox" aria-expanded={flat.length > 0} aria-controls="search-results"
            aria-activedescendant={flat[active] ? `sr-${active}` : undefined}
            className="h-14 flex-1 bg-transparent text-body text-fg placeholder:text-fg-subtle focus:outline-none" />
          <kbd className="hidden rounded border border-border px-1.5 py-0.5 text-caption text-fg-subtle sm:inline">Esc</kbd>
        </div>

        <div className="flex gap-1.5 overflow-x-auto border-b border-border px-4 py-2.5" role="toolbar" aria-label="Filter results">
          {chips.map((c) => {
            const count = c === 'all' ? undefined : res?.counts[c];
            return (
              <button key={c} type="button" onClick={() => setFilter(c)} aria-pressed={filter === c}
                className={cn('inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-3 text-small font-medium transition-colors',
                  filter === c ? 'border-transparent bg-fg text-surface' : 'border-border text-fg-muted hover:bg-surface-2')}>
                {c === 'all' ? 'All' : TYPE_META[c].label}
                {count !== undefined && count > 0 && <span className="tabular opacity-70">{count}</span>}
              </button>
            );
          })}
        </div>

        <div id="search-results" role="listbox" className="flex-1 overflow-y-auto p-2">
          {error && <p className="p-4 text-small text-danger">{error}</p>}
          {!res && !error && (
            <div className="p-2">
              {recent.length > 0 && (
                <>
                  <p className="px-2 pb-1 pt-2 text-overline uppercase text-fg-subtle">Recent</p>
                  {recent.map((r) => (
                    <button key={r} type="button" onClick={() => setQ(r)}
                      className="flex h-10 w-full items-center gap-2.5 rounded-input px-2 text-left text-body text-fg hover:bg-surface-2">
                      <Clock size={15} className="text-fg-subtle" aria-hidden="true" />{r}
                    </button>
                  ))}
                </>
              )}
              <p className="px-2 pb-1 pt-3 text-overline uppercase text-fg-subtle">Quick actions</p>
              {quick.map(({ label, href, Icon }) => (
                <button key={label} type="button" onClick={() => { onClose(); navigate(href); }}
                  className="flex h-10 w-full items-center gap-2.5 rounded-input px-2 text-left text-body text-fg hover:bg-surface-2">
                  <Icon size={15} className="text-primary" aria-hidden="true" />{label}
                  <ArrowRight size={14} className="ml-auto text-fg-subtle" aria-hidden="true" />
                </button>
              ))}
            </div>
          )}
          {res && res.groups.length === 0 && !loading && (
            <p className="p-6 text-center text-small text-fg-subtle">No matches for "{q}". Try a registration (KDA 771P), a reference or a name.</p>
          )}
          {res?.groups.map((g) => {
            const { label, Icon } = TYPE_META[g.type];
            return (
              <div key={g.type} className="mb-1">
                <p className="flex items-center justify-between px-2 pb-1 pt-2 text-overline uppercase text-fg-subtle">
                  <span>{label}</span>{g.total > g.items.length && <span className="normal-case tracking-normal">showing {g.items.length} of {g.total}</span>}
                </p>
                {g.items.map((it) => {
                  idx += 1;
                  const i = idx;
                  return (
                    <button key={`${it.type}-${it.id}`} id={`sr-${i}`} data-idx={i} type="button" role="option" aria-selected={active === i}
                      onMouseMove={() => setActive(i)} onClick={() => go(it)}
                      className={cn('flex w-full items-center gap-3 rounded-input px-2 py-2 text-left', active === i ? 'bg-surface-2' : '')}>
                      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-input bg-surface-2 text-fg-subtle"><Icon size={15} aria-hidden="true" /></span>
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-2">
                          <span className="font-mono text-small font-medium text-fg">{it.ref}</span>
                          <span className="truncate text-small text-fg-muted">{it.label}</span>
                        </span>
                        <span className="block truncate text-caption text-fg-subtle">{it.context}</span>
                      </span>
                      {/* Customers never see internal case statuses (docs/06 §11). */}
                      {it.status && !(isCustomer && it.type === 'cases') && <StatusPill status={it.status} />}
                      {active === i && <CornerDownLeft size={14} className="shrink-0 text-fg-subtle" aria-hidden="true" />}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </div>
        <div className="hidden items-center gap-4 border-t border-border px-4 py-2 text-caption text-fg-subtle sm:flex">
          <span>↑ ↓ to move</span><span>Enter to open</span><span>Esc to close</span>
          {!isCustomer && <span className="ml-auto">Prefixes: case: policy: claim: reg: pin:</span>}
        </div>
      </motion.div>
    </div>
  );
}

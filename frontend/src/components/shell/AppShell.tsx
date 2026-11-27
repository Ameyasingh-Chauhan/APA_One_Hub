import { useEffect, useRef, type ReactNode } from 'react';
import { Link, Outlet, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import { Menu, X } from 'lucide-react';
import { cn } from '@/lib/cn';
import { useEscape, useFocusTrap, useScrollLock } from '@/lib/hooks';
import { EASE } from '@/lib/motion';
import { HOME, useAuth, usePersona } from '@/store/auth';
import { useUi } from '@/store/ui';
import { ContextSwitch } from './ContextSwitch';
import { GlobalSearch, SearchTrigger } from './GlobalSearch';
import { LiveClock } from './LiveClock';
import { Logo } from './Logo';
import { ADMIN_NAV, BROKER_NAV, CUSTOMER_NAV, UNDERWRITER_NAV } from './nav';
import { NotificationBell } from './NotificationBell';
import { SideMenu } from './SideMenu';
import { CustomerTabBar } from './TabBar';
import { ThemeToggle } from './ThemeToggle';
import { UserMenu } from './UserMenu';

/** Fixed 64px header, 248px collapsible navy menu (72px rail), scrollable content.
 *  Below lg the menu becomes a slide-over. */
export function AppShell() {
  const persona = usePersona();
  const context = useAuth((s) => s.context);
  const { menuCollapsed, mobileMenuOpen, setMobileMenu, refreshCounts } = useUi();
  const { pathname } = useLocation();
  const items = { customer: CUSTOMER_NAV, broker: BROKER_NAV, underwriter: UNDERWRITER_NAV, admin: ADMIN_NAV }[persona];
  const workContext = persona;

  useEffect(() => {
    void refreshCounts();
  }, [refreshCounts, pathname, context]);

  useEffect(() => setMobileMenu(false), [pathname, setMobileMenu]);

  return (
    <div data-context={workContext} className="min-h-screen bg-bg">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-tooltip focus:rounded-input focus:bg-surface focus:px-4 focus:py-2 focus:shadow-lg">
        Skip to content
      </a>

      {/* Desktop menu */}
      <aside className={cn('fixed inset-y-0 left-0 z-menu hidden lg:block', menuCollapsed ? 'w-rail' : 'w-menu')}>
        <SideMenu items={items} collapsed={menuCollapsed} />
      </aside>

      {/* Mobile slide-over menu */}
      <MobileMenu open={mobileMenuOpen} onClose={() => setMobileMenu(false)}>
        <SideMenu items={items} collapsed={false} mobile onNavigate={() => setMobileMenu(false)} />
      </MobileMenu>

      <div className={cn('flex min-h-screen flex-col', menuCollapsed ? 'lg:pl-rail' : 'lg:pl-menu')}>
        <header className="sticky top-0 z-header flex h-header items-center gap-3 border-b border-border bg-surface px-4 sm:px-6">
          <button type="button" onClick={() => setMobileMenu(true)} aria-label="Open menu"
            className="-ml-2 grid h-11 w-11 place-items-center rounded-input text-fg-muted hover:bg-surface-2 lg:hidden">
            <Menu size={20} />
          </button>
          <Link to={HOME[persona]} className="shrink-0 rounded-input" aria-label="ACMA One Hub home">
            <Logo className="hidden sm:inline-flex" />
            <Logo compact className="sm:hidden" />
          </Link>

          <div className="flex min-w-0 flex-1 justify-center px-2">
            <SearchTrigger />
          </div>

          <div className="flex shrink-0 items-center gap-1 sm:gap-2">
            <ContextSwitch />
            <NotificationBell />
            <LiveClock />
            <ThemeToggle />
            <UserMenu />
          </div>
        </header>

        <main id="main" className={cn('mx-auto w-full max-w-content flex-1 px-4 py-6 sm:px-6 sm:py-8', persona === 'customer' && 'pb-tabbar lg:pb-8')}>
          <Outlet />
        </main>
      </div>

      {persona === 'customer' && <CustomerTabBar />}
      <GlobalSearch />
    </div>
  );
}

function MobileMenu({ open, onClose, children }: { open: boolean; onClose: () => void; children: ReactNode }) {
  return (
    <AnimatePresence>
      {open && <MobileMenuInner onClose={onClose}>{children}</MobileMenuInner>}
    </AnimatePresence>
  );
}

function MobileMenuInner({ onClose, children }: { onClose: () => void; children: ReactNode }) {
  const panel = useRef<HTMLDivElement>(null);
  useFocusTrap(panel, true);
  useScrollLock(true);
  useEscape(onClose, true);
  return (
    <div className="fixed inset-0 z-drawer lg:hidden">
      <motion.div className="absolute inset-0 bg-overlay" aria-hidden="true" onClick={onClose}
        initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }} />
      <motion.div ref={panel} role="dialog" aria-modal="true" aria-label="Menu"
        className="absolute inset-y-0 left-0 w-[min(300px,85vw)] shadow-lg"
        initial={{ transform: 'translateX(-100%)' }} animate={{ transform: 'translateX(0%)' }}
        exit={{ transform: 'translateX(-100%)', transition: { duration: 0.18, ease: EASE.in } }}
        transition={{ duration: 0.24, ease: EASE.out }}>
        <button type="button" onClick={onClose} aria-label="Close menu"
          className="absolute right-2 top-2.5 z-[2] grid h-11 w-11 place-items-center rounded-input text-fg-muted hover:bg-surface-2 hover:text-fg">
          <X size={18} />
        </button>
        {children}
      </motion.div>
    </div>
  );
}

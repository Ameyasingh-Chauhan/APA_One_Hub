/** The customer's bottom tab bar on phones (docs/06): Home · Buy · Policies · Claims · More. "More" opens the full menu.
 *  Fixed to the bottom with the safe-area inset; the page reserves the same space (`pb-tabbar`) so nothing hides behind it. */
import { NavLink } from 'react-router-dom';
import { Home, Menu, ShieldCheck, ShoppingBag, Wrench } from 'lucide-react';
import { cn } from '@/lib/cn';
import { useUi } from '@/store/ui';

const TABS = [
  { to: '/customer', label: 'Home', Icon: Home, end: true },
  { to: '/customer/buy', label: 'Buy', Icon: ShoppingBag },
  { to: '/customer/policies', label: 'Policies', Icon: ShieldCheck },
  { to: '/customer/claims', label: 'Claims', Icon: Wrench },
];

export function CustomerTabBar() {
  const setMobileMenu = useUi((s) => s.setMobileMenu);
  const counts = useUi((s) => s.counts);
  const unread = (counts?.messages ?? 0) + (counts?.notifications ?? 0);
  const item = 'flex min-h-[56px] flex-1 flex-col items-center justify-center gap-0.5 text-[11px] font-medium';
  return (
    <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-header border-t border-border bg-surface lg:hidden"
      style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}>
      <ul className="flex">
        {TABS.map(({ to, label, Icon, end }) => (
          <li key={to} className="flex flex-1">
            <NavLink to={to} end={end} className={({ isActive }) => cn(item, isActive ? 'text-primary-text' : 'text-fg-subtle')}>
              {({ isActive }) => (<>
                <Icon size={20} strokeWidth={isActive ? 2.4 : 2} aria-hidden="true" />
                <span>{label}</span>
              </>)}
            </NavLink>
          </li>
        ))}
        <li className="flex flex-1">
          <button type="button" onClick={() => setMobileMenu(true)} className={cn(item, 'relative text-fg-subtle')}>
            <Menu size={20} aria-hidden="true" />
            <span>More</span>
            {unread > 0 && <span className="absolute right-[calc(50%-16px)] top-2 h-2 w-2 rounded-full bg-primary" aria-hidden="true" />}
            {unread > 0 && <span className="sr-only">, {unread} unread</span>}
          </button>
        </li>
      </ul>
    </nav>
  );
}

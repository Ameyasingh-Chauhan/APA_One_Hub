import { useLayoutEffect, useRef } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { ChevronsLeft, ChevronsRight } from 'lucide-react';
import { CountBadge, Tooltip } from '@/components/ui';
import { cn } from '@/lib/cn';
import { animate, D, E } from '@/lib/motion';
import { useUi } from '@/store/ui';
import { AutomationEdgeLogo, AutomationEdgeMark } from './AutomationEdgeLogo';
import type { NavItem } from './nav';

function activeItem(items: NavItem[], pathname: string): NavItem | undefined {
  return items
    .filter((i) => (i.end ? pathname === i.to : pathname === i.to || pathname.startsWith(`${i.to}/`)))
    .sort((a, b) => b.to.length - a.to.length)[0];
}

interface SideMenuProps {
  items: NavItem[];
  collapsed: boolean;
  /** inside the mobile slide-over: always expanded, no collapse control */
  mobile?: boolean;
  onNavigate?: () => void;
}

export function SideMenu({ items, collapsed, mobile = false, onNavigate }: SideMenuProps) {
  const { pathname } = useLocation();
  const counts = useUi((s) => s.counts);
  const toggleCollapsed = useUi((s) => s.toggleCollapsed);
  const list = useRef<HTMLUListElement>(null);
  const indicator = useRef<HTMLSpanElement>(null);
  const placed = useRef(false);
  const current = activeItem(items, pathname);
  const isCollapsed = collapsed && !mobile;

  // Slide the active indicator between items (anime.js, transform only).
  useLayoutEffect(() => {
    const ind = indicator.current;
    const el = current ? list.current?.querySelector<HTMLElement>(`[data-nav="${current.to}"]`) : null;
    if (!ind) return;
    if (!el) {
      ind.style.opacity = '0';
      return;
    }
    const y = el.offsetTop;
    ind.style.opacity = '1';
    if (!placed.current) {
      ind.style.transform = `translateY(${y}px)`;
      placed.current = true;
      return;
    }
    animate({ targets: ind, translateY: y, duration: D.base, easing: E.out });
  }, [current, isCollapsed, items]);

  return (
    <nav aria-label="Main" className="flex h-full flex-col bg-menu-bg text-menu-fg">
      {/* Logo strip: same surface + bottom border as the header, so the top edge reads as one bar.
          Light theme shows the white-background artwork, dark theme the transparent one. */}
      <div className={cn('flex h-header shrink-0 items-center border-b border-border bg-surface px-4', isCollapsed && 'justify-center px-0')}>
        {isCollapsed ? <AutomationEdgeMark className="h-6" /> : <AutomationEdgeLogo className="h-[22px]" />}
      </div>

      <div className="relative flex-1 overflow-y-auto overflow-x-hidden px-2.5 pb-3 pt-3">
        <ul ref={list} className="relative">
          {/* Sliding indicator: tinted background + 3px accent bar. Height matches a 40px item. */}
          <span ref={indicator} aria-hidden="true"
            className="pointer-events-none absolute left-0 right-0 top-0 h-10 rounded-input bg-menu-active-bg opacity-0 will-change-transform">
            <span className="absolute inset-y-1.5 left-0 w-[3px] rounded-r bg-menu-active" />
          </span>

          {items.map((item) => {
            const count = item.countKey ? counts?.[item.countKey] : undefined;
            const isActive = current?.to === item.to;
            const body = (
              <>
                <item.Icon size={18} aria-hidden="true" className={cn('shrink-0', isActive ? 'text-menu-active' : '')} />
                <span className={cn('line-clamp-2 flex-1 leading-tight', isCollapsed && 'sr-only')}>{item.label}</span>
                {!isCollapsed && typeof count === 'number' && <CountBadge count={count} label={`${count} need attention`} />}
                {isCollapsed && !!count && (
                  <span aria-hidden="true" className="absolute right-2 top-2 h-2 w-2 rounded-full bg-primary ring-2 ring-menu-bg" />
                )}
              </>
            );
            const cls = cn(
              'relative z-[1] flex h-10 items-center gap-2.5 rounded-input px-2.5 text-small transition-colors duration-150',
              isCollapsed && 'justify-center px-0',
              isActive ? 'font-semibold text-brand-fg' : 'hover:bg-menu-hover hover:text-brand-fg',
            );
            const node = (
              <NavLink to={item.to} end={item.end} data-nav={item.to} onClick={onNavigate} className={cls}
                aria-current={isActive ? 'page' : undefined}>
                {body}
              </NavLink>
            );
            return (
              <li key={item.to} className={cn(item.divider ? 'mt-3 border-t border-menu-divider pt-3' : 'mt-0.5 first:mt-0')}>
                {isCollapsed ? <Tooltip content={item.label} side="right" className="w-full">{node}</Tooltip> : node}
              </li>
            );
          })}
        </ul>
      </div>

      <div className={cn('shrink-0 border-t border-menu-divider p-3', isCollapsed && 'px-2')}>
        {!isCollapsed && (
          <p className="mb-2 px-1 text-caption leading-snug text-menu-muted">Motor · Life — ACMA Insurance</p>
        )}
        {!mobile && (
          <button type="button" onClick={toggleCollapsed}
            aria-label={isCollapsed ? 'Expand menu' : 'Collapse menu'} aria-expanded={!isCollapsed}
            className={cn('flex h-10 w-full items-center gap-3 rounded-input px-3 text-small text-menu-fg hover:bg-menu-hover hover:text-brand-fg',
              isCollapsed && 'justify-center px-0')}>
            {isCollapsed ? <ChevronsRight size={18} aria-hidden="true" /> : <ChevronsLeft size={18} aria-hidden="true" />}
            {!isCollapsed && 'Collapse'}
          </button>
        )}
      </div>
    </nav>
  );
}

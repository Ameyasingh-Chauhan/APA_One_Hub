import {
  Bell, BarChart3, Briefcase, CreditCard, FilePlus2, FileStack, Home, LifeBuoy, MessageSquare, Settings,
  ShieldCheck, ShoppingBag, UserRound, Wrench, ClipboardCheck, FolderOpen, Gauge, Users, ScrollText, Activity, type LucideIcon,
} from 'lucide-react';
import type { ShellCounts } from '@/lib/types';

export interface NavItem {
  to: string;
  label: string;
  Icon: LucideIcon;
  countKey?: keyof ShellCounts;
  /** render a divider above this item */
  divider?: boolean;
  end?: boolean;
}

export const BROKER_NAV: NavItem[] = [
  { to: '/broker', label: 'Dashboard', Icon: Home, end: true },
  { to: '/broker/new-submission', label: 'New submission', Icon: FilePlus2 },
  { to: '/broker/submissions', label: 'Submissions', Icon: FileStack, countKey: 'submissions' },
  { to: '/broker/policies', label: 'Policies', Icon: ShieldCheck },
  { to: '/broker/claims', label: 'Claims', Icon: Wrench, countKey: 'claims' },
  { to: '/broker/payments', label: 'Payments', Icon: CreditCard },
  { to: '/broker/reports', label: 'Reports & documents', Icon: BarChart3 },
  { to: '/broker/service-requests', label: 'Service requests', Icon: LifeBuoy, divider: true },
  { to: '/broker/admin', label: 'Administration', Icon: Settings },
];

/** ACMA Insurance side: receives the broker's submission pack, underwrites, issues the policy,
 *  invoices the broker (debit note), confirms settlement and approves claims. */
export const UNDERWRITER_NAV: NavItem[] = [
  { to: '/underwriter', label: 'Dashboard', Icon: Home, end: true },
  { to: '/underwriter/underwriting', label: 'Underwriting workbench', Icon: ClipboardCheck, countKey: 'workbench' },
  { to: '/underwriter/policies', label: 'Policies issued', Icon: ShieldCheck },
  { to: '/underwriter/claims', label: 'Claims', Icon: Wrench, countKey: 'claims' },
  { to: '/underwriter/settlements', label: 'Premiums & payouts', Icon: CreditCard },
  { to: '/underwriter/reports', label: 'Reports', Icon: BarChart3 },
  { to: '/underwriter/messages', label: 'Messages', Icon: MessageSquare, divider: true },
];

/** System admin console. The admin can also act as customer, broker or underwriter (header switch),
 *  and from this console reach every record in every portal. */
export const ADMIN_NAV: NavItem[] = [
  { to: '/admin', label: 'Control tower', Icon: Gauge, end: true },
  { to: '/broker/submissions', label: 'All submissions', Icon: FileStack, countKey: 'submissions' },
  { to: '/underwriter/underwriting', label: 'Underwriting', Icon: ClipboardCheck, countKey: 'workbench' },
  { to: '/broker/policies', label: 'Policies', Icon: ShieldCheck },
  { to: '/broker/claims', label: 'Claims', Icon: Wrench, countKey: 'claims' },
  { to: '/broker/payments', label: 'Payments & settlement', Icon: CreditCard },
  { to: '/broker/reports', label: 'Reports & documents', Icon: BarChart3 },
  { to: '/admin/users', label: 'Users & roles', Icon: Users, divider: true },
  { to: '/admin/audit', label: 'Audit trail', Icon: ScrollText },
  { to: '/admin/monitor', label: 'Workflow monitor', Icon: Activity },
  { to: '/broker/admin', label: 'Administration', Icon: Settings },
];

export const CUSTOMER_NAV: NavItem[] = [
  { to: '/customer', label: 'Home', Icon: Home, end: true },
  { to: '/customer/buy', label: 'Buy insurance', Icon: ShoppingBag },
  { to: '/customer/applications', label: 'My applications', Icon: FolderOpen, countKey: 'applications' },
  { to: '/customer/policies', label: 'My policies', Icon: ShieldCheck },
  { to: '/customer/claims', label: 'Claims', Icon: Wrench, countKey: 'claims' },
  { to: '/customer/payments', label: 'Payments', Icon: CreditCard },
  { to: '/customer/documents', label: 'Documents', Icon: FolderOpen },
  { to: '/customer/messages', label: 'Messages', Icon: MessageSquare, countKey: 'messages' },
  { to: '/customer/notifications', label: 'Notifications', Icon: Bell },
  { to: '/customer/profile', label: 'Profile', Icon: UserRound },
];

export const BrandIcon = Briefcase;

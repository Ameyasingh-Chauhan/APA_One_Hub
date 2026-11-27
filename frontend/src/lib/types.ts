export interface VertexStatus {
  enabled: boolean;
  status: string;
  model: string | null;
  requestedModel: string;
  project: string | null;
  location: string;
  mode: 'vertex' | 'fallback';
}

export interface Health {
  status: 'ok';
  vertex: VertexStatus;
  dataCounts: Record<string, number>;
  uptime: number;
  demoMode: boolean;
}

/** Who someone is signed in as. The system admin can act as any of the four. */
export type Persona = 'admin' | 'broker' | 'underwriter' | 'customer';

export interface DemoTile {
  username: string;
  password: string;
  displayName: string;
  initials: string;
  roleLabel: string;
  description: string;
  accent: 'primary' | 'blue' | 'info' | 'violet';
  primaryRole: Persona;
}

export interface Organisation {
  id: string;
  name: string;
  iraLicence: { number: string; expiry: string };
  contact: { email: string; phone: string; address: string; postalCode: string };
  commissionRate: number;
}

export interface Customer {
  id: string;
  fullName: string;
  type: 'individual' | 'company';
  kraPin: string;
  nationalId: string | null;
  email: string;
  phone: string;
  town: string;
}

export interface User {
  id: string;
  username: string;
  displayName: string;
  initials: string;
  email: string;
  phone: string;
  roles: string[];
  primaryRole: Persona;
  defaultContext?: Persona;
  organisationId?: string;
  customerId?: string;
  jobTitle?: string;
  organisation?: Organisation | null;
  customer?: Customer | null;
  broker?: Pick<Organisation, 'id' | 'name' | 'iraLicence' | 'contact'> | null;
}

export interface LoginResult {
  token: string;
  expiresAt: string;
  user: User;
}

export interface ShellCounts {
  submissions?: number;
  workbench?: number;
  claims?: number;
  applications?: number;
  messages?: number;
  notifications: number;
}

export interface AppNotification {
  id: string;
  category: 'case' | 'quote' | 'policy' | 'payment' | 'claim' | 'system';
  severity: 'info' | 'success' | 'warning' | 'danger';
  title: string;
  body: string;
  actionLabel: string | null;
  actionHref: string | null;
  read: boolean;
  createdAt: string;
}

export type SearchType = 'cases' | 'policies' | 'claims' | 'payments' | 'documents' | 'people';

export interface SearchItem {
  type: SearchType;
  id: string;
  ref: string;
  label: string;
  status: string | null;
  context: string;
  href: string;
}

export interface SearchResult {
  query: string;
  groups: { type: SearchType; items: SearchItem[]; total: number }[];
  counts: Record<SearchType, number>;
}

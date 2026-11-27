/** The customer's own pages (GET /api/me/*). Everything here is already in the customer's words. */

export interface HomeAction {
  kind: 'documents' | 'quote' | 'payment' | 'claim_documents';
  ref: string;
  title: string;
  body: string;
  label: string;
  href: string;
  at: string | null;
  overdue?: boolean;
}

export interface HomeTracker {
  caseId: string;
  subject: string | null;
  product: 'MOTOR_PRIVATE' | 'LIFE';
  businessType: 'new_business' | 'renewal';
  step: { index: number; key: string; label: string };
  steps: { key: string; label: string; at: string | null }[];
  now: string;
  broker: { name: string | null; phone: string | null };
  others: number;
}

export interface HomePolicy {
  id: string;
  product: 'MOTOR_PRIVATE' | 'LIFE';
  subject: string | null;
  coverType: string | null;
  status: string;
  periodFrom: string;
  periodTo: string;
  grossPremium: number | null;
  daysToExpiry: number | null;
  renewalDue: boolean;
  hasDocuments: boolean;
}

export interface HomeData {
  actions: HomeAction[];
  tracker: HomeTracker | null;
  policies: HomePolicy[];
  activity: { id: string; title: string; body: string; at: string; href: string | null; category: string }[];
  counts: { applications: number; activePolicies: number; openClaims: number };
}

export interface Thread {
  kind: 'application' | 'claim';
  id: string;
  title: string;
  subtitle: string;
  unread: number;
  request: { items: string[]; comment: string | null; href: string; resolved: boolean } | null;
  last: { body: string; at: string; mine: boolean; fromName: string } | null;
  updatedAt: string | null;
}

export interface MyDocuments {
  issued: { kind: string; label: string; policyId: string; subject: string | null; url: string; generatedAt: string | null; status: string }[];
  receipts: { id: string; receiptNo: string; label: string; amount: number; at: string | null; policyId: string | null; url: string }[];
  uploaded: { id: string; filename: string; label: string; uploadedAt: string | null; for: string; subject: string | null; href: string; url: string; thumb: string; mimeType: string }[];
}

export type Channel = 'in_app' | 'email' | 'sms';

export interface Profile {
  fullName: string;
  dateOfBirth: string | null;
  occupation: string | null;
  email: string | null;
  phone: string | null;
  postalAddress: string;
  physicalAddress: string | null;
  kraPinMasked: string;
  nationalIdMasked: string;
  vehicles: { registrationNo: string; make: string | null; model: string | null; year: number | null; policyId: string; policyStatus: string }[];
  preferences: Record<string, Record<Channel, boolean>>;
  categories: Record<string, string>;
  broker: { name: string | null; licence: string | null; phone: string | null; email: string | null; address: string | null };
}

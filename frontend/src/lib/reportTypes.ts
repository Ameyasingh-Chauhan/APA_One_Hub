/** Reports, integration, tickets and administration (Phase 10). */

export interface Kpi {
  key: string;
  label: string;
  value: number | null;
  format: 'count' | 'hours' | 'pct' | 'inr';
  spark?: number[];
  delta?: number | null;
  deltaLabel?: string;
  invert?: boolean;
  secondary?: string;
  target?: string;
}

export interface CaseRow {
  id: string;
  customerName: string | null;
  product: 'MOTOR_PRIVATE' | 'LIFE';
  subject: string | null;
  cover: string | null;
  coverLabel: string;
  businessType: string;
  status: string;
  statusLabel: string;
  stage: string;
  stageLabel: string;
  week: string | null;
  createdAt: string;
  quoteHours: number | null;
  issueHours: number | null;
  sla: string;
  firstTimeComplete: boolean;
  uwOutcome?: string | null;
}

export interface BrokerDashboard {
  asOf: string;
  kpis: Kpi[];
  trend: { week: string; submissions: number; issued: number; premium: number; medianQuoteHours: number | null }[];
  funnel: { key: string; label: string; count: number; conversion: number | null }[];
  coverMix: { key: string; label: string; product: string; count: number; premium: number }[];
  sla: { compliance: number | null; breached: number; atRisk: number; onTrack: number; total: number };
  accuracy: { key: string; label: string; fields: number; corrected: number; accuracy: number; confidence: number }[];
  rows: CaseRow[];
  policyRows: { id: string; cover: string | null; coverLabel: string; product: string; subject: string | null; customerName: string | null; premium: number; status: string; issuedAt: string }[];
}

export interface InsurerDashboard {
  asOf: string;
  kpis: Kpi[];
  decisions: { week: string; accepted: number; referred: number; declined: number }[];
  premium: { week: string; MOTOR_PRIVATE: number; LIFE: number }[];
  claims: { status: string; label: string; count: number }[];
  /** broker payouts: paid by APA, due (premium received, payout not yet paid), awaiting (the customer has not paid yet) */
  brokers: { broker: string; paid: number; due: number; awaiting: number }[];
  rows: CaseRow[];
  claimRows: { id: string; status: string; statusLabel: string; policyId: string; customerName: string | null; estimatedLoss: number; netPayable: number | null; incidentDate: string }[];
}

export interface ReportResult {
  kind: string;
  title: string;
  columns: { key: string; label: string }[];
  rows: Record<string, unknown>[];
  count: number;
}

export interface RepoDoc {
  id: string;
  source: 'submitted' | 'generated';
  kind: string;
  label: string;
  filename: string;
  caseId: string | null;
  claimId: string | null;
  policyId: string | null;
  customerName: string | null;
  at: string | null;
  sizeBytes: number | null;
  pages: number | null;
  mimeType: string;
  url: string;
  thumb: string | null;
  dmsRef: string;
}

export interface SystemStat {
  id: string;
  label: string;
  role: string;
  calls: number;
  callsToday: number;
  ok: number;
  failed: number;
  lastCallAt: string | null;
  lastWorkflow: string | null;
  avgLatencyMs: number | null;
  p95LatencyMs: number | null;
  successRate: number | null;
  mode: 'live' | 'fallback' | 'simulated';
}

export interface LiveState {
  active: { id: string; workflowId: string; workflowName: string; entityId: string; step: string | null; systems: string[]; startedAt: string }[];
  calling: string[];
  feed: { at: string; system: string; state: string; runId: string; workflow: string }[];
}

export interface Ticket {
  id: string;
  category: string;
  categoryLabel: string;
  subject: string;
  description: string;
  relatedType: string | null;
  relatedId: string | null;
  status: string;
  assignedTeam: string;
  teamLabel: string;
  slaHours: number;
  sla: { state: string; remainingHours?: number; dueAt?: string; hours?: number };
  replyCount: number;
  raisedByName: string | null;
  resolutionNote: string | null;
  satisfaction: number | null;
  canReopen: boolean;
  createdAt: string;
  updatedAt: string;
  replies?: { at: string; byUserId: string; byName: string; body: string; internal: boolean; system?: boolean }[];
}

export interface RatingField {
  path: string;
  value: number;
  kind: 'rate' | 'number';
}

export interface RatingView {
  version: string;
  updatedAt: string | null;
  groups: { key: string; label: string; rules: { id: string; statement: string; source: string | null; fields: RatingField[] }[] }[];
  example: RatingExample & { label: string };
}

export interface RatingExample {
  basicPremium: number;
  loadings: number;
  extras: number;
  levies: number;
  subtotal: number;
  totalPayable: number;
  commission: number;
  netToInsurer: number;
  lines: { label: string; amount: number }[];
}

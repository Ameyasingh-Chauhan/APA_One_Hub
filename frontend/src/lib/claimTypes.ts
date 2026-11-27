/** Claims as the API returns them (docs/03, docs/05 §7, docs/06 §6). The customer's view carries no gate, signals or assessment. */
import type { GateRow } from './gateTypes';
import type { StepDef } from './caseTypes';

export type ClaimType = 'own_damage' | 'theft' | 'windscreen' | 'third_party';
export type ClaimStatus = 'intimated' | 'registered' | 'awaiting_documents' | 'under_assessment' | 'lodged' | 'awaiting_checker' | 'approved' | 'settled' | 'repudiated';

export interface ChecklistRow {
  key: string;
  label: string;
  hint?: string | null;
  required: boolean;
  status: 'present' | 'missing' | 'optional';
  documentId: string | null;
}

export interface ValidityStrip {
  key: string;
  label: string;
  ok: boolean;
  detail: string;
  ruleId: string;
}

export interface Precheck {
  policyActive: boolean;
  incidentInPeriod: boolean;
  coverIncludesClaimType: boolean;
  excessApplicable: number;
  checks: ValidityStrip[];
  checklist: ChecklistRow[];
}

export interface ExcessComponent {
  ruleId: string;
  label: string;
  basis: string;
  calculated: number;
  applied: number;
  governedBy: string;
  waived: boolean;
  waivedBy: string | null;
  working: string;
}

export interface Settlement {
  assessedAmount: number;
  excess: number;
  salvage: number;
  netPayable: number;
  excessComponents?: ExcessComponent[];
  excessOverridden?: boolean;
  cap?: number | null;
  capLabel?: string;
  capped?: boolean;
  netBeforeCap?: number;
  authorityLimit?: number;
  secondApprovalRequired?: boolean;
  ruleIds?: string[];
  approvedAt?: string | null;
  expectedPaymentDate?: string | null;
  plainLanguage?: string | null;
  plainSource?: string | null;
  paymentId?: string | null;
  verification?: {
    status: 'verified' | 'differs' | 'unverified' | 'unavailable' | 'stale';
    summary: string;
    lines?: { line: string; label: string; model: number | null; engine: number; difference: number | null; agreed: boolean }[];
    queries?: string[];
    warnings?: string[];
    rationale?: { step: number; claim: string; ruleIds: string[]; working: string }[];
  } | null;
}

export interface Assessment {
  assessorName: string;
  assessedAmount: number;
  notes: string;
  quotationAmount: number | null;
  salvage: number;
  source: string;
  reportRef: string;
  at: string;
  edited: boolean;
}

export interface Validity {
  source: 'vertex' | 'fallback';
  recommendation: string;
  overallAssessment: string;
  recommendationReasoning: string;
  checks: { label: string; ok: boolean; detail: string; ruleIds: string[] }[];
  inconsistencies: { item: string; intimated: string | null; document: string | null; source: string; materiality: string; note: string }[];
  points: string[];
  error?: string;
}

export interface Signal {
  code: string;
  level: string;
  label: string;
  detail: string;
  innocent: string;
}

export interface ClaimView {
  id: string;
  policyId: string;
  status: ClaimStatus;
  statusLabel: string;
  claimType: ClaimType;
  claimTypeLabel: string;
  incidentDate: string;
  incidentTime: string | null;
  incidentLocation: string;
  description: string;
  estimatedLoss: number;
  intimatedAt: string;
  updatedAt?: string | null;
  customerName: string | null;
  step: { index: number; key: string; label: string };
  steps: { key: string; label: string }[];
  policy: { id: string; subject: string | null; coverType: string | null; sumInsured: number | null; periodFrom: string | null; periodTo: string | null;
            status: string | null; extrasLabels: string[] };
  requiredDocuments: ChecklistRow[];
  requestedItems: string[];
  requestComment: string | null;
  documents: { id: string; filename: string; key: string | null; uploadedAt: string; mimeType: string; label: string }[];
  policyValidation: Partial<Precheck>;
  settlement: Settlement | null;
  repudiation: { reason: string; at: string; ruleId: string } | null;
  timeline: { at: string; label: string; actorRole?: string }[];
  coreRef: string | null;
  payment: { id: string; status: string; amount: number; receiptNo: string | null; confirmedAt: string | null; methodLabel: string; requestId: string | null } | null;
  // broker / insurer only
  assessment?: Assessment | null;
  validity?: Validity | null;
  documentReadings?: { documentId: string; key: string; filename: string; source: string; fields: { path: string; value: string; confidence: number }[];
                       discrepancies: { field: string; documentValue: string | null; claimValue: string | null; note: string }[] }[];
  recommendation?: { by: string; at: string; recommendation: 'settle' | 'repudiate'; comment: string | null } | null;
  duplicateFlag?: boolean;
  fraudReferral?: boolean;
  signals?: Signal[];
  sla?: { targetHours: number; dueAt: string | null; remainingHours: number | null; breached: boolean; stopped?: boolean };
  gate?: GateRow;
  lastAssessRunId?: string | null;
  lastRegisterRunId?: string | null;
}

export interface ClaimRow {
  id: string;
  policyId: string;
  subject: string | null;
  customerName: string | null;
  incidentDate: string;
  claimType: ClaimType;
  claimTypeLabel: string;
  estimatedLoss: number;
  status: ClaimStatus;
  netPayable: number | null;
  intimatedAt: string;
  updatedAt?: string | null;
  step: { index: number; key: string; label: string };
  sla?: ClaimView['sla'];
  duplicateFlag?: boolean;
  fraudReferral?: boolean;
}

export interface StartedClaimRun {
  claimId: string;
  requestId: string | null;
  steps: StepDef[];
}

export const CLAIM_STATUS_TONE: Record<string, 'ok' | 'danger' | 'warn' | 'info' | 'neutral' | 'primary'> = {
  intimated: 'primary', registered: 'info', awaiting_documents: 'warn', under_assessment: 'info', lodged: 'info',
  awaiting_checker: 'warn', approved: 'ok', settled: 'ok', repudiated: 'danger',
};

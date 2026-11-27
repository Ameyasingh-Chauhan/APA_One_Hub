/** Cases, documents and extraction (Phase 3) — mirrors the backend records in docs/03. */
import type { Customer, Organisation } from './types';

export type Primitive = string | number | boolean | null;

export interface StepDef {
  id: string;
  label: string;
  description?: string | null;
  systems?: string[];
}

export interface ChecklistItem {
  key: string;
  label: string;
  required: boolean;
  status: 'present' | 'missing' | 'conditional' | 'not_applicable';
  documentId?: string;
  note?: string;
}

export interface SlaInfo {
  state: 'none' | 'ok' | 'at_risk' | 'breached' | 'paused' | 'closed';
  remainingMinutes: number | null;
  targetMinutes?: number;
}

export type ProductId = 'MOTOR_PRIVATE' | 'LIFE';

export interface CaseListItem {
  id: string;
  product: ProductId;
  /** What is insured: a registration number, or the life plan. */
  subject: string | null;
  customerId: string;
  customerName: string | null;
  registrationNo: string | null;
  vehicle: string | null;
  businessType: 'new_business' | 'renewal';
  status: string;
  stage: number;
  channel: string;
  confidence: number | null;
  extractionSource: 'vertex' | 'fallback' | null;
  sla: SlaInfo;
  documentCount: number;
  createdAt: string;
  updatedAt: string;
  priority: string;
}

export interface CaseList {
  items: CaseListItem[];
  total: number;
  page: number;
  pageSize: number;
}

export interface DocRecord {
  id: string;
  caseId: string | null;
  originalFilename: string;
  mimeType: string;
  sizeBytes: number;
  pageCount: number;
  uploadedAt: string;
  classifiedAs: string | null;
  classificationConfidence: number | null;
  classificationSource?: 'vertex' | 'fallback';
  superseded?: boolean;
  legibility?: string | null;
  documentIssue?: string | null;
  filenameConflict?: string | null;
  completenessIssue?: string | null;
  extractionStatus: 'queued' | 'extracted' | 'fallback' | 'failed' | 'not_applicable';
  extraction?: {
    source: string;
    fieldCount: number;
    avgConfidence: number | null;
    legibility: string | null;
    notes: string[];
    model: string | null;
    error: { code: string; message: string } | null;
  };
}

export interface FieldSource {
  documentId: string;
  docType: string;
  value: Primitive;
  confidence: number;
  verbatim: string | null;
  box: number[] | null;
  sourcePage: number | null;
}

export interface ExtractedField {
  path: string;
  label: string;
  group: 'customer' | 'vehicle' | 'plan' | 'cover' | 'drivers' | 'health' | 'beneficiaries' | 'history' | 'medical' | 'premium' | 'declaration';
  kind: string;
  value: Primitive;
  confidence: number;
  documentId: string;
  docType: string;
  sourcePage: number | null;
  verbatim: string | null;
  box: number[] | null;
  corrected: boolean;
  needsConfirmation: boolean;
  source: 'vertex' | 'fallback';
  sources: FieldSource[];
  resolution: { status: string; reasoning: string; ruleIds: string[]; resolvedFromType: string | null } | null;
  /** a person looked at it and left it as read */
  confirmed?: boolean;
  originalValue?: Primitive;
}

export interface Mismatch {
  field: string;
  crossField: string;
  label: string;
  status: string;
  values: { documentId: string; docType: string; value: Primitive; confidence: number; verbatim: string | null }[];
  suggestedValue: Primitive;
  suggestedFrom: string | null;
  reasoning: string;
  ruleIds: string[];
  resolved: boolean;
  resolvedValue?: Primitive;
}

export interface Extraction {
  id: string;
  caseId: string;
  runAt: string;
  source: 'vertex' | 'fallback';
  partialFallback: boolean;
  fallbackDocuments: string[];
  model: string | null;
  durationMs: number;
  overallConfidence: number;
  fields: ExtractedField[];
  mismatches: Mismatch[];
  missingItems: string[];
  crossCheck: { source: string; rationaleStatus: string | null; judged?: string[]; blockers: string[] } | null;
}

export interface ValidationRule {
  rule: string;
  label: string;
  pass: boolean | null;
  detail: string | null;
  severity: 'blocker' | 'warn' | 'info';
  ruleIds: string[];
}

export interface Validation {
  completeness: number;
  mandatoryFieldsMissing: string[];
  missingDocuments: string[];
  businessRules: ValidationRule[];
  duplicateCheck: { run: boolean; duplicateFound?: boolean; note?: string };
  lowConfidence: { review: string[]; block: string[] };
  blockers: string[];
}

export interface TimelineEntry {
  at: string;
  actor: string | null;
  actorRole: string;
  event: string;
  label: string;
  meta: Record<string, unknown>;
}

export interface CaseRecord {
  id: string;
  product: ProductId;
  renewalOfPolicyId?: string | null;
  policyId?: string | null;
  debitNoteId?: string | null;
  life?: Record<string, Primitive>;
  channel: string;
  businessType: 'new_business' | 'renewal';
  status: string;
  stage: number;
  customerId: string;
  requestedCover: { type: string | null; periodFrom: string | null; periodTo: string | null; sumInsured: number | null; extras: string[] };
  vehicle: Record<string, Primitive>;
  drivers: { name: string | null; age: number | string | null; occupation: string | null }[];
  checklist: ChecklistItem[];
  validation: Validation | null;
  requestedItems?: string[];
  requestComment?: string | null;
  gates?: Record<string, unknown>;
  assignedUnderwriterUserId?: string | null;
  uwAmendments?: import('./quoteTypes').Amendments;
  requoteRequest?: { comment: string; at: string } | null;
  referral?: { comment: string; at: string } | null;
  coreRef?: string | null;
  quoteIds?: string[];
  selectedQuoteOptionId?: string | null;
  sla?: { startedAt: string; targetMinutes: number; breached: boolean } | null;
  timeline: TimelineEntry[];
  createdAt: string;
  updatedAt: string;
}

export interface RunSummary {
  id: string;
  workflowId: string;
  workflowName: string;
  status: string;
  startedAt: string;
  durationMs: number | null;
  correlationId: string;
  retryCount: number;
}

export interface CaseDetailData {
  case: CaseRecord;
  customer: Customer;
  organisation: Organisation | null;
  documents: DocRecord[];
  extraction: Extraction | null;
  /** required fields with no value yet (the broker can fill them in) */
  missingFields: { path: string; label: string; group: string; kind: string }[];
  quotes: import('./quoteTypes').Quote[];
  sla: SlaInfo;
  runs: RunSummary[];
}

/** What the API returns to a customer for a case: no internal status, confidence or SLA (docs/07 section 5). */
export interface CustomerCaseView {
  id: string;
  product: ProductId;
  subject: string | null;
  businessType: 'new_business' | 'renewal';
  step: { index: number; key: string; label: string };
  broker: { name: string } | null;
  documents: { id: string; originalFilename: string; uploadedAt: string; sizeBytes: number; classifiedAs: string | null; label: string }[];
  checklist: { key: string; label: string; required: boolean; status: 'present' | 'missing' | 'optional' }[];
  /** what the broker has asked the customer for (documents), when something is outstanding */
  request?: { items: { key: string; label: string }[]; comment: string | null } | null;
  /** documents can still be added (until the broker confirms the extracted data) */
  canAddDocuments?: boolean;
}

export interface CustomerSummary {
  id: string;
  fullName: string;
  type: 'individual' | 'company';
  kraPin: string | null;
  nationalId: string | null;
  phone: string | null;
  email: string | null;
  town: string | null;
}

export interface StartedRun {
  requestId: string;
  correlationId: string;
  workflowId?: string;
  steps: StepDef[];
}

export interface UploadResult {
  documents: DocRecord[];
  rejected: { filename: string; code: string; message: string }[];
}

export interface ProductDoc {
  key: string;
  label: string;
  required: boolean;
  when: string | null;
}

export interface VehicleTypeInfo {
  id: string;
  label: string;
  blurb: string;
  icon: string;
  permit: boolean;
  documents: ProductDoc[];
}

export interface ProductInfo {
  id: ProductId;
  label: string;
  icon: string;
  tagline: string;
  subjectNoun: string;
  /** Motor: the classes of vehicle, each with the documents it must bring. */
  vehicleTypes?: VehicleTypeInfo[];
  /** Life: the plans on offer. */
  plans?: { id: string; label: string }[];
  documents: { new_business: ProductDoc[]; renewal: ProductDoc[] };
}

/** One policy that can be renewed, with the customer who holds it. */
export interface RenewalRow {
  policyId: string;
  product: ProductId;
  customerId: string;
  customerName: string | null;
  kraPin: string | null;
  phone: string | null;
  subject: string | null;
  coverType: string | null;
  planLabel: string | null;
  vehicle: string | null;
  sumInsured: number | null;
  grossPremium: number | null;
  periodTo: string;
  daysToExpiry: number;
  status: string;
  dueSoon: boolean;
  expired: boolean;
  openCaseId: string | null;
}

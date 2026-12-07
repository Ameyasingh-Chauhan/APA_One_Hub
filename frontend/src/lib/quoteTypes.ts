/** Quotes, the premium check, and the underwriter's view of a case (Phase 5). Mirrors backend/app/services/quote_service.py. */
import type { ProductId } from './caseTypes';

export interface BreakdownLine {
  key: string;
  label: string;
  amount: number;
  rate?: number;
  ruleId?: string;
  reason?: string | null;
  /** motor: an add-on on the IDV, or a liability premium (third party, compulsory PA) */
  kind?: 'addon' | 'liability';
}

/** A premium breakdown in rupees (India Motor Tariff structure for Motor; GST in `levies`). */
export interface Breakdown {
  /** motor: the own damage premium (IDV x OD rate); life: the basic premium */
  basicPremium: number;
  basicBasis: Record<string, unknown>;
  /** motor only */
  idv?: number;
  odPremium?: number;
  tpPremium?: number;
  cpaPremium?: number;
  loadings: BreakdownLine[];
  ncd: { claimFreeYears: number; rate: number; amount: number };
  extras: BreakdownLine[];
  /** the net premium, before GST */
  subtotal: number;
  /** GST */
  levies: BreakdownLine[];
  totalPayable: number;
  /** the suggested broker payout; APA decides the final figure */
  commission: number;
  commissionRate: number;
  commissionBasis?: { text: string; ruleId: string };
  netToInsurer: number;
  notes?: string[];
  instalment?: { frequency: string; periodsPerYear: number; amount: number };
}

export interface QuoteOption {
  id: string;
  name: string;
  coverType: string;
  sumInsured: number;
  recommended: boolean;
  extrasKeys: string[];
  breakdown: Breakdown;
  limits: Record<string, number | string>;
  excesses: Record<string, number | string>;
  clauses?: string[];
  amendedTerms?: { kind: string; key: string | null; before: unknown; after: unknown; reason: string | null }[];
}

export interface RationaleStep {
  step: number;
  claim: string;
  ruleIds: string[];
  inputs: Record<string, unknown>;
  working: string;
  confidence: number;
}

export interface OptionWords {
  optionId: string;
  headline: string;
  whatsCovered: string[];
  whatsNotCovered: string[];
  excessExplained: string;
  whyThisOption: string;
  tradeOff: string;
  ruleIds: string[];
}

export interface QuoteWords {
  source: 'vertex' | 'fallback';
  options: OptionWords[];
  comparison: string;
  statutoryNote: string;
  nextStep: string;
  rationaleStatus?: string;
  model?: string;
}

export interface Quote {
  id: string;
  caseId: string;
  product?: ProductId;
  status: 'pending_checker' | 'issued' | 'sent_to_customer' | 'customer_approved' | 'customer_declined' | 'superseded' | 'expired';
  validUntil: string | null;
  sentAt: string | null;
  coveringNote: string | null;
  options: QuoteOption[];
  explanation: QuoteWords | null;
  customerDecision: { optionId: string | null; at: string | null; comment: string | null } | null;
  amended?: boolean;
  makerChecker?: { required: boolean; reasons: string[] };
  ruleBookVersion?: string;
  generatedAt?: string;
}

export interface ReconLine {
  line: string;
  label: string;
  model: number | null;
  engine: number;
  difference: number | null;
  agreed: boolean;
  /** differs by a rupee or two only because of where the rounding happens */
  rounding?: boolean;
}

export interface RationaleResult {
  status: 'verified' | 'differs' | 'unverified' | 'unavailable' | 'off';
  message?: string;
  reconciliation?: { status: 'agreed' | 'differs'; lines: ReconLine[]; disputed: string[]; summary: string; roundingOnly?: boolean };
  rationale?: RationaleStep[];
  assumptions?: string[];
  warnings?: string[];
  rulesNotCovered?: string[];
  rationaleStatus?: string;
  model?: string;
  latencyMs?: number;
  ruleBookVersion?: string;
  generatedAt?: string;
}

export interface Signal {
  tone: 'ok' | 'warn' | 'danger';
  title: string;
  detail: string;
  ruleIds?: string[];
}

export interface RiskFinding {
  dimension: string;
  severity: string;
  finding: string;
  evidence: string[];
  ruleIds: string[];
  implication: string;
}

export interface RiskBriefing {
  source: 'vertex' | 'fallback';
  summary: string;
  findings: RiskFinding[];
  scoring: { method: string; riskScore: number; band: string; dimensions: { dimension: string; score: number; weight: number; contribution: number; reason: string }[] } | null;
  recommendation: string | null;
  recommendationReasoning: string;
  suggestedAmendments: { field: string; currentValue: string | null; suggestedValue: string | null; reason: string; premiumImpact: string | null }[];
  informationToRequest: string[];
  makerCheckerRequired: boolean;
  makerCheckerTriggers: string[];
  positiveFactors: string[];
  questionsForUnderwriter: string[];
  confidenceInAssessment: number | null;
  limitationsOfThisAssessment: string[];
  rationaleStatus?: string;
  model?: string;
  generatedAt?: string;
}

export interface Amendments {
  loadingPct: number | null;
  loadingReason: string | null;
  excess: { key: string; value: string; reason: string | null }[];
  limits: { key: string; value: string; reason: string | null }[];
  clauses: { text: string; reason: string | null }[];
}

/** The quotes the underwriter generated (gate 4), held on the case until gate 4 is approved. */
export interface QuoteDraft {
  options: QuoteOption[];
  ruleBookVersion?: string;
  amended: boolean;
  makerChecker?: { required: boolean; reasons: string[] };
  generatedAt: string;
  generatedBy: string;
  generatedByName: string | null;
  generated: boolean;
  stale: boolean;
}

export interface UwOverview {
  draft: QuoteDraft | null;
  preview: { ok: boolean; message?: string; options: QuoteOption[]; ruleBookVersion?: string; makerChecker?: { required: boolean; reasons: string[] } };
  signals: Signal[];
  amendments: Amendments;
  quote: Quote | null;
  risk: RiskBriefing | null;
  requote: { comment: string; changes: { path: string; before: unknown; after: unknown; reason: string | null }[]; at: string } | null;
  referral: { comment: string; at: string } | null;
  assignedTo: string | null;
  assignedToId: string | null;
  thresholds: Record<string, number>;
  demoSameUserChecker: boolean;
}

export interface PoolItem {
  id: string;
  customerName: string | null;
  product: ProductId;
  subject: string | null;
  businessType: 'new_business' | 'renewal';
  status: string;
  sla: import('./caseTypes').SlaInfo;
  confidence: number | null;
  value: number;
  flags: string[];
  since: string;
  assignedTo: string | null;
  assignedToId: string | null;
  updatedAt: string;
}

export interface Pool {
  view: 'pool' | 'mine' | 'all';
  sort: string;
  items: PoolItem[];
  counts: { pool: number; mine: number; all: number };
}

export interface ChatMessage {
  id: string;
  fromUserId: string;
  fromName: string;
  fromRole: string;
  body: string;
  sentAt: string;
}

export interface RuleText {
  id: string;
  category: string;
  statement: string;
  source: string;
}

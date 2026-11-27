/** Gates (docs/07): what the server says about each of the eight, and what is blocking the open one. */
import type { StartedRun } from './caseTypes';

export interface GateChange {
  path: string | null;
  before: unknown;
  after: unknown;
  reason: string | null;
  by: string | null;
  at: string | null;
  kind?: 'correction' | 'revert' | 'confirm';
}

export interface GateRow {
  stage: number;
  name: string;
  subtitle: string;
  actor: 'broker' | 'underwriter' | 'customer';
  status: 'pending' | 'approved' | 'rejected' | 'awaiting_customer' | 'awaiting_checker';
  by: string | null;
  byName: string | null;
  at: string | null;
  comment: string | null;
  modifications: GateChange[];
  requestedItems: string[];
  history: { status: string; by: string | null; at: string | null; comment: string | null; reopenReason?: string }[];
  open: boolean;
  canDecide: boolean;
  blockers: string[];
  canReopen: boolean;
  /** gate 4: 'maker' or 'checker'; gate 5: 'broker' or 'customer' */
  phase: 'maker' | 'checker' | 'broker' | 'customer' | null;
  makerChecker: {
    required: boolean;
    reasons: string[];
    makerName?: string | null;
    checkerName?: string | null;
    maker: { by: string; at: string; decision: string; comment: string | null } | null;
    checker: { by: string; at: string; decision: string; comment: string | null; sameAsMaker: boolean } | null;
  } | null;
}

export interface GatesView {
  caseId: string;
  status: string;
  openStage: number | null;
  gates: GateRow[];
  assignedUnderwriterUserId?: string | null;
  assignedUnderwriterName?: string | null;
}

export interface GateResult {
  decision: 'approve' | 'reject';
  stage: number;
  gates: GatesView;
  run?: StartedRun;
}

/** What `PATCH /cases/{id}/extraction/fields` hands back. */
export interface FieldEditResult {
  field: import('./caseTypes').ExtractedField | null;
  mismatches: import('./caseTypes').Mismatch[];
  validation: import('./caseTypes').Validation;
  overallConfidence: number | null;
}

export interface MissingField {
  path: string;
  label: string;
  group: string;
  kind: string;
}

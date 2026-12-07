import type { Primitive } from '@/lib/caseTypes';

/** Where a value on the proposal form came from. */
export type ProposalSource =
  | { kind: 'document'; docType: string; documentId: string | null; docLabel: string; confidence: number | null; corrected: boolean; page: number | null }
  | { kind: 'intake' }
  | { kind: 'broker' }
  | { kind: 'empty' };

export interface ProposalField {
  path: string;
  label: string;
  kind: string;
  value: Primitive;
  display: string | null;
  required: boolean;
  missing: boolean;
  source: ProposalSource;
}

export interface ProposalSection {
  id: string;
  title: string;
  fields: ProposalField[];
}

export interface ProposalFormData {
  product: string;
  productLabel: string;
  businessType: string;
  sections: ProposalSection[];
  filled: number;
  requiredTotal: number;
  requiredFilled: number;
  fingerprint: string;
}

export interface ProposalView {
  caseId: string;
  form: ProposalFormData | null;
  editable: boolean;
  submitted: ProposalFormData | null;
  review: { reviewedAt: string | null; reviewedBy: string | null; stale: boolean; submittedAt: string | null; hasPdf: boolean };
}

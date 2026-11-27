import type { Primitive } from './caseTypes';
import { formatDate, formatKES, humanize } from './format';

export const CATEGORY_LABEL: Record<string, string> = {
  proposal_form: 'Proposal form', risk_note: 'Risk note', logbook: 'Registration certificate (RC)', valuation: 'Valuation report',
  anti_theft: 'Anti-theft certificate', kra_pin: 'KRA PIN / PAN card', national_id: 'National ID / Aadhaar', prior_policy: 'Prior policy',
  police_abstract: 'Police abstract', damage_photo: 'Damage photo', repair_quotation: 'Repair quotation',
  driving_licence: 'Driving licence', other: 'Other document', unreadable: 'Unreadable',
  life_proposal_form: 'Life proposal form', life_renewal_form: 'Renewal notice', medical_report: 'Medical report',
  beneficiary_form: 'Beneficiary form', bank_mandate: 'Premium mandate', address_proof: 'Address proof', purchase_bill: 'Bill of purchase',
  commercial_permit: 'Operating permit', birth_certificate: 'Birth certificate', income_proof: 'Payslips',
};

/** Which checklist item a classified document satisfies (mirrors the backend's CHECKLIST_KEY). */
export const CHECKLIST_KEY: Record<string, string> = {
  proposal_form: 'proposal_form', risk_note: 'risk_note', logbook: 'logbook', kra_pin: 'kyc_id', national_id: 'kyc_id', address_proof: 'address_proof', purchase_bill: 'purchase_bill',
  commercial_permit: 'commercial_permit', birth_certificate: 'birth_certificate', income_proof: 'income_proof',
  valuation: 'valuation', anti_theft: 'anti_theft', prior_policy: 'prior_policy', police_abstract: 'police_abstract',
  damage_photo: 'damage_photos', repair_quotation: 'repair_quotation', driving_licence: 'driving_licence',
  life_proposal_form: 'life_proposal_form', life_renewal_form: 'life_renewal_form', medical_report: 'medical_report',
  beneficiary_form: 'beneficiary_form', bank_mandate: 'bank_mandate',
};

export const docLabel = (type: string | null | undefined): string => (type ? (CATEGORY_LABEL[type] ?? type) : 'Not yet classified');

/** "gemini-3.8-flash" → "Gemini 3.8 Flash". */
export function modelLabel(model: string | null | undefined): string {
  if (!model) return 'no model';
  return model.split('-').map((p) => (/^\d/.test(p) ? p : p.charAt(0).toUpperCase() + p.slice(1))).join(' ');
}

export function formatFieldValue(value: Primitive, kind: string): string {
  if (value === null || value === '') return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (kind === 'money' && typeof value === 'number') return formatKES(value);
  if (kind === 'date' && typeof value === 'string') return formatDate(value);
  if (kind === 'enum' && typeof value === 'string') return humanize(value);
  if (typeof value === 'string' && value.startsWith('[') && value.endsWith(']')) {
    try {
      return (JSON.parse(value) as string[]).join(', ');
    } catch {
      return value;
    }
  }
  return String(value);
}

export const GROUP_LABEL: Record<string, string> = {
  customer: 'Customer', vehicle: 'Vehicle', plan: 'Plan', cover: 'Cover', drivers: 'Drivers', health: 'Health and lifestyle',
  beneficiaries: 'Beneficiaries', history: 'History', medical: 'Medical examination', premium: 'Premium', declaration: 'Declaration',
};
export const GROUP_ORDER = ['customer', 'vehicle', 'plan', 'cover', 'drivers', 'health', 'beneficiaries', 'history', 'medical', 'premium',
  'declaration'];

export function formatMinutes(min: number): string {
  const m = Math.abs(min);
  const h = Math.floor(m / 60);
  return h > 0 ? `${h}h ${String(m % 60).padStart(2, '0')}m` : `${m}m`;
}

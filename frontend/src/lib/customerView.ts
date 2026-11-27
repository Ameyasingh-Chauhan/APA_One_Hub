import type { CaseDetailData, CustomerCaseView } from './caseTypes';

/** A customer gets a reduced view of the case. Fit it to the shape the screen uses (no extraction, runs or
 *  confidence), so one component serves both portals. */
export function fromCustomerView(v: CustomerCaseView): CaseDetailData {
  return {
    case: {
      id: v.id, product: v.product, channel: 'customer_portal', businessType: v.businessType, status: v.request ? 'awaiting_customer_docs' : 'draft', stage: 1, customerId: '',
      requestedCover: { type: null, periodFrom: null, periodTo: null, sumInsured: null, extras: [] }, vehicle: {}, drivers: [],
      checklist: v.checklist.map((c) => ({ ...c, status: c.status === 'optional' ? 'not_applicable' : c.status })),
      validation: null, timeline: [], createdAt: '', updatedAt: '',
    },
    customer: { id: '', fullName: '', type: 'individual', kraPin: '', nationalId: null, email: '', phone: '', town: '' },
    organisation: v.broker ? ({ name: v.broker.name } as CaseDetailData['organisation']) : null,
    documents: v.documents.map((x) => ({
      id: x.id, caseId: v.id, originalFilename: x.originalFilename, mimeType: '', sizeBytes: x.sizeBytes, pageCount: 1, uploadedAt: x.uploadedAt,
      classifiedAs: x.classifiedAs, classificationConfidence: null, extractionStatus: 'queued',
    })),
    extraction: null, missingFields: [], quotes: [], sla: { state: 'none', remainingMinutes: null }, runs: [],
  };
}

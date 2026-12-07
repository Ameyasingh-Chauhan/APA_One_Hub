import { useState } from 'react';
import { AlertTriangle, CheckCircle2, ClipboardCheck, Download, Eye, FileSearch } from 'lucide-react';
import { DocViewer } from '@/components/policy/PolicyDocs';
import { Button, Card, EmptyState, Modal, Skeleton } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { formatDateTime } from '@/lib/format';
import type { PolicyDocLink } from '@/lib/policyTypes';
import type { ProposalView } from '@/lib/proposalTypes';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { ProposalForm } from './ProposalForm';

const pdfLink = (caseId: string): PolicyDocLink => ({ kind: 'proposal', label: 'Proposal form', url: `/api/cases/${caseId}/proposal/pdf`, generatedAt: null });

async function downloadPdf(caseId: string): Promise<void> {
  try {
    const b = await api.blob(`/cases/${caseId}/proposal/pdf`);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(b);
    a.download = `${caseId}-proposal-form.pdf`;
    a.click();
    window.setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) {
    toast.error('Could not download it', e instanceof ApiError ? e.message : 'Please try again.');
  }
}

/** Where the review stands, beside the gate: not reviewed, reviewed (with the PDF), or changed since. */
export function ProposalReviewStatus({ view, onReview, onViewPdf }: { view: ProposalView; onReview?: () => void; onViewPdf: () => void }) {
  const r = view.review;
  if (r.reviewedAt && !r.stale) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-input border border-ok bg-ok-soft px-3 py-2.5 text-small">
        <span className="flex items-center gap-2 text-fg"><CheckCircle2 size={16} className="shrink-0 text-ok" aria-hidden="true" />
          {r.submittedAt ? 'Submitted' : 'Reviewed'} by {r.reviewedBy ?? 'the broker'} on {formatDateTime(r.submittedAt ?? r.reviewedAt)}</span>
        <span className="flex gap-1.5">
          {r.hasPdf && <Button size="sm" variant="outline" leftIcon={<Eye size={14} />} onClick={onViewPdf}>View PDF</Button>}
          {r.hasPdf && <Button size="sm" variant="ghost" aria-label="Download the proposal form" onClick={() => void downloadPdf(view.caseId)}><Download size={15} /></Button>}
        </span>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-input border border-warn bg-warn-soft px-3 py-2.5 text-small">
      <span className="flex items-center gap-2 text-fg"><AlertTriangle size={16} className="shrink-0 text-warn" aria-hidden="true" />
        {r.stale ? 'The form changed after you reviewed it. Review it again before submitting.' : 'Review the completed proposal form before you submit it to the insurer.'}</span>
      {onReview && <Button size="sm" leftIcon={<ClipboardCheck size={14} />} onClick={onReview}>Review the proposal</Button>}
    </div>
  );
}

/** The proposal form for one case. The broker completes it, reviews it (which prints it), then submits at gate 3;
 *  the underwriter reads the version the broker submitted. */
export function ProposalPanel({ caseId, mode, onChanged, onViewDoc, compact = false }: {
  caseId: string;
  mode: 'broker' | 'insurer';
  onChanged?: () => void;
  onViewDoc?: (documentId: string) => void;
  compact?: boolean;
}) {
  const api_ = useApi<ProposalView>(`/cases/${encodeURIComponent(caseId)}/proposal`);
  const [reviewing, setReviewing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [pdf, setPdf] = useState<PolicyDocLink | null>(null);
  const view = api_.data;

  const refresh = async () => { await api_.refetch(); onChanged?.(); };
  const confirmReview = async () => {
    setConfirming(true);
    try {
      await api.post(`/cases/${caseId}/proposal/review`);
      toast.success('Proposal reviewed', 'It is printed and ready to submit to the insurer.');
      setReviewing(false);
      await refresh();
    } catch (e) {
      toast.error('Not reviewed yet', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setConfirming(false);
    }
  };

  if (api_.error && !view) {
    return <Card><p role="alert" className="text-small text-danger">{api_.error} <button type="button" className="font-semibold underline" onClick={() => void api_.refetch()}>Retry</button></p></Card>;
  }
  if (!view) return <Card><div className="space-y-3"><Skeleton className="h-8 w-60" /><Skeleton className="h-40" /></div></Card>;

  const form = mode === 'insurer' ? (view.submitted ?? view.form) : view.form;
  if (!form) {
    return <Card><EmptyState icon={<FileSearch size={22} />} title="No proposal form yet" body="The form is filled from the documents once they have been read." /></Card>;
  }
  const missing = form.requiredTotal - form.requiredFilled;
  const body = (
    <div className="space-y-4">
      {mode === 'broker' && (view.editable || view.review.reviewedAt) && (
        <ProposalReviewStatus view={view} onReview={view.editable ? () => setReviewing(true) : undefined} onViewPdf={() => setPdf(pdfLink(caseId))} />
      )}
      {mode === 'insurer' && (
        <div className="flex flex-wrap items-center justify-between gap-3 text-small text-fg-muted">
          <span>{view.review.submittedAt || view.review.reviewedAt
            ? <>Submitted by {view.review.reviewedBy ?? 'the broker'} on {formatDateTime(view.review.submittedAt ?? view.review.reviewedAt)}. This is the form as the broker sent it.</>
            : 'The proposal as it stands on the case.'}</span>
          {view.review.hasPdf && <span className="flex gap-1.5">
            <Button size="sm" variant="outline" leftIcon={<Eye size={14} />} onClick={() => setPdf(pdfLink(caseId))}>View PDF</Button>
            <Button size="sm" variant="ghost" aria-label="Download the proposal form" onClick={() => void downloadPdf(caseId)}><Download size={15} /></Button></span>}
        </div>
      )}
      <ProposalForm caseId={caseId} form={form} editable={mode === 'broker' && view.editable} onChanged={() => void refresh()} onViewDoc={onViewDoc} />
    </div>
  );

  return (
    <>
      {compact ? body : <Card>{body}</Card>}
      <Modal open={reviewing} onClose={() => setReviewing(false)} size="lg" title="Review the proposal form"
        description="Read it as the insurer will. Confirming prints it; you then submit it at the proposal gate."
        footer={<>
          <Button variant="outline" onClick={() => setReviewing(false)}>Keep editing</Button>
          <Button leftIcon={<ClipboardCheck size={16} />} loading={confirming} disabled={missing > 0} onClick={() => void confirmReview()}>
            {missing > 0 ? `${missing} required answer${missing === 1 ? '' : 's'} missing` : 'I have reviewed it'}</Button>
        </>}>
        <div className="max-h-[64vh] overflow-y-auto pr-1">
          {view.form && <ProposalForm caseId={caseId} form={view.form} />}
        </div>
      </Modal>
      <DocViewer doc={pdf} onClose={() => setPdf(null)} />
    </>
  );
}

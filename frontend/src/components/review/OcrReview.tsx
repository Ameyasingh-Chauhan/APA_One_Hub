import { useEffect, useMemo, useState } from 'react';
import { FileText } from 'lucide-react';
import { DocThumb } from '@/components/documents/DocThumb';
import { DocViewer } from '@/components/documents/DocViewer';
import { ConfidenceChip } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { CaseDetailData, DocRecord, ExtractedField } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { CATEGORY_LABEL, docLabel } from '@/lib/docs';
import type { FieldEditResult } from '@/lib/gateTypes';
import { toast } from '@/store/toast';
import { DocPane, type Focus } from './DocPane';
import { FieldPanel } from './FieldPanel';

/** The OCR review screen (docs/05 section 2): documents on the left, the page with highlights in the middle,
 *  the editable fields on the right, linked both ways. Used at gate 2 and again, with the proposal, at gate 3. */
/** `compact`: the review sits in a narrower panel (the underwriter's workbench, beside the case list). */
export function OcrReview({ data, onChanged, readOnly = false, compact = false }: { data: CaseDetailData; onChanged: () => void; readOnly?: boolean; compact?: boolean }) {
  const ex = data.extraction;
  const docs = useMemo(() => data.documents.filter((d) => !d.superseded), [data.documents]);
  const [docId, setDocId] = useState<string | null>(null);
  const [focus, setFocus] = useState<Focus | null>(null);
  const [viewing, setViewing] = useState<DocRecord | null>(null);

  // Open on the document that holds the most fields, so the first thing seen is useful.
  useEffect(() => {
    if (docId && docs.some((d) => d.id === docId)) return;
    const best = [...docs].sort((a, b) => (b.extraction?.fieldCount ?? 0) - (a.extraction?.fieldCount ?? 0))[0];
    setDocId(best?.id ?? null);
  }, [docs, docId]);

  if (!ex) return null;
  const doc = docs.find((d) => d.id === docId) ?? null;

  const focusField = (f: ExtractedField) => {
    setDocId(f.documentId);
    setFocus({ path: f.path, documentId: f.documentId, page: f.sourcePage ?? 1, box: f.box, verbatim: f.verbatim });
  };
  // A mismatched field is written in more than one document: show the one asked for.
  const focusSource = (f: ExtractedField, documentId: string) => {
    const s = (f.sources ?? []).find((x) => x.documentId === documentId);
    setDocId(documentId);
    setFocus({ path: f.path, documentId, page: s?.sourcePage ?? 1, box: s?.box ?? null, verbatim: s?.verbatim ?? null });
  };

  const reclassify = async (d: DocRecord, to: string) => {
    try {
      await api.patch(`/documents/${d.id}`, { classifiedAs: to });
      toast.success('Document type changed', `${d.originalFilename} is now ${docLabel(to)}`);
      onChanged();
    } catch (e) {
      toast.error('Could not change it', e instanceof ApiError ? e.message : 'Please try again.');
    }
  };

  return (
    <>
      {/* Compact (the underwriter's workbench) sits beside a case list, so below 2xl the fields drop under the document viewer
          instead of squeezing it to nothing. */}
      <div className={cn('grid gap-4', compact
        ? 'lg:auto-rows-[560px] lg:grid-cols-[200px_minmax(0,1fr)] 2xl:h-[calc(100vh-15rem)] 2xl:min-h-[560px] 2xl:auto-rows-auto 2xl:grid-cols-[220px_minmax(0,1fr)_minmax(320px,380px)]'
        // Below 2xl the document list becomes a strip across the top, so the viewer and the fields keep their width.
        : 'lg:grid-cols-[minmax(0,1fr)_minmax(340px,400px)] lg:grid-rows-[auto_max(560px,calc(100vh-15rem))] 2xl:h-[calc(100vh-15rem)] 2xl:min-h-[560px] 2xl:grid-rows-1 2xl:grid-cols-[260px_minmax(0,1fr)_minmax(360px,420px)]')}>
        {/* documents */}
        <div className={cn('flex min-h-0 flex-col overflow-hidden rounded-card border border-border bg-surface', !compact && 'lg:col-span-2 2xl:col-span-1')}>
          <p className="border-b border-border px-3 py-2.5 text-small font-semibold text-fg">Documents <span className="font-normal text-fg-subtle">{docs.length}</span></p>
          <ul className={cn('min-h-0 flex-1 space-y-2 overflow-y-auto p-2.5', !compact && 'lg:flex lg:gap-2 lg:space-y-0 lg:overflow-x-auto lg:overflow-y-hidden 2xl:block 2xl:space-y-2 2xl:overflow-y-auto 2xl:overflow-x-hidden')} aria-label="Documents">
            {docs.map((d) => (
              <li key={d.id} className={cn(!compact && 'lg:w-64 lg:shrink-0 2xl:w-auto')}>
                <div className={cn('rounded-input border p-2 transition-colors duration-150', d.id === docId ? 'border-primary bg-primary-soft' : 'border-border hover:bg-surface-2')}>
                  <button type="button" onClick={() => { setDocId(d.id); setFocus(null); }} className="flex w-full gap-2.5 text-left" aria-pressed={d.id === docId}>
                    <DocThumb docId={d.id} className="h-16 w-12 shrink-0" />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-small font-semibold text-fg" title={d.originalFilename}>{d.originalFilename}</span>
                      <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-caption text-fg-subtle">
                        {d.extraction?.avgConfidence != null && <ConfidenceChip value={d.extraction.avgConfidence} />}
                        {d.pageCount} p{d.extraction ? ` · ${d.extraction.fieldCount} fields` : ''}
                      </span>
                    </span>
                  </button>
                  {!readOnly && (
                    <label className="mt-1.5 block">
                      <span className="sr-only">What is {d.originalFilename}?</span>
                      <select value={d.classifiedAs ?? ''} onChange={(e) => void reclassify(d, e.target.value)}
                        className="h-8 w-full rounded-input border border-border bg-surface px-2 text-caption text-fg">
                        {Object.entries(CATEGORY_LABEL).filter(([k]) => k !== 'unreadable').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                      </select>
                    </label>
                  )}
                  {(d.documentIssue || d.completenessIssue) && <p title={d.documentIssue ?? d.completenessIssue ?? ''} className={cn('mt-1.5 text-caption text-warn', !compact && 'lg:line-clamp-2 2xl:line-clamp-none')}>{d.documentIssue ?? d.completenessIssue}</p>}
                </div>
              </li>
            ))}
            {docs.length === 0 && <li className="p-4 text-center text-small text-fg-subtle"><FileText className="mx-auto mb-1" size={18} aria-hidden="true" />No documents</li>}
          </ul>
        </div>

        <DocPane doc={doc} fields={ex.fields} focus={focus} onFocus={focusField} onOpenFull={() => doc && setViewing(doc)} />

        <div className={cn('min-h-0 min-w-0', compact && 'lg:col-span-2 2xl:col-span-1')}>
          <FieldPanel caseId={data.case.id} extraction={ex} validation={data.case.validation} missing={data.missingFields} docs={docs}
            focusPath={focus?.path ?? null} onFocusField={focusField} onFocusSource={focusSource} readOnly={readOnly}
            onChanged={(_r: FieldEditResult) => onChanged()} />
        </div>
      </div>
      <DocViewer doc={viewing} onClose={() => setViewing(null)} />
    </>
  );
}

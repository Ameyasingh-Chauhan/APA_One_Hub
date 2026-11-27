import { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, FileQuestion, Maximize2, ZoomIn, ZoomOut } from 'lucide-react';
import { Button, Skeleton, confidenceBand } from '@/components/ui';
import type { DocRecord, ExtractedField } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { docLabel } from '@/lib/docs';
import { useBlobUrl } from '@/lib/useBlobUrl';

export interface Focus {
  path: string;
  documentId: string;
  page: number;
  /** [ymin, xmin, ymax, xmax] on a 0 to 1000 scale, or null when the model was not sure where it is */
  box: number[] | null;
  verbatim: string | null;
}

const TONE = {
  high: 'border-ok',
  review: 'border-warn',
  low: 'border-danger',
} as const;

/** The centre column: the page as an image with a box drawn over every value read from it. The box of the field
 *  being looked at is solid and scrolled into view; clicking any box makes that field the one being looked at.
 *  This two-way link (field to page, page to field) is how a person checks a reading at a glance. */
export function DocPane({ doc, fields, focus, onFocus, onOpenFull }: {
  doc: DocRecord | null;
  fields: ExtractedField[];
  focus: Focus | null;
  onFocus: (f: ExtractedField) => void;
  onOpenFull: () => void;
}) {
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState(1);
  const hit = useRef<HTMLButtonElement | null>(null);
  const scroller = useRef<HTMLDivElement>(null);

  // Follow the field being looked at: its document, its page.
  useEffect(() => {
    if (focus && doc && focus.documentId === doc.id) setPage(Math.max(1, focus.page));
  }, [focus, doc]);
  useEffect(() => setPage(1), [doc?.id]);

  const { url, error } = useBlobUrl(doc ? `/documents/${doc.id}/pages/${page}` : null);

  const onPage = useMemo(
    () => (doc ? fields.filter((f) => f.box && f.documentId === doc.id && (f.sourcePage ?? 1) === page) : []),
    [fields, doc, page],
  );
  // For a mismatched field, the other documents' readings are listed on the field row; here only this document's.
  useEffect(() => {
    hit.current?.scrollIntoView({ block: 'center', inline: 'center', behavior: 'smooth' });
  }, [focus?.path, focus?.documentId, page, url]);

  if (!doc) {
    return <div className="grid h-full min-h-[420px] place-items-center rounded-card border border-dashed border-border-strong text-small text-fg-subtle">Choose a document on the left.</div>;
  }
  const pages = Math.max(1, doc.pageCount || 1);
  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden rounded-card border border-border bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2">
        <div className="min-w-0">
          <p className="truncate text-small font-semibold text-fg" title={doc.originalFilename}>{doc.originalFilename}</p>
          <p className="text-caption text-fg-subtle">{docLabel(doc.classifiedAs)}</p>
        </div>
        <div className="flex flex-wrap items-center gap-1">
          <Button variant="ghost" size="sm" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}><ChevronLeft size={16} /></Button>
          <span className="tabular min-w-[64px] whitespace-nowrap text-center text-small text-fg-muted" aria-live="polite">Page {page} of {pages}</span>
          <Button variant="ghost" size="sm" aria-label="Next page" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}><ChevronRight size={16} /></Button>
          <span className="mx-1 h-5 w-px bg-border" aria-hidden="true" />
          <Button variant="ghost" size="sm" aria-label="Zoom out" disabled={zoom <= 0.6} onClick={() => setZoom((z) => Math.max(0.6, +(z - 0.2).toFixed(1)))}><ZoomOut size={16} /></Button>
          <span className="tabular w-10 text-center text-caption text-fg-subtle">{Math.round(zoom * 100)}%</span>
          <Button variant="ghost" size="sm" aria-label="Zoom in" disabled={zoom >= 2.4} onClick={() => setZoom((z) => Math.min(2.4, +(z + 0.2).toFixed(1)))}><ZoomIn size={16} /></Button>
          <Button variant="ghost" size="sm" aria-label="Fit to width" onClick={() => setZoom(1)}><Maximize2 size={15} /></Button>
        </div>
      </div>
      <div ref={scroller} className="min-h-0 flex-1 overflow-auto bg-surface-2 p-3">
        {error ? (
          <div className="grid min-h-[320px] place-items-center text-center">
            <div>
              <FileQuestion size={28} className="mx-auto text-fg-subtle" aria-hidden="true" />
              <p className="mt-2 text-small text-fg-muted">This file can't be drawn page by page here.</p>
              <Button className="mt-3" variant="outline" size="sm" onClick={onOpenFull}>Open the document</Button>
            </div>
          </div>
        ) : !url ? <Skeleton className="h-[480px] w-full" /> : (
          <div className="relative mx-auto" style={{ width: `${zoom * 100}%` }}>
            <img src={url} alt={`${docLabel(doc.classifiedAs)}, page ${page}`} className="block w-full select-none rounded-sm border border-border bg-white shadow-sm" draggable={false} />
            {onPage.map((f) => {
              const b = f.box as number[];
              const on = focus?.path === f.path && focus.documentId === doc.id;
              const band = confidenceBand(f.confidence);
              return (
                <button key={f.path} type="button" ref={on ? hit : undefined} onClick={() => onFocus(f)}
                  aria-label={`${f.label}: ${String(f.value ?? '')}`} title={`${f.label} · ${Math.round(f.confidence * 100)}%`}
                  className={cn('absolute rounded-[3px] border transition-[background-color,box-shadow,border-color] duration-150',
                    on ? 'z-[2] border-2 border-primary bg-[color-mix(in_srgb,var(--primary)_22%,transparent)] shadow-[0_0_0_3px_color-mix(in_srgb,var(--primary)_28%,transparent)]'
                      : cn('z-[1] hover:bg-[color-mix(in_srgb,var(--primary)_14%,transparent)]', TONE[band], band === 'high' ? 'border-transparent hover:border-ok' : 'border-dashed'))}
                  style={{ top: `${(b[0] ?? 0) / 10}%`, left: `${(b[1] ?? 0) / 10}%`, height: `${((b[2] ?? 0) - (b[0] ?? 0)) / 10}%`, width: `${((b[3] ?? 0) - (b[1] ?? 0)) / 10}%` }} />
              );
            })}
          </div>
        )}
      </div>
      {focus && focus.documentId === doc.id && (
        <p className="border-t border-border bg-surface px-3 py-2 text-caption text-fg-muted" role="status">
          {focus.box ? <>Reading: <span className="font-mono text-fg">{focus.verbatim ?? ''}</span></> : 'This value was read, but its position on the page is not known.'}
        </p>
      )}
    </div>
  );
}

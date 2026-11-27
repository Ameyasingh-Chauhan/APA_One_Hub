import { AlertTriangle, ChevronRight, RotateCcw, Sparkles } from 'lucide-react';
import { Badge, Button, ConfidenceChip } from '@/components/ui';
import { cn } from '@/lib/cn';
import type { ExtractedField, Extraction, Mismatch } from '@/lib/caseTypes';
import { docLabel, formatFieldValue, GROUP_LABEL, GROUP_ORDER, modelLabel } from '@/lib/docs';

export function FallbackBanner({ extraction, onRetry, retrying }: { extraction: Extraction; onRetry?: () => void; retrying?: boolean }) {
  if (extraction.source !== 'fallback' && !extraction.partialFallback) return null;
  const partial = extraction.partialFallback;
  return (
    <div role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-warn bg-warn-soft p-4">
      <div className="flex items-start gap-3">
        <AlertTriangle size={20} className="mt-0.5 shrink-0 text-warn" aria-hidden="true" />
        <div>
          <p className="font-semibold text-fg">Extracted in fallback mode: AI extraction unavailable</p>
          <p className="mt-0.5 text-small text-fg-muted">
            {partial ? `${extraction.fallbackDocuments.length} document(s) were` : 'These values were'} filled in from the case record and file names at
            55% confidence, not read by AI. Check every field, or retry with AI.
          </p>
        </div>
      </div>
      {onRetry && <Button size="sm" onClick={onRetry} loading={retrying} leftIcon={<RotateCcw size={14} />}>Retry with AI</Button>}
    </div>
  );
}

export function MismatchStrip({ mismatches }: { mismatches: Mismatch[] }) {
  if (mismatches.length === 0) return null;
  return (
    <ul className="space-y-3" aria-label="Fields that differ between documents">
      {mismatches.map((m) => (
        <li key={m.field} className="rounded-card border border-warn bg-warn-soft p-4">
          <p className="flex flex-wrap items-center gap-2 font-semibold text-fg">
            <AlertTriangle size={16} className="text-warn" aria-hidden="true" />{m.label}
            <Badge tone="warn">{m.status === 'transcription' ? 'Look-alike character' : m.status === 'substantive' ? 'Documents disagree' : m.status.replace('_', ' ')}</Badge>
          </p>
          <ul className="mt-2 grid gap-1.5 sm:grid-cols-2">
            {m.values.map((v) => (
              <li key={v.documentId} className="rounded-input border border-border bg-surface px-3 py-2">
                <span className="block text-caption text-fg-subtle">{docLabel(v.docType)} · {Math.round(v.confidence * 100)}%</span>
                <span className={cn('font-mono text-small', v.documentId === m.suggestedFrom && 'font-semibold')}>{String(v.value ?? '—')}</span>
                {v.documentId === m.suggestedFrom && <span className="ml-2 text-caption text-ok">suggested</span>}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-small text-fg-muted">{m.reasoning}</p>
          {m.ruleIds.length > 0 && (
            <p className="mt-1 flex flex-wrap gap-1.5 text-caption text-fg-subtle">Rules: {m.ruleIds.map((r) => <code key={r} className="rounded bg-surface-2 px-1.5 py-0.5 font-mono">{r}</code>)}</p>
          )}
        </li>
      ))}
    </ul>
  );
}

function FieldRow({ f }: { f: ExtractedField }) {
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2.5">
      <span className="w-full text-small text-fg-muted sm:w-52 sm:shrink-0">{f.label}</span>
      <span className={cn('min-w-0 flex-1 break-words text-body text-fg', f.kind === 'money' && 'tabular')}>
        {formatFieldValue(f.value, f.kind)}
        {f.verbatim && f.verbatim !== String(f.value) && <span className="ml-2 text-caption text-fg-subtle">read as “{f.verbatim}”</span>}
      </span>
      {f.needsConfirmation && <Badge tone="warn">Confirm</Badge>}
      <span className="hidden text-caption text-fg-subtle md:inline">{docLabel(f.docType)}{f.sourcePage ? ` · p${f.sourcePage}` : ''}</span>
      <ConfidenceChip value={f.confidence} />
    </li>
  );
}

/** Read-only grouped fields with the confidence heatmap. (The editable review screen is Phase 4.) */
export function ExtractedFields({ extraction }: { extraction: Extraction }) {
  const groups = GROUP_ORDER.map((g) => ({ g, fields: extraction.fields.filter((f) => f.group === g) })).filter((x) => x.fields.length > 0);
  return (
    <div className="space-y-3">
      {groups.map(({ g, fields }) => (
        <details key={g} open={g === 'customer' || g === 'vehicle' || g === 'cover' || g === 'plan'} className="group overflow-hidden rounded-card border border-border bg-surface">
          <summary className="flex cursor-pointer list-none items-center gap-2 bg-surface-2 px-4 py-2.5 text-small font-semibold text-fg">
            <ChevronRight size={16} className="transition-transform duration-200 group-open:rotate-90" aria-hidden="true" />
            {GROUP_LABEL[g]}<span className="font-normal text-fg-subtle">{fields.length} fields</span>
          </summary>
          <ul className="divide-y divide-border">{fields.map((f) => <FieldRow key={f.path} f={f} />)}</ul>
        </details>
      ))}
    </div>
  );
}

export function ExtractionSummary({ extraction, review, blocking }: { extraction: Extraction; review: number; blocking: number }) {
  return (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-small text-fg-muted">
      <span><strong className="tabular text-fg">{extraction.fields.length}</strong> fields</span>
      <span>· overall confidence <strong className="tabular text-fg">{Math.round(extraction.overallConfidence * 100)}%</strong></span>
      <span>· <strong className={cn('tabular', review + blocking > 0 ? 'text-warn' : 'text-fg')}>{review + blocking}</strong> need review</span>
      <span>· <strong className={cn('tabular', extraction.mismatches.length ? 'text-warn' : 'text-fg')}>{extraction.mismatches.length}</strong> mismatch{extraction.mismatches.length === 1 ? '' : 'es'}</span>
      <span className="inline-flex items-center gap-1 text-fg-subtle"><Sparkles size={13} aria-hidden="true" />{modelLabel(extraction.model)}{extraction.crossCheck?.judged?.length ? `, judged ${extraction.crossCheck.judged.length}` : ''}</span>
    </p>
  );
}

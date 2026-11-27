import type { ReactNode } from 'react';
import { AlertTriangle, CheckCircle2, RotateCcw } from 'lucide-react';
import { Badge, Button } from '@/components/ui';
import { docLabel, modelLabel } from '@/lib/docs';

type R = Record<string, unknown>;

/** The result panel that slides up when extraction completes (docs/02 §7 D). */
export function ExtractionResult({ result, actions, onRetryAi, retrying }: { result: R; actions?: ReactNode; onRetryAi?: () => void; retrying?: boolean }) {
  const n = result.fieldCount as number;
  const docs = result.documentCount as number;
  const secs = Math.max(1, Math.round((result.durationMs as number) / 1000));
  const conf = Math.round((result.overallConfidence as number) * 100);
  const fallback = result.source === 'fallback';
  const mismatches = result.mismatches as number;
  const review = result.needingReview as number;
  const missing = (result.missingItems as string[]) ?? [];
  const judged = result.crossCheckSource === 'vertex';
  return (
    <div>
      <p className="flex items-center gap-2 text-h3 font-semibold text-fg">
        {fallback ? <AlertTriangle size={20} className="text-warn" aria-hidden="true" /> : <CheckCircle2 size={20} className="text-ok" aria-hidden="true" />}
        {fallback ? 'Filled in' : 'Extracted'} {n} fields from {docs} document{docs === 1 ? '' : 's'} in {secs} s
      </p>
      <p className="mt-1 text-small text-fg-muted">
        {fallback ? 'Fallback extractor' : modelLabel(result.model as string)} · {conf}% overall confidence
        {fallback ? ' · not cross-checked' : judged ? ' · cross-checked by Gemini with cited rules' : ' · cross-checked by rules'}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        {fallback ? <Badge tone="warn" dot>Not read by AI</Badge> : <Badge tone={mismatches ? 'warn' : 'ok'} dot>{mismatches ? `${mismatches} to confirm` : 'Documents agree'}</Badge>}
        <Badge tone={review ? 'warn' : 'ok'} dot>{review ? `${review} field${review === 1 ? '' : 's'} to review` : 'Confidence is high'}</Badge>
        {missing.length > 0 && <Badge tone="danger" dot>Missing: {missing.map(docLabel).join(', ')}</Badge>}
      </div>
      {fallback && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-input border border-warn bg-surface p-3">
          <p className="flex items-center gap-2 text-small text-fg"><AlertTriangle size={16} className="text-warn" aria-hidden="true" />Extracted in fallback mode: AI extraction unavailable.</p>
          {onRetryAi && <Button size="sm" onClick={onRetryAi} loading={retrying} leftIcon={<RotateCcw size={14} />}>Retry with AI</Button>}
        </div>
      )}
      {actions && <div className="mt-4 flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

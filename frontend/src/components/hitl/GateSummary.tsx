import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import { ProgressBar } from '@/components/ui';
import type { CaseDetailData } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { docLabel } from '@/lib/docs';

function Tile({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: 'ok' | 'warn' }) {
  return (
    <div className="rounded-input border border-border bg-surface-2 px-3 py-2.5">
      <p className="text-caption text-fg-subtle">{label}</p>
      <p className={cn('tabular text-h3 font-semibold', tone === 'warn' ? 'text-warn' : tone === 'ok' ? 'text-ok' : 'text-fg')}>{value}</p>
      {sub && <p className="text-caption text-fg-subtle">{sub}</p>}
    </div>
  );
}

/** What a person is deciding on, in numbers, beside the Approve button: at OCR review, how clean the reading is;
 *  at the proposal gate, whether the pack has everything the insurer needs. The server's blockers (shown by the gate)
 *  decide whether Approve is allowed; this only helps the human see why. */
export function GateSummary({ data, stage }: { data: CaseDetailData; stage: 1 | 2 | 3 }) {
  const c = data.case;
  const v = c.validation;
  const ex = data.extraction;
  const present = c.checklist.filter((i) => i.required && i.status === 'present').length;
  const required = c.checklist.filter((i) => i.required).length;
  const rules = (v?.businessRules ?? []).filter((r) => r.severity !== 'info');
  const passed = rules.filter((r) => r.pass === true).length;
  const edits = ex?.fields.filter((f) => f.corrected).length ?? 0;
  const openMis = ex?.mismatches.filter((m) => !m.resolved).length ?? 0;
  const missingDocs = c.checklist.filter((i) => i.required && i.status !== 'present');

  if (stage === 1) {
    return (
      <div>
        <ProgressBar value={required ? present / required : 1} label="Required documents present" />
        <p className="mt-2 text-small text-fg-muted">{present} of {required} required documents are here
          {missingDocs.length > 0 && <>. Missing: {missingDocs.map((m) => m.label.replace(/ \(.*\)$/, '')).join(', ')}.</>}
          {' '}You can read what you have now and ask for the rest later.</p>
      </div>
    );
  }
  if (!v || !ex) return null;
  return (
    <div className="space-y-3">
      <div className="grid gap-2 sm:grid-cols-4">
        <Tile label="Fields complete" value={`${Math.round((v.completeness ?? 0) * 100)}%`} tone={(v.completeness ?? 0) >= 1 ? 'ok' : 'warn'} />
        <Tile label="Rules passed" value={`${passed} / ${rules.length}`} tone={passed === rules.length ? 'ok' : 'warn'} />
        <Tile label="Mismatches open" value={String(openMis)} tone={openMis ? 'warn' : 'ok'} />
        <Tile label="Changed by hand" value={String(edits)} sub={edits ? 'recorded on this gate' : undefined} />
      </div>
      {stage === 3 && (
        <p className="flex items-start gap-2 text-small text-fg-muted">
          {v.mandatoryFieldsMissing.length === 0 && missingDocs.length === 0
            ? <><CheckCircle2 size={16} className="mt-0.5 shrink-0 text-ok" aria-hidden="true" />The pack has every field and document the insurer asks for. It goes to the underwriter with the documents, the verified data and the mismatch history. There is no price yet: the insurer sets it.</>
            : <><AlertTriangle size={16} className="mt-0.5 shrink-0 text-warn" aria-hidden="true" />Still needed by the insurer: {[...data.missingFields.map((m) => m.label), ...missingDocs.map((m) => docLabel(m.key))].join(', ')}.</>}
        </p>
      )}
    </div>
  );
}

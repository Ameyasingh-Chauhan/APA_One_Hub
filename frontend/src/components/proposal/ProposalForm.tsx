import { useEffect, useState } from 'react';
import { AlertTriangle, Check, FileText, PenLine, UserRound } from 'lucide-react';
import { ProgressBar, Spinner } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { Primitive } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { formatDate, formatINR } from '@/lib/format';
import type { ProposalField, ProposalFormData } from '@/lib/proposalTypes';
import { toast } from '@/store/toast';

/** Choices for the fields the insurer asks as a pick-list. Anything else is typed. */
const CHOICES: Record<string, [string, string][]> = {
  'cover.type': [['comprehensive', 'Comprehensive'], ['own_damage', 'Own damage only'], ['third_party', 'Third party only']],
  'vehicle.vehicleType': [['two_wheeler', 'Two wheeler'], ['three_wheeler', 'Three wheeler'], ['four_wheeler', 'Four wheeler (private)'],
    ['commercial', 'Commercial vehicle'], ['psv', 'Passenger vehicle (PSV)']],
  'life.planType': [['term', 'Term life'], ['whole_life', 'Whole life'], ['endowment', 'Endowment'], ['education', 'Education plan'], ['funeral', 'Funeral cover']],
};

export function formatProposalValue(f: Pick<ProposalField, 'value' | 'display' | 'kind'>): string {
  if (f.value === null || f.value === undefined || f.value === '') return '—';
  if (f.display) return f.display;
  if (f.kind === 'money' && typeof f.value === 'number') return formatINR(f.value);
  if (f.kind === 'date' && typeof f.value === 'string' && /^\d{4}-\d{2}-\d{2}/.test(f.value)) return formatDate(f.value);
  if (typeof f.value === 'boolean') return f.value ? 'Yes' : 'No';
  return String(f.value);
}

function Source({ f, onViewDoc }: { f: ProposalField; onViewDoc?: (documentId: string) => void }) {
  const s = f.source;
  if (s.kind === 'document') {
    const label = <>{s.docLabel}{s.confidence !== null ? ` · ${Math.round(s.confidence * 100)}%` : ''}{s.corrected ? ' · corrected' : ''}</>;
    return (
      <span className="inline-flex items-center gap-1 text-caption text-fg-subtle"><FileText size={12} aria-hidden="true" />
        {onViewDoc && s.documentId ? <button type="button" className="underline-offset-2 hover:text-fg hover:underline" onClick={() => onViewDoc(s.documentId as string)}>{label}</button> : label}
      </span>
    );
  }
  if (s.kind === 'intake') return <span className="inline-flex items-center gap-1 text-caption text-fg-subtle"><UserRound size={12} aria-hidden="true" />Declared on the application</span>;
  if (s.kind === 'broker') return <span className="inline-flex items-center gap-1 text-caption text-fg-subtle"><PenLine size={12} aria-hidden="true" />Entered by the broker</span>;
  return f.required ? <span className="inline-flex items-center gap-1 text-caption text-danger"><AlertTriangle size={12} aria-hidden="true" />Required by the insurer</span> : null;
}

const inputValue = (f: ProposalField): string => {
  if (f.value === null || f.value === undefined) return '';
  if (typeof f.value === 'boolean') return f.value ? 'true' : 'false';
  if (f.kind === 'date' && typeof f.value === 'string') return f.value.slice(0, 10);
  return String(f.value);
};

/** One answer on the form, editable in place: saved the moment the broker leaves the box, as a correction to the extracted data. */
function EditableValue({ caseId, f, onSaved }: { caseId: string; f: ProposalField; onSaved: () => void }) {
  const initial = inputValue(f);
  const [value, setValue] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  useEffect(() => setValue(initial), [initial]);
  useEffect(() => {
    if (!saved) return;
    const t = window.setTimeout(() => setSaved(false), 1400);
    return () => window.clearTimeout(t);
  }, [saved]);

  const save = async (next: string) => {
    if (next === initial || next.trim() === '') { if (next.trim() === '') setValue(initial); return; }
    setBusy(true);
    try {
      const body: Primitive = f.kind === 'bool' ? next === 'true' : next.trim();
      await api.patch(`/cases/${caseId}/extraction/fields`, { path: f.path, value: body, reason: 'Completed on the proposal form' });
      setSaved(true);
      onSaved();
    } catch (e) {
      setValue(initial);
      toast.error(`${f.label} was not saved`, e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBusy(false);
    }
  };
  const cls = cn('h-9 w-full rounded-input border bg-surface px-2.5 text-small text-fg transition-shadow focus:border-ring focus:outline-none',
    f.missing && !value ? 'border-danger' : 'border-border-strong', saved && 'ring-2 ring-ok');
  const choices = CHOICES[f.path];
  return (
    <div className="relative">
      {f.kind === 'bool' || choices ? (
        <select aria-label={f.label} value={value} disabled={busy} className={cls} onChange={(e) => { setValue(e.target.value); void save(e.target.value); }}>
          <option value="">—</option>
          {(choices ?? [['true', 'Yes'], ['false', 'No']]).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
      ) : (
        <input aria-label={f.label} value={value} disabled={busy} type={f.kind === 'date' ? 'date' : 'text'}
          inputMode={f.kind === 'money' || f.kind === 'int' ? 'numeric' : undefined} className={cls}
          onChange={(e) => setValue(e.target.value)} onBlur={(e) => void save(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); }} />
      )}
      <span className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2" aria-live="polite">
        {busy ? <Spinner size={13} /> : saved ? <Check size={14} className="text-ok" aria-label="Saved" /> : null}
      </span>
    </div>
  );
}

/** The insurer's proposal form, filled from the verified data. The broker completes it (editable); the underwriter reads it. */
export function ProposalForm({ caseId, form, editable = false, onChanged, onViewDoc }: {
  caseId: string;
  form: ProposalFormData;
  editable?: boolean;
  onChanged?: () => void;
  onViewDoc?: (documentId: string) => void;
}) {
  const missing = form.requiredTotal - form.requiredFilled;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-caption font-semibold uppercase tracking-wide text-fg-subtle">{form.productLabel} insurance · {form.businessType === 'renewal' ? 'Renewal' : 'New business'}</p>
          <h3 className="text-h3 font-semibold text-fg">Proposal form</h3>
        </div>
        <div className="w-full max-w-xs">
          <ProgressBar value={form.requiredTotal ? form.requiredFilled / form.requiredTotal : 1}
            label={missing ? `${missing} required answer${missing === 1 ? '' : 's'} still needed` : 'Every required answer is filled'} />
        </div>
      </div>
      {form.sections.map((s) => (
        <section key={s.id} aria-labelledby={`pf-${s.id}`}>
          <h4 id={`pf-${s.id}`} className="mb-2 border-b border-border pb-1.5 text-small font-semibold text-fg">{s.title}</h4>
          <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2 xl:grid-cols-3">
            {s.fields.map((f) => (
              <div key={f.path} className="min-w-0">
                <dt className="mb-0.5 text-caption text-fg-subtle">{f.label}{f.required && <span className="text-danger" aria-label="required"> *</span>}</dt>
                <dd className="min-w-0">
                  {editable ? <EditableValue caseId={caseId} f={f} onSaved={() => onChanged?.()} />
                    : <span className={cn('block break-words text-body', f.value === null || f.value === '' ? 'text-fg-subtle' : 'font-medium text-fg')}>{formatProposalValue(f)}</span>}
                  <span className="mt-0.5 block"><Source f={f} onViewDoc={onViewDoc} /></span>
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
      <p className="text-caption text-fg-subtle"><span className="text-danger">*</span> Required by the insurer. There is no price on the proposal: the insurer sets it after underwriting.</p>
    </div>
  );
}

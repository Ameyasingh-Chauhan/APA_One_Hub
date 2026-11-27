import { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronRight, CircleDot, Pencil, RotateCcw, Sparkles, XCircle } from 'lucide-react';
import { Badge, Button, ConfidenceChip, Spinner, confidenceBand } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { DocRecord, ExtractedField, Extraction, Mismatch, Primitive, Validation } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { docLabel, GROUP_LABEL, GROUP_ORDER, modelLabel } from '@/lib/docs';
import type { FieldEditResult, MissingField } from '@/lib/gateTypes';
import { toast } from '@/store/toast';

type RowKind = 'field' | 'missing';
interface Row {
  kind: RowKind;
  path: string;
  label: string;
  group: string;
  fieldKind: string;
  field?: ExtractedField;
}

const asText = (v: Primitive | undefined): string => (v === null || v === undefined ? '' : typeof v === 'boolean' ? (v ? 'true' : 'false') : String(v));

/** The right column: every field, grouped, with its confidence, an input you can change, where it was read from,
 *  and, where two documents disagree, one button per document to say which is right. Every change is saved the
 *  moment you leave the box; nothing waits for a Submit. */
export function FieldPanel({ caseId, extraction, validation, missing, docs, focusPath, onFocusField, onFocusSource, onChanged, readOnly = false }: {
  caseId: string;
  extraction: Extraction;
  validation: Validation | null;
  missing: MissingField[];
  docs: DocRecord[];
  focusPath: string | null;
  onFocusField: (f: ExtractedField) => void;
  onFocusSource: (f: ExtractedField, documentId: string) => void;
  onChanged: (r: FieldEditResult) => void;
  readOnly?: boolean;
}) {
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const list = useRef<HTMLDivElement>(null);
  const jumped = useRef(-1);

  const byDoc = useMemo(() => Object.fromEntries(docs.map((d) => [d.id, d])), [docs]);
  const mismatchBy = useMemo(() => Object.fromEntries(extraction.mismatches.map((m) => [m.field, m])), [extraction.mismatches]);
  const rows: Row[] = useMemo(() => {
    const have = extraction.fields.map((f): Row => ({ kind: 'field', path: f.path, label: f.label, group: f.group, fieldKind: f.kind, field: f }));
    const gone = missing.filter((m) => !extraction.fields.some((f) => f.path === m.path))
      .map((m): Row => ({ kind: 'missing', path: m.path, label: m.label, group: m.group, fieldKind: m.kind }));
    return [...have, ...gone];
  }, [extraction.fields, missing]);
  const groups = GROUP_ORDER.map((g) => ({ g, rows: rows.filter((r) => r.group === g) })).filter((x) => x.rows.length > 0);

  const reviewSet = new Set(validation?.lowConfidence?.review ?? []);
  const blockSet = new Set(validation?.lowConfidence?.block ?? []);
  const issues = useMemo(() => rows.filter((r) =>
    r.kind === 'missing' || (mismatchBy[r.path] && !mismatchBy[r.path]?.resolved) || reviewSet.has(r.path) || blockSet.has(r.path)).map((r) => r.path),
  // eslint-disable-next-line react-hooks/exhaustive-deps
  [rows, mismatchBy, validation]);
  const openMismatches = extraction.mismatches.filter((m) => !m.resolved).length;

  const jump = () => {
    if (issues.length === 0) return;
    jumped.current = (jumped.current + 1) % issues.length;
    const path = issues[jumped.current] as string;
    const row = rows.find((r) => r.path === path);
    if (row) {
      setOpen((o) => ({ ...o, [row.group]: true }));
      if (row.field) onFocusField(row.field);
      window.setTimeout(() => list.current?.querySelector(`[data-path="${CSS.escape(path)}"]`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }), 60);
    }
  };

  useEffect(() => {
    if (!focusPath) return;
    const row = rows.find((r) => r.path === focusPath);
    if (row) setOpen((o) => (o[row.group] === false ? { ...o, [row.group]: true } : o));
    list.current?.querySelector(`[data-path="${CSS.escape(focusPath)}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [focusPath, rows]);

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden rounded-card border border-border bg-surface">
      {/* sticky summary */}
      <div className="border-b border-border bg-surface px-4 py-3">
        <dl className="grid grid-cols-4 gap-1.5" aria-label="Extraction summary">
          {([
            [String(extraction.fields.length), 'Fields', 'text-fg'],
            [`${Math.round(extraction.overallConfidence * 100)}%`, 'Overall', 'text-fg'],
            [String(issues.length), issues.length === 1 ? 'Needs a look' : 'Need a look', issues.length ? 'text-warn' : 'text-ok'],
            [String(openMismatches), openMismatches === 1 ? 'Mismatch' : 'Mismatches', openMismatches ? 'text-warn' : 'text-ok'],
          ] as const).map(([v, label, tone]) => (
            <div key={label} className="min-w-0 rounded-input bg-surface-2 px-2 py-1.5 text-center">
              <dd className={cn('tabular text-body font-semibold leading-tight', tone)}>{v}</dd>
              <dt className="truncate text-caption text-fg-subtle" title={label}>{label}</dt>
            </div>
          ))}
        </dl>
        <div className="mt-2 flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1 text-caption text-fg-subtle"><Sparkles size={12} aria-hidden="true" />{modelLabel(extraction.model)}</span>
          <Button size="sm" variant={issues.length ? 'primary' : 'outline'} disabled={issues.length === 0} onClick={jump} rightIcon={<ChevronRight size={14} />}>
            {issues.length ? 'Jump to next issue' : 'Nothing to check'}
          </Button>
        </div>
      </div>

      <div ref={list} className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3">
        {groups.map(({ g, rows: gr }) => {
          const attention = gr.filter((r) => issues.includes(r.path)).length;
          return (
            <details key={g} open={open[g] ?? (attention > 0 || ['customer', 'vehicle', 'plan', 'cover'].includes(g))}
              onToggle={(e) => setOpen((o) => ({ ...o, [g]: (e.target as HTMLDetailsElement).open }))}
              className="group overflow-hidden rounded-card border border-border">
              <summary className="flex cursor-pointer list-none items-center gap-2 bg-surface-2 px-3 py-2 text-small font-semibold text-fg">
                <ChevronRight size={15} className="transition-transform duration-200 group-open:rotate-90" aria-hidden="true" />
                {GROUP_LABEL[g] ?? g}
                <span className="font-normal text-fg-subtle">{gr.length}</span>
                {attention > 0 && <Badge tone="warn" className="ml-auto">{attention} to check</Badge>}
              </summary>
              <ul className="divide-y divide-border">
                {gr.map((r) => (
                  <FieldRow key={r.path} caseId={caseId} row={r} mismatch={mismatchBy[r.path]} byDoc={byDoc} focused={focusPath === r.path}
                    needs={reviewSet.has(r.path) ? 'review' : blockSet.has(r.path) ? 'block' : null} readOnly={readOnly}
                    onFocus={() => r.field && onFocusField(r.field)} onFocusSource={(docId) => r.field && onFocusSource(r.field, docId)} onChanged={onChanged} />
                ))}
              </ul>
            </details>
          );
        })}
      </div>
    </div>
  );
}

function FieldRow({ caseId, row, mismatch, byDoc, focused, needs, readOnly, onFocus, onFocusSource, onChanged }: {
  caseId: string;
  row: Row;
  mismatch: Mismatch | undefined;
  byDoc: Record<string, DocRecord>;
  focused: boolean;
  needs: 'review' | 'block' | null;
  readOnly: boolean;
  onFocus: () => void;
  onFocusSource: (documentId: string) => void;
  onChanged: (r: FieldEditResult) => void;
}) {
  const f = row.field;
  const current = asText(f?.value);
  const [draft, setDraft] = useState(current);
  const [busy, setBusy] = useState<'save' | 'undo' | 'confirm' | 'resolve' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const dirty = draft !== current;
  useEffect(() => setDraft(current), [current]);

  const call = async (kind: NonNullable<typeof busy>, body: Record<string, unknown>, url = `/cases/${caseId}/extraction/fields`) => {
    setBusy(kind);
    setError(null);
    try {
      const res = kind === 'resolve' ? await api.post<FieldEditResult>(url, body) : await api.patch<FieldEditResult>(url, body);
      onChanged(res);
    } catch (e) {
      const m = e instanceof ApiError ? e.message : 'That was not saved. Please try again.';
      setError(m);
      toast.error('Not saved', m);
      setDraft(current);
    } finally {
      setBusy(null);
    }
  };
  const save = () => {
    if (!dirty || busy) return;
    void call('save', { path: row.path, value: draft === '' ? null : draft });
  };
  const band = f ? confidenceBand(f.confidence) : 'low';
  // One verdict per field, so a reviewer can scroll and stop only at amber or red. Colour is never alone: every row also
  // carries an icon and a word (Clear / Verify / Check this / Checked / Edited).
  const level: 'edited' | 'checked' | 'red' | 'amber' | 'green' = f?.corrected ? 'edited' : f?.confirmed ? 'checked'
    : row.kind === 'missing' || needs === 'block' || band === 'low' ? 'red'
      : (mismatch && !mismatch.resolved) || needs === 'review' || band === 'review' ? 'amber' : 'green';
  const LEVEL = {
    green: { row: 'border-l-ok bg-[color-mix(in_srgb,var(--ok-soft)_45%,transparent)]', input: 'border-[color-mix(in_srgb,var(--ok)_45%,var(--border-strong))] bg-surface', Icon: CheckCircle2, word: 'Clear', text: 'text-ok' },
    checked: { row: 'border-l-ok bg-[color-mix(in_srgb,var(--ok-soft)_45%,transparent)]', input: 'border-[color-mix(in_srgb,var(--ok)_45%,var(--border-strong))] bg-surface', Icon: CheckCircle2, word: 'Checked', text: 'text-ok' },
    amber: { row: 'border-l-warn bg-warn-soft', input: 'border-warn bg-surface', Icon: AlertTriangle, word: 'Verify', text: 'text-warn' },
    red: { row: 'border-l-danger bg-danger-soft', input: cn('border-danger bg-surface', row.kind === 'missing' && 'border-dashed'), Icon: XCircle, word: 'Check this', text: 'text-danger' },
    edited: { row: 'border-l-info bg-info-soft', input: 'border-info bg-surface', Icon: Pencil, word: 'Edited', text: 'text-info' },
  }[level];
  const tone = LEVEL.input;

  return (
    <li data-path={row.path} data-level={level} className={cn('border-l-4 px-3 py-2.5 transition-colors duration-150', LEVEL.row, focused && 'ring-2 ring-inset ring-primary')}>
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={`f-${row.path}`} className="flex min-w-0 items-center gap-1.5 text-small text-fg-muted">
          <LEVEL.Icon size={14} className={cn('shrink-0', LEVEL.text)} aria-hidden="true" />
          <span className="truncate">{row.label}</span>
          <span className={cn('shrink-0 text-caption font-semibold', LEVEL.text)}>· {LEVEL.word}</span>
        </label>
        <span className="flex shrink-0 items-center gap-1.5">
          {row.kind === 'missing' && <Badge tone="danger">not found</Badge>}
          {f && <ConfidenceChip value={f.confidence} />}
        </span>
      </div>
      <div className="mt-1 flex items-center gap-2">
        {row.fieldKind === 'bool' ? (
          <select id={`f-${row.path}`} value={draft} disabled={readOnly || busy !== null} onFocus={onFocus}
            onChange={(e) => { setDraft(e.target.value); void call('save', { path: row.path, value: e.target.value }); }}
            className={cn('h-10 w-full rounded-input border px-3 text-body text-fg', tone)}>
            <option value="">Not stated</option><option value="true">Yes</option><option value="false">No</option>
          </select>
        ) : (
          <input id={`f-${row.path}`} value={draft} disabled={readOnly || busy === 'save'} onFocus={onFocus} onChange={(e) => setDraft(e.target.value)}
            onBlur={save} onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); if (e.key === 'Escape') setDraft(current); }}
            type={row.fieldKind === 'date' ? 'date' : 'text'} inputMode={row.fieldKind === 'int' || row.fieldKind === 'money' ? 'numeric' : undefined}
            placeholder={row.kind === 'missing' ? 'Type it in' : undefined}
            className={cn('h-10 w-full rounded-input border px-3 text-body text-fg tabular placeholder:text-fg-subtle focus:border-ring focus:outline-none focus:ring-[3px] focus:ring-[color-mix(in_srgb,var(--ring)_30%,transparent)]', tone)} />
        )}
        {busy && <Spinner size={16} className="shrink-0 text-fg-subtle" label="Saving" />}
        {!busy && f?.corrected && !readOnly && (
          <Button variant="ghost" size="sm" aria-label={`Undo the change to ${row.label}`} onClick={() => void call('undo', { path: row.path, undo: true })}><RotateCcw size={14} /></Button>
        )}
        {!busy && !readOnly && f && !f.corrected && !f.confirmed && (needs || band !== 'high') && (
          <Button variant="outline" size="sm" onClick={() => void call('confirm', { path: row.path, confirm: true })}>Looks right</Button>
        )}
      </div>

      {f && (
        <p className="mt-1 flex flex-wrap items-center gap-x-2 text-caption text-fg-subtle">
          <button type="button" onClick={onFocus} className="inline-flex items-center gap-1 rounded hover:text-fg"><CircleDot size={11} aria-hidden="true" />{docLabel(f.docType)}{f.sourcePage ? ` · p${f.sourcePage}` : ''}</button>
          {f.verbatim && f.verbatim !== asText(f.value) && <span>read as “{f.verbatim}”</span>}
          {!f.box && f.documentId && <span>position not known</span>}
        </p>
      )}

      {mismatch && !mismatch.resolved && (
        <div className="mt-2 rounded-input border border-warn bg-surface p-2.5">
          <p className="flex items-center gap-1.5 text-small font-semibold text-fg"><AlertTriangle size={14} className="text-warn" aria-hidden="true" />The documents disagree</p>
          <ul className="mt-1.5 grid gap-1.5">
            {mismatch.values.map((v) => (
              <li key={v.documentId} className="flex items-center justify-between gap-2 rounded-input border border-border px-2.5 py-1.5">
                <button type="button" onClick={() => onFocusSource(v.documentId)} className="min-w-0 text-left" title="Show where it is written">
                  <span className="block text-caption text-fg-subtle">{docLabel(v.docType)} · {Math.round(v.confidence * 100)}%</span>
                  <span className="block truncate font-mono text-small text-fg">{String(v.value ?? '—')}</span>
                </button>
                <Button size="sm" variant={v.documentId === mismatch.suggestedFrom ? 'primary' : 'outline'} disabled={readOnly || busy !== null}
                  onClick={() => void call('resolve', { field: mismatch.field, documentId: v.documentId }, `/cases/${caseId}/extraction/mismatches/resolve`)}>
                  Use {docLabel(v.docType).toLowerCase()}
                </Button>
              </li>
            ))}
          </ul>
          <p className="mt-1.5 text-caption text-fg-muted">{mismatch.reasoning}{mismatch.ruleIds.length > 0 && <> <span className="text-fg-subtle">Rule {mismatch.ruleIds.join(', ')}</span></>}</p>
        </div>
      )}
      {mismatch?.resolved && (
        <p className="mt-1 text-caption text-ok">Resolved: {byDoc[mismatch.values.find((v) => String(v.value) === String(mismatch.resolvedValue))?.documentId ?? '']?.originalFilename ?? 'chosen value'} used.</p>
      )}
      {error && <p role="alert" className="mt-1 text-caption text-danger">{error}</p>}
    </li>
  );
}

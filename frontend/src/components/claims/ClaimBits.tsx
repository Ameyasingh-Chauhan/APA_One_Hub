/** Pieces shared by the claim screens in all three portals (docs/05 §7, docs/06 §6). */
import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, Eye, FileUp, ShieldAlert, XCircle } from 'lucide-react';
import { DocViewer } from '@/components/policy/PolicyDocs';
import { Badge, Button, Spinner } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { ChecklistRow, ClaimView, Settlement, Signal, ValidityStrip } from '@/lib/claimTypes';
import { cn } from '@/lib/cn';
import { formatKES } from '@/lib/format';
import { countUp } from '@/lib/motion';
import type { PolicyDocLink } from '@/lib/policyTypes';
import { toast } from '@/store/toast';

/** The green/red strips: policy active, incident in period, cover, excess. Text always says the result; colour is never alone. */
export function ValidityStrips({ checks, compact = false }: { checks: ValidityStrip[]; compact?: boolean }) {
  return (
    <ul className="space-y-2">
      {checks.map((c) => (
        <li key={c.key} className={cn('flex items-start gap-3 rounded-input border-l-4 px-3', compact ? 'py-2' : 'py-2.5',
          c.ok ? 'border-ok bg-ok-soft' : 'border-danger bg-danger-soft')}>
          {c.ok ? <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-ok" aria-hidden="true" /> : <XCircle size={18} className="mt-0.5 shrink-0 text-danger" aria-hidden="true" />}
          <span className="min-w-0 flex-1">
            <span className="block text-small font-semibold text-fg">{c.label}<span className="sr-only">: {c.ok ? 'passes' : 'fails'}</span></span>
            <span className="block text-caption text-fg-muted">{c.detail}</span>
          </span>
          <span className="shrink-0 font-mono text-caption text-fg-subtle">{c.ruleId}</span>
        </li>
      ))}
    </ul>
  );
}

/** The documents a claim needs, each row with its own upload control (and a view link once on file). */
export function ClaimChecklist({ claim, canUpload, onChanged, highlight = [] }: {
  claim: ClaimView;
  canUpload: boolean;
  onChanged: (next: ClaimView) => void;
  /** keys the broker has asked for: shown first, tinted */
  highlight?: string[];
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [doc, setDoc] = useState<PolicyDocLink | null>(null);
  const inputs = useRef<Record<string, HTMLInputElement | null>>({});
  const rows = [...claim.requiredDocuments].sort((a, b) => Number(highlight.includes(b.key)) - Number(highlight.includes(a.key)));

  const upload = async (row: ChecklistRow, files: FileList | null) => {
    if (!files || files.length === 0) return;
    setBusy(row.key);
    try {
      const form = new FormData();
      form.append('key', row.key);
      Array.from(files).forEach((f) => form.append('files', f));
      const res = await api.upload<{ claim: ClaimView; rejected: { filename: string; message: string }[] }>(`/claims/${encodeURIComponent(claim.id)}/documents`, form);
      res.rejected.forEach((r) => toast.error(`${r.filename} not added`, r.message));
      toast.success(`${row.label} added`);
      onChanged(res.claim);
    } catch (e) {
      toast.error('Upload failed', e instanceof ApiError ? e.message : 'Please try again.');
    } finally {
      setBusy(null);
      const el = inputs.current[row.key];
      if (el) el.value = '';
    }
  };

  return (
    <>
      <ul className="divide-y divide-border rounded-card border border-border">
        {rows.map((r) => {
          const asked = highlight.includes(r.key) && r.status !== 'present';
          const file = claim.documents.find((d) => d.id === r.documentId);
          return (
            <li key={r.key} className={cn('flex flex-wrap items-center gap-3 px-4 py-3', asked && 'bg-warn-soft')}>
              <span className={cn('grid h-8 w-8 shrink-0 place-items-center rounded-full', r.status === 'present' ? 'bg-ok-soft text-ok' : r.required ? 'bg-warn-soft text-warn' : 'bg-surface-2 text-fg-subtle')}>
                {r.status === 'present' ? <CheckCircle2 size={16} aria-hidden="true" /> : <FileUp size={16} aria-hidden="true" />}
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-small font-semibold text-fg">{r.label} {!r.required && <span className="font-normal text-fg-subtle">(optional)</span>}</p>
                <p className="truncate text-caption text-fg-subtle">{r.status === 'present' ? file?.filename ?? 'On file' : r.hint ?? (r.required ? 'Needed to assess the claim' : 'Helps the assessor')}</p>
              </div>
              <Badge tone={r.status === 'present' ? 'ok' : asked ? 'warn' : r.required ? 'warn' : 'neutral'} dot>
                {r.status === 'present' ? 'On file' : asked ? 'Requested' : r.required ? 'Missing' : 'Optional'}
              </Badge>
              {file && (
                <Button size="sm" variant="ghost" leftIcon={<Eye size={14} />} aria-label={`View ${r.label}`}
                  onClick={() => setDoc({ kind: 'debit_note', label: `${r.label} · ${file.filename}`, url: `/api/documents/${file.id}/file`, generatedAt: null })}>View</Button>
              )}
              {canUpload && (
                <>
                  <input ref={(el) => { inputs.current[r.key] = el; }} type="file" className="sr-only" id={`up-${r.key}`} accept=".pdf,.png,.jpg,.jpeg,.webp"
                    multiple={r.key === 'damage_photos'} onChange={(e) => void upload(r, e.target.files)} />
                  <Button size="sm" variant={r.status === 'present' ? 'ghost' : 'outline'} loading={busy === r.key}
                    leftIcon={busy === r.key ? undefined : <FileUp size={14} />} onClick={() => inputs.current[r.key]?.click()}>
                    {r.status === 'present' ? 'Replace' : 'Upload'}
                  </Button>
                </>
              )}
            </li>
          );
        })}
      </ul>
      <DocViewer doc={doc} onClose={() => setDoc(null)} />
    </>
  );
}

function Money({ value }: { value: number }) {
  const [shown, setShown] = useState(value);
  const prev = useRef(value);
  useEffect(() => {
    const stop = countUp(prev.current, value, setShown, 500);
    prev.current = value;
    return stop;
  }, [value]);
  return <>{formatKES(shown)}</>;
}

/** assessed − depreciation on parts − compulsory deductible − salvage = net payable, each line citing its rule; the total counts
 *  to its new value when a line changes. */
export function SettlementCalculator({ s, editable = false, onEdit, busy = false }: {
  s: Settlement;
  editable?: boolean;
  onEdit?: (patch: { assessedAmount?: number; salvage?: number }) => void;
  busy?: boolean;
}) {
  const [assessed, setAssessed] = useState(String(s.assessedAmount));
  const [salvage, setSalvage] = useState(String(s.salvage));
  useEffect(() => { setAssessed(String(s.assessedAmount)); setSalvage(String(s.salvage)); }, [s.assessedAmount, s.salvage]);
  const num = (v: string) => Number(v.replace(/[^\d]/g, '')) || 0;
  const dirty = num(assessed) !== s.assessedAmount || num(salvage) !== s.salvage;
  const input = 'h-10 w-36 rounded-input border border-border-strong bg-surface px-2 text-right tabular text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring';
  return (
    <div>
      <dl className="divide-y divide-border text-small">
        <div className="flex items-center justify-between gap-3 py-2">
          <dt className="text-fg-muted">Assessed amount</dt>
          <dd>{editable ? <input aria-label="Assessed amount" className={input} inputMode="numeric" value={assessed} onChange={(e) => setAssessed(e.target.value)} />
            : <span className="tabular text-fg">{formatKES(s.assessedAmount)}</span>}</dd>
        </div>
        {(s.excessComponents ?? []).map((c) => (
          <div key={`${c.ruleId}-${c.label}`} className="flex items-start justify-between gap-3 py-2">
            <dt className="min-w-0"><span className="text-fg-muted">{c.label}</span> <span className="font-mono text-caption text-fg-subtle">{c.ruleId}</span>
              <span className="block text-caption text-fg-subtle">{c.working}</span></dt>
            <dd className={cn('tabular shrink-0', c.waived ? 'text-fg-subtle line-through' : 'text-fg')}>− {formatKES(c.waived ? c.calculated : c.applied)}</dd>
          </div>
        ))}
        {(s.excessComponents ?? []).length === 0 && <div className="flex justify-between gap-3 py-2"><dt className="text-fg-muted">Deductions</dt><dd className="tabular text-fg">− {formatKES(s.excess)}</dd></div>}
        {s.excessOverridden && <div className="flex justify-between gap-3 py-2"><dt className="text-fg-muted">Deductions (adjusted at gate 8)</dt><dd className="tabular text-fg">− {formatKES(s.excess)}</dd></div>}
        <div className="flex items-center justify-between gap-3 py-2">
          <dt className="text-fg-muted">Salvage retained <span className="font-mono text-caption text-fg-subtle">MP-CLM-02</span></dt>
          <dd>{editable ? <input aria-label="Salvage" className={input} inputMode="numeric" value={salvage} onChange={(e) => setSalvage(e.target.value)} />
            : <span className="tabular text-fg">− {formatKES(s.salvage)}</span>}</dd>
        </div>
        {s.capped && <div className="flex justify-between gap-3 py-2"><dt className="text-warn">Limited to the {s.capLabel} <span className="font-mono text-caption">MP-CLM-03</span></dt><dd className="tabular text-warn">{formatKES(s.cap ?? 0)}</dd></div>}
        <div className="flex items-baseline justify-between gap-3 pt-3">
          <dt className="text-body font-semibold text-fg">Net payable</dt>
          <dd className="tabular text-h2 font-semibold text-fg" aria-live="polite"><Money value={s.netPayable} /></dd>
        </div>
      </dl>
      {s.secondApprovalRequired && (
        <p className="mt-2 flex items-center gap-2 rounded-input bg-warn-soft px-3 py-2 text-caption text-fg"><ShieldAlert size={14} className="shrink-0 text-warn" aria-hidden="true" />
          Above the KES {(s.authorityLimit ?? 250000).toLocaleString('en-KE')} authority limit: APA needs a second approval (MP-CLM-04).</p>
      )}
      {editable && dirty && (
        <div className="mt-3 flex justify-end gap-2">
          <Button size="sm" variant="outline" onClick={() => { setAssessed(String(s.assessedAmount)); setSalvage(String(s.salvage)); }} disabled={busy}>Undo</Button>
          <Button size="sm" loading={busy} onClick={() => onEdit?.({ assessedAmount: num(assessed), salvage: num(salvage) })}>Recalculate</Button>
        </div>
      )}
    </div>
  );
}

/** Duplicate (amber) and the other signals, each with its most plausible innocent explanation. Never the word "fraud". */
export function SignalBanners({ signals }: { signals: Signal[] }) {
  if (!signals.length) return null;
  return (
    <div className="space-y-2">
      {signals.map((s) => (
        <div key={s.code} role="note" className={cn('flex items-start gap-3 rounded-card border p-3', s.code === 'duplicate' ? 'border-warn bg-warn-soft' : 'border-warn bg-warn-soft')}>
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-warn" aria-hidden="true" />
          <div className="text-small">
            <p className="font-semibold text-fg">{s.label}: worth a closer look</p>
            <p className="text-fg-muted">{s.detail}</p>
            <p className="mt-0.5 text-caption text-fg-subtle">Likely innocent explanation: {s.innocent}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

export function InlineSpinner({ label }: { label: string }) {
  return <p className="flex items-center gap-2 text-small text-fg-muted"><Spinner size={14} />{label}</p>;
}

/** The claim's assessment SLA (config.sla.claimAssessmentHours), stopped once APA has the claim. */
export function ClaimSla({ sla }: { sla: ClaimView['sla'] | undefined }) {
  if (!sla || sla.stopped || sla.remainingHours === null) return <span className="text-fg-subtle">—</span>;
  const h = Math.abs(sla.remainingHours);
  const txt = h >= 48 ? `${Math.round(h / 24)}d` : `${Math.round(h)}h`;
  if (sla.breached) return <Badge tone="danger" dot>Breached {txt}</Badge>;
  return <Badge tone={sla.remainingHours < 12 ? 'warn' : 'ok'} dot>{txt} left</Badge>;
}

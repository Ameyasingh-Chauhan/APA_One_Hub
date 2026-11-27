/** Administration (docs/05 §11): the rating editor over the rule book with a live worked example, thresholds (including the
 *  hard completeness gate), SLA targets, document checklists, the organisation profile, the simulated core's records, the Outbox
 *  and the demo controls (payment failure, timings, Reset demo). Every save is audited. */
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowDown, ArrowUp, Building2, Calculator, ClipboardList, Database, Gauge, Mail, MessageSquareText, RotateCcw, Save, Sliders, Timer, Users } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Field, Modal, Skeleton, Switch, Table } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDateTime, formatKES } from '@/lib/format';
import type { RatingExample, RatingView } from '@/lib/reportTypes';
import { useApi } from '@/lib/useApi';
import { HOME, personaOf, useAuth } from '@/store/auth';
import { toast } from '@/store/toast';
import { useUi } from '@/store/ui';
import { PageHeader } from '../common/PageHeader';

type Config = Record<string, Record<string, unknown>> & { checklists: Record<string, Record<string, ChecklistItem[]> | ChecklistItem[]> };
interface ChecklistItem { key: string; label: string; required: boolean; requiredWhen?: { what?: string } }

const SECTIONS = [
  { id: 'rating', label: 'Rating', Icon: Calculator },
  { id: 'thresholds', label: 'Thresholds', Icon: Gauge },
  { id: 'sla', label: 'SLA targets', Icon: Timer },
  { id: 'checklists', label: 'Checklists', Icon: ClipboardList },
  { id: 'organisation', label: 'Organisation', Icon: Building2 },
  { id: 'core', label: 'Core system', Icon: Database },
  { id: 'outbox', label: 'Outbox', Icon: Mail },
  { id: 'demo', label: 'Demo controls', Icon: Sliders },
] as const;

const errMsg = (e: unknown) => (e instanceof ApiError ? e.message : 'Please try again.');

export default function Administration() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const section = SECTIONS.some((s) => s.id === params.get('s')) ? (params.get('s') as string) : 'rating';
  const cfg = useApi<Config>('/admin/config');
  return (
    <div>
      <PageHeader title="Administration" subtitle="Rates, rules, targets and demo controls. Every change is audited." />
      <div className="grid gap-5 lg:grid-cols-[220px_minmax(0,1fr)]">
        <nav aria-label="Administration sections" className="min-w-0">
          <ul className="flex gap-1 overflow-x-auto pb-1 lg:flex-col lg:overflow-visible">
            {SECTIONS.map(({ id, label, Icon }) => (
              <li key={id} className="shrink-0">
                <button type="button" aria-current={section === id ? 'page' : undefined} onClick={() => setParams(id === 'rating' ? {} : { s: id }, { replace: true })}
                  className={cn('flex w-full items-center gap-2 rounded-input px-3 py-2 text-left text-small transition-colors',
                    section === id ? 'bg-primary-soft font-semibold text-primary-text' : 'text-fg-muted hover:bg-surface-2 hover:text-fg')}>
                  <Icon size={15} aria-hidden="true" />{label}
                </button>
              </li>
            ))}
            <li className="shrink-0">
              <button type="button" onClick={() => navigate('/admin/users')} className="flex w-full items-center gap-2 rounded-input px-3 py-2 text-left text-small text-fg-muted hover:bg-surface-2 hover:text-fg">
                <Users size={15} aria-hidden="true" />Users & roles
              </button>
            </li>
          </ul>
        </nav>
        <div className="min-w-0">
          {cfg.error && !cfg.data && section !== 'rating' && <Card><p role="alert" className="text-small text-danger">The configuration could not be loaded. {cfg.error} <button type="button" className="font-semibold underline" onClick={() => void cfg.refetch()}>Try again</button></p></Card>}
          {section === 'rating' && <RatingEditor />}
          {section === 'thresholds' && (cfg.data ? <ConfigForm section="thresholds" values={cfg.data.thresholds ?? {}} onSaved={cfg.refetch} /> : <Skeleton className="h-96 rounded-card" />)}
          {section === 'sla' && (cfg.data ? <ConfigForm section="sla" values={cfg.data.sla ?? {}} onSaved={cfg.refetch} /> : <Skeleton className="h-80 rounded-card" />)}
          {section === 'checklists' && (cfg.data ? <Checklists value={cfg.data.checklists} onSaved={cfg.refetch} /> : <Skeleton className="h-96 rounded-card" />)}
          {section === 'organisation' && <Organisation />}
          {section === 'core' && <CorePanel />}
          {section === 'outbox' && <Outbox />}
          {section === 'demo' && (cfg.data ? <DemoControls values={cfg.data.demo ?? {}} onSaved={cfg.refetch} /> : <Skeleton className="h-80 rounded-card" />)}
        </div>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ rating */

function RatingEditor() {
  const res = useApi<RatingView>('/admin/rating');
  const [edits, setEdits] = useState<Record<string, Record<string, string>>>({});
  const [preview, setPreview] = useState<{ current: RatingExample; edited: RatingExample; changes: { ruleId: string; path: string; before: number; after: number }[] } | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [reason, setReason] = useState('');
  const [confirm, setConfirm] = useState(false);
  const seq = useRef(0);

  const numeric = useMemo(() => {
    const out: Record<string, Record<string, number>> = {};
    for (const [rid, f] of Object.entries(edits)) for (const [p, v] of Object.entries(f)) {
      if (v.trim() === '' || Number.isNaN(Number(v))) continue;
      (out[rid] ??= {})[p] = Number(v);
    }
    return out;
  }, [edits]);
  const dirty = Object.keys(numeric).length > 0;

  useEffect(() => {
    if (!dirty) { setPreview(null); setPreviewError(null); return; }
    const mine = ++seq.current;
    const t = window.setTimeout(() => {
      api.post<NonNullable<typeof preview>>('/admin/rating/preview', { edits: numeric })
        .then((p) => { if (mine === seq.current) { setPreview(p); setPreviewError(null); } })
        .catch((e) => { if (mine === seq.current) setPreviewError(errMsg(e)); });
    }, 300);
    return () => window.clearTimeout(t);
  }, [numeric, dirty]);

  const save = async () => {
    setSaving(true);
    try {
      await api.put('/admin/rating', { edits: numeric, reason });
      toast.success('Rates saved', 'The next quote uses the new rule book version.');
      setEdits({}); setReason(''); setConfirm(false);
      await res.refetch();
    } catch (e) {
      toast.error('Not saved', errMsg(e));
    } finally {
      setSaving(false);
    }
  };

  if (res.error && !res.data) return <Card><p role="alert" className="text-small text-danger">{res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>;
  if (!res.data) return <Skeleton className="h-[600px] rounded-card" />;
  const r = res.data;
  const ex = preview?.edited ?? r.example;
  const base = preview?.current ?? r.example;

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
      <div className="min-w-0 space-y-5">
        <p className="text-small text-fg-muted">Rule book version <span className="font-mono text-fg">{r.version}</span>{r.updatedAt && ` · last changed ${formatDateTime(r.updatedAt)}`}. Rates are fractions: 0.04 is 4%. The engine and every AI prompt read these same rules.</p>
        {r.groups.map((g) => (
          <Card key={g.key} title={g.label}>
            <div className="space-y-4">
              {g.rules.map((rule) => (
                <div key={rule.id} className="border-b border-border pb-4 last:border-0 last:pb-0">
                  <p className="text-small text-fg"><span className="mr-2 font-mono text-caption text-fg-subtle">{rule.id}</span>{rule.statement}</p>
                  {rule.source && <p className="text-caption text-fg-subtle">{rule.source}</p>}
                  <div className="mt-2 grid gap-2 sm:grid-cols-2 2xl:grid-cols-3">
                    {rule.fields.map((f) => {
                      const v = edits[rule.id]?.[f.path];
                      const changed = v !== undefined && v !== '' && Number(v) !== f.value;
                      return (
                        <label key={f.path} className="block min-w-0">
                          <span className="block truncate text-caption text-fg-muted" title={f.path}>{f.path.replace(/\./g, ' · ')}</span>
                          <span className="relative block">
                            <input inputMode="decimal" value={v ?? String(f.value)} aria-label={`${rule.id} ${f.path}`}
                              onChange={(e) => setEdits((s) => { const next = { ...s, [rule.id]: { ...(s[rule.id] ?? {}), [f.path]: e.target.value } }; if (e.target.value === String(f.value)) { delete next[rule.id]?.[f.path]; if (!Object.keys(next[rule.id] ?? {}).length) delete next[rule.id]; } return next; })}
                              className={cn('h-9 w-full rounded-input border bg-surface px-2.5 pr-14 font-mono text-small text-fg focus:outline-none focus:ring-2 focus:ring-ring', changed ? 'border-primary bg-primary-soft' : 'border-border')} />
                            {f.kind === 'rate' && <span className="pointer-events-none absolute right-2 top-1/2 -translate-y-1/2 text-caption text-fg-subtle">{(Number(v ?? f.value) * 100).toFixed(2).replace(/\.?0+$/, '')}%</span>}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </Card>
        ))}
      </div>

      <div className="order-first min-w-0 xl:order-none xl:sticky xl:top-20 xl:self-start">
        <Card title="Worked example" subtitle={r.example.label}>
          <dl className="space-y-1.5 text-small">
            {([['Own damage premium', 'basicPremium'], ['Loadings and discounts', 'loadings'], ['Add-ons, third party and PA', 'extras'], ['GST', 'levies'], ['Total payable to APA', 'totalPayable'], ['Suggested broker payout', 'commission'], ["APA's share", 'netToInsurer']] as const).map(([label, k]) => {
              const diff = ex[k] - base[k];
              return (
                <div key={k} className={cn('flex items-baseline justify-between gap-3', k === 'totalPayable' && 'border-t border-border pt-1.5 font-semibold')}>
                  <dt className="text-fg-muted">{label}</dt>
                  <dd className="text-right tabular-nums text-fg">{formatKES(ex[k])}
                    {preview && diff !== 0 && <span className={cn('ml-2 inline-flex items-center text-caption', diff > 0 ? 'text-danger' : 'text-ok')}>{diff > 0 ? <ArrowUp size={11} /> : <ArrowDown size={11} />}{formatKES(Math.abs(diff))}</span>}</dd>
                </div>
              );
            })}
          </dl>
          {previewError && <p role="alert" className="mt-3 text-small text-danger">{previewError}</p>}
          {preview && preview.changes.length > 0 && <p className="mt-3 text-caption text-fg-subtle">{preview.changes.length} change{preview.changes.length === 1 ? '' : 's'}: {preview.changes.map((c) => `${c.ruleId} ${c.path} ${c.before} → ${c.after}`).join('; ')}</p>}
          <div className="mt-4 flex gap-2">
            <Button fullWidth leftIcon={<Save size={15} />} disabled={!dirty || !!previewError} onClick={() => setConfirm(true)}>Save rates</Button>
            <Button variant="ghost" disabled={!dirty} onClick={() => setEdits({})}>Discard</Button>
          </div>
        </Card>
      </div>

      <Modal open={confirm} onClose={() => setConfirm(false)} title="Save the new rates?" size="sm"
        description="The rule book version goes up and every new quote uses these rates. Quotes already accepted do not change."
        footer={<div className="flex justify-end gap-2"><Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button><Button loading={saving} disabled={reason.trim().length < 3} onClick={() => void save()}>Save</Button></div>}>
        <Field label="Reason for the change" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. 2027 tariff review" hint="Recorded in the audit trail and the rule book." />
      </Modal>
    </div>
  );
}

/* ------------------------------------------------------------------ config forms */

const LABELS: Record<string, { label: string; hint?: string; unit?: 'pct' | 'kes' | 'min' | 'h' | 'ms' }> = {
  confidenceReviewBelow: { label: 'Send a field to review below', hint: 'Extraction confidence', unit: 'pct' },
  confidenceBlockBelow: { label: 'Block approval below', hint: 'Must be below the review threshold', unit: 'pct' },
  makerCheckerSumInsuredAbove: { label: 'Maker-checker: motor IDV above', unit: 'kes' },
  makerCheckerSumAssuredAbove: { label: 'Maker-checker: life sum assured above', unit: 'kes' },
  makerCheckerPremiumAbove: { label: 'Maker-checker: premium above', unit: 'kes' },
  makerCheckerConfidenceBelow: { label: 'Maker-checker: extraction confidence below', unit: 'pct' },
  claimAuthorityLimit: { label: 'Claim settlement needs a second approval above', unit: 'kes' },
  completenessIsHardGate: { label: 'Missing required documents block intake (hard gate)', hint: 'Off: the broker may proceed with a recorded reason' },
  extractionMinutes: { label: 'Extraction', unit: 'min' }, underwritingMinutes: { label: 'Underwriting decision', unit: 'min' }, quoteMinutes: { label: 'Quote to customer', unit: 'min' },
  claimAssessmentHours: { label: 'Claim assessment', unit: 'h' }, serviceRequestHours: { label: 'Service request (default)', unit: 'h' },
  stepFloorMs: { label: 'Minimum time per pipeline step', hint: 'So each step is visible on screen', unit: 'ms' },
  injectCoreErrorRate: { label: 'Core system error rate', hint: '0 to 1; 0.2 fails one call in five', unit: 'pct' },
  upiApproveHoldMs: { label: 'UPI approval prompt hold', unit: 'ms' },
  brokerPayoutDays: { label: 'APA pays the broker payout within', hint: 'Days after the premium is received' },
  allowSameUserChecker: { label: 'Allow the maker to be the checker', hint: 'Lets one admin login show maker-checker' },
  injectPaymentFailure: { label: 'Fail the first payment attempt on each debit note', hint: 'Try again then succeeds' },
};

function unitHint(k: string, v: unknown): string | undefined {
  const u = LABELS[k]?.unit;
  if (typeof v !== 'number') return LABELS[k]?.hint;
  const extra = u === 'pct' ? `${Math.round(v * 100)}%` : u === 'kes' ? formatKES(v) : u === 'min' ? (v >= 60 ? `${(v / 60).toFixed(v % 60 ? 1 : 0)} h` : `${v} min`) : u === 'h' ? `${v} h` : u === 'ms' ? `${v} ms` : undefined;
  return [LABELS[k]?.hint, extra].filter(Boolean).join(' · ') || undefined;
}

function ConfigForm({ section, values, onSaved, only, title }: { section: string; values: Record<string, unknown>; onSaved: () => Promise<void>; only?: string[]; title?: string }) {
  const keys = (only ?? Object.keys(values)).filter((k) => k in values && !Array.isArray(values[k]));
  const [draft, setDraft] = useState<Record<string, unknown>>(() => Object.fromEntries(keys.map((k) => [k, values[k]])));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const changed = keys.filter((k) => String(draft[k]) !== String(values[k]));
  const save = async () => {
    setSaving(true); setError(null);
    try {
      await api.put(`/admin/config/${section}`, Object.fromEntries(changed.map((k) => [k, typeof values[k] === 'number' ? Number(draft[k]) : draft[k]])));
      toast.success('Saved', `${changed.length} setting${changed.length === 1 ? '' : 's'} changed.`);
      await onSaved();
    } catch (e) { setError(errMsg(e)); } finally { setSaving(false); }
  };
  return (
    <Card title={title ?? SECTIONS.find((s) => s.id === section)?.label} footer={
      <div className="flex items-center justify-between gap-2">
        {error ? <p role="alert" className="text-small text-danger">{error}</p> : <span className="text-caption text-fg-subtle">{changed.length ? `${changed.length} unsaved change${changed.length === 1 ? '' : 's'}` : 'No changes'}</span>}
        <div className="flex gap-2"><Button variant="ghost" disabled={!changed.length} onClick={() => setDraft(Object.fromEntries(keys.map((k) => [k, values[k]])))}>Discard</Button>
          <Button leftIcon={<Save size={15} />} disabled={!changed.length} loading={saving} onClick={() => void save()}>Save</Button></div>
      </div>}>
      <div className="grid gap-4 md:grid-cols-2">
        {keys.map((k) => typeof values[k] === 'boolean' ? (
          <div key={k} className="flex items-start justify-between gap-3 rounded-input border border-border p-3 md:col-span-2">
            <div><p className="text-small font-medium text-fg">{LABELS[k]?.label ?? k}</p>{LABELS[k]?.hint && <p className="text-caption text-fg-subtle">{LABELS[k]?.hint}</p>}</div>
            <Switch checked={!!draft[k]} onChange={(v) => setDraft({ ...draft, [k]: v })} label={LABELS[k]?.label ?? k} hideLabel />
          </div>
        ) : (
          <Field key={k} label={LABELS[k]?.label ?? k} inputMode="decimal" value={String(draft[k] ?? '')} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })}
            hint={unitHint(k, Number(draft[k]))} className={cn(String(draft[k]) !== String(values[k]) && 'border-primary')} />
        ))}
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------ checklists */

const PRODUCT_LABEL: Record<string, string> = { MOTOR_PRIVATE: 'Motor', LIFE: 'Life', CLAIM: 'Claims' };
const BIZ_LABEL: Record<string, string> = { new_business: 'New business', renewal: 'Renewal' };

function Checklists({ value, onSaved }: { value: Config['checklists']; onSaved: () => Promise<void> }) {
  const groups = Object.entries(value).flatMap(([p, v]) => (Array.isArray(v) ? [{ product: p, biz: null as string | null, items: v }] : Object.entries(v).map(([b, items]) => ({ product: p, biz: b as string | null, items }))));
  const [sel, setSel] = useState(0);
  const g = groups[sel] ?? groups[0];
  const [items, setItems] = useState<ChecklistItem[]>(g?.items ?? []);
  const [saving, setSaving] = useState(false);
  useEffect(() => { setItems(groups[sel]?.items ?? []); }, [sel, value]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!g) return <Card><EmptyState title="No checklists configured" /></Card>;
  const dirty = JSON.stringify(items.map((i) => [i.key, i.required])) !== JSON.stringify(g.items.map((i) => [i.key, i.required]));
  const move = (i: number, d: -1 | 1) => setItems((s) => { const n = [...s]; const [x] = n.splice(i, 1); if (x) n.splice(i + d, 0, x); return n; });
  const save = async () => {
    setSaving(true);
    try {
      const payload = items.map((i) => ({ key: i.key, required: i.required }));
      await api.put('/admin/config/checklists', { [g.product]: g.biz ? { [g.biz]: payload } : payload });
      toast.success('Checklist saved', 'New applications use it from now on.');
      await onSaved();
    } catch (e) { toast.error('Not saved', errMsg(e)); } finally { setSaving(false); }
  };
  return (
    <Card title="Document checklists" subtitle="Reorder the documents and choose which are required">
      <div role="group" aria-label="Checklist" className="mb-4 flex flex-wrap gap-1.5">
        {groups.map((x, i) => (
          <button key={`${x.product}-${x.biz}`} type="button" aria-pressed={sel === i} onClick={() => setSel(i)}
            className={cn('h-8 rounded-full border px-3 text-caption font-medium', sel === i ? 'border-fg bg-fg text-surface' : 'border-border text-fg-muted hover:text-fg')}>
            {PRODUCT_LABEL[x.product] ?? x.product}{x.biz ? ` · ${BIZ_LABEL[x.biz] ?? x.biz}` : ''}
          </button>
        ))}
      </div>
      <ol className="space-y-2">
        {items.map((it, i) => (
          <li key={it.key} className="flex items-center gap-3 rounded-input border border-border bg-surface px-3 py-2">
            <span className="w-5 text-center text-caption tabular-nums text-fg-subtle">{i + 1}</span>
            <span className="min-w-0 flex-1"><span className="block truncate text-small text-fg">{it.label}</span>
              {it.requiredWhen && <span className="block text-caption text-fg-subtle">Also required when {it.requiredWhen.what ?? 'a condition applies'}</span>}</span>
            <Switch checked={it.required} onChange={(v) => setItems((s) => s.map((x) => (x.key === it.key ? { ...x, required: v } : x)))} label={`${it.label} required`} hideLabel />
            <span className="w-16 text-caption text-fg-muted">{it.required ? 'Required' : 'Optional'}</span>
            <span className="flex">
              <button type="button" aria-label={`Move ${it.label} up`} disabled={i === 0} onClick={() => move(i, -1)} className="grid h-9 w-9 place-items-center rounded-input text-fg-muted hover:bg-surface-2 disabled:opacity-30"><ArrowUp size={15} /></button>
              <button type="button" aria-label={`Move ${it.label} down`} disabled={i === items.length - 1} onClick={() => move(i, 1)} className="grid h-9 w-9 place-items-center rounded-input text-fg-muted hover:bg-surface-2 disabled:opacity-30"><ArrowDown size={15} /></button>
            </span>
          </li>
        ))}
      </ol>
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="ghost" disabled={!dirty} onClick={() => setItems(g.items)}>Discard</Button>
        <Button leftIcon={<Save size={15} />} disabled={!dirty} loading={saving} onClick={() => void save()}>Save checklist</Button>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------ organisation */

interface Org { id: string; name: string; kraPin?: string; iraLicence?: { number?: string; expiry?: string }; contact?: Record<string, string>; commissionRate?: number }

function Organisation() {
  const res = useApi<Org>('/admin/organisation');
  const [d, setD] = useState<Org | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => { if (res.data) setD(res.data); }, [res.data]);
  if (res.error && !res.data) return <Card><p role="alert" className="text-small text-danger">{res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>;
  if (!d || !res.data) return <Skeleton className="h-96 rounded-card" />;
  const dirty = JSON.stringify(d) !== JSON.stringify(res.data);
  const save = async () => {
    setSaving(true);
    try {
      await api.put('/admin/organisation', { name: d.name, kraPin: d.kraPin, iraLicence: d.iraLicence, contact: d.contact });
      toast.success('Organisation saved');
      await res.refetch();
    } catch (e) { toast.error('Not saved', errMsg(e)); } finally { setSaving(false); }
  };
  const c = d.contact ?? {};
  return (
    <Card title="Organisation profile" subtitle="Printed on debit notes, receipts and the policy schedule"
      footer={<div className="flex justify-end gap-2"><Button variant="ghost" disabled={!dirty} onClick={() => setD(res.data)}>Discard</Button><Button leftIcon={<Save size={15} />} disabled={!dirty} loading={saving} onClick={() => void save()}>Save</Button></div>}>
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Name" value={d.name} onChange={(e) => setD({ ...d, name: e.target.value })} />
        <Field label="PAN" value={d.kraPin ?? ''} onChange={(e) => setD({ ...d, kraPin: e.target.value })} />
        <Field label="IRDAI broker licence number" value={d.iraLicence?.number ?? ''} onChange={(e) => setD({ ...d, iraLicence: { ...d.iraLicence, number: e.target.value } })} />
        <Field label="IRDAI licence expiry" type="date" value={d.iraLicence?.expiry ?? ''} onChange={(e) => setD({ ...d, iraLicence: { ...d.iraLicence, expiry: e.target.value } })} />
        {(['email', 'phone', 'address', 'postalCode'] as const).map((k) => (
          <Field key={k} label={{ email: 'Email', phone: 'Phone', address: 'Address', postalCode: 'Postal code' }[k]} value={c[k] ?? ''} onChange={(e) => setD({ ...d, contact: { ...c, [k]: e.target.value } })} />
        ))}
      </div>
      {d.commissionRate !== undefined && <p className="mt-4 text-caption text-fg-subtle">APA decides your payout on each premium it receives. The suggested rate ({Math.round(d.commissionRate * 100)}% of own damage) is in the rule book (MP-COMM-01) under Rating.</p>}
    </Card>
  );
}

/* ------------------------------------------------------------------ core panel */

interface CoreRow { ref: string; id: string; status: string | null; at: string | null }
interface Core { settings: Record<string, unknown>; counts: Record<string, number>; submissions: CoreRow[]; certificates: CoreRow[]; claims: CoreRow[]; receipts: CoreRow[] }

function CorePanel() {
  const res = useApi<Core>('/admin/core');
  if (res.error && !res.data) return <Card><p role="alert" className="text-small text-danger">{res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>;
  if (!res.data) return <Skeleton className="h-96 rounded-card" />;
  const d = res.data;
  const block = (title: string, rows: CoreRow[]) => (
    <Card key={title} padded={false} title={title} subtitle={`${rows.length} most recent`}>
      <Table caption={title} rowKey={(r) => r.ref + r.id} rows={rows} empty={<EmptyState title="None yet" className="py-6" />} columns={[
        { key: 'r', header: 'Core reference', render: (r) => <span className="font-mono text-small">{r.ref}</span> },
        { key: 'i', header: 'One Hub', render: (r) => <span className="font-mono text-caption text-fg-muted">{r.id}</span> },
        { key: 's', header: 'Status', render: (r) => <span className="text-small">{(r.status ?? '—').replace(/_/g, ' ')}</span>, hideOnMobile: true },
        { key: 'a', header: 'When', render: (r) => <span className="whitespace-nowrap text-caption">{r.at ? formatDateTime(r.at) : '—'}</span>, hideOnMobile: true }]} />
    </Card>
  );
  return (
    <div className="space-y-5">
      <Card title="APA General core (simulated)" subtitle="What the core system holds for records pushed from One Hub">
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {Object.entries(d.counts).map(([k, v]) => <div key={k} className="rounded-input bg-surface-2 px-3 py-2"><dt className="text-caption capitalize text-fg-subtle">{k}</dt><dd className="text-h2 font-semibold text-fg">{v}</dd></div>)}
        </dl>
        <p className="mt-3 text-caption text-fg-subtle">Latency {String((d.settings.simulateCoreLatencyMs as number[] | undefined)?.join('–') ?? '—')} ms · error rate {Math.round(Number(d.settings.injectCoreErrorRate ?? 0) * 100)}%. Change these under Demo controls.</p>
      </Card>
      <div className="grid gap-5 xl:grid-cols-2">{block('Submissions', d.submissions)}{block('Certificates (DMVIC)', d.certificates)}{block('Claims', d.claims)}{block('Receipts', d.receipts)}</div>
    </div>
  );
}

/* ------------------------------------------------------------------ outbox */

interface OutMsg { id: string; channel: 'email' | 'sms'; to: string | null; toName: string | null; subject: string | null; body: string | null; category: string | null; createdAt: string }

function Outbox() {
  const [channel, setChannel] = useState('');
  const res = useApi<OutMsg[]>(`/admin/outbox${channel ? `?channel=${channel}` : ''}`);
  const [open, setOpen] = useState<OutMsg | null>(null);
  return (
    <Card padded={false} title="Outbox" subtitle="Email and SMS the demo would have sent (nothing leaves the machine)"
      actions={<div role="group" aria-label="Channel" className="flex gap-1 rounded-input border border-border p-0.5">
        {[['', 'All'], ['email', 'Email'], ['sms', 'SMS']].map(([id, l]) => <button key={id} type="button" aria-pressed={channel === id} onClick={() => setChannel(id ?? '')}
          className={cn('h-8 rounded-[6px] px-3 text-small', channel === id ? 'bg-surface-2 font-medium text-fg' : 'text-fg-muted hover:text-fg')}>{l}</button>)}</div>}>
      <Table caption="Outbox" loading={!res.data && !res.error} rowKey={(m) => m.id} rows={res.data ?? []} onRowClick={setOpen} mobileTitle={(m) => m.subject ?? m.body?.slice(0, 40) ?? m.id}
        empty={<EmptyState title="Nothing sent yet" className="py-8" />} columns={[
          { key: 'c', header: '', render: (m) => m.channel === 'email' ? <Mail size={15} className="text-fg-subtle" aria-label="Email" /> : <MessageSquareText size={15} className="text-fg-subtle" aria-label="SMS" /> },
          { key: 't', header: 'To', render: (m) => <span className="min-w-0"><span className="block truncate text-small text-fg">{m.toName ?? '—'}</span><span className="block truncate text-caption text-fg-subtle">{m.to}</span></span> },
          { key: 's', header: 'Message', render: (m) => <span className="line-clamp-1 text-small">{m.subject ?? m.body}</span> },
          { key: 'w', header: 'Sent', render: (m) => <span className="whitespace-nowrap text-caption">{formatDateTime(m.createdAt)}</span>, hideOnMobile: true }]} />
      {res.error && <p role="alert" className="p-4 text-small text-danger">{res.error}</p>}
      <Modal open={!!open} onClose={() => setOpen(null)} title={open?.subject ?? (open?.channel === 'sms' ? 'SMS' : 'Email')} description={open ? `To ${open.toName ?? ''} <${open.to ?? ''}> · ${formatDateTime(open.createdAt)}` : undefined}>
        <p className="whitespace-pre-wrap text-small text-fg">{open?.body}</p>
      </Modal>
    </Card>
  );
}

/* ------------------------------------------------------------------ demo controls */

function DemoControls({ values, onSaved }: { values: Record<string, unknown>; onSaved: () => Promise<void> }) {
  const navigate = useNavigate();
  const user = useAuth((s) => s.user);
  const context = useAuth((s) => s.context);
  const refreshCounts = useUi((s) => s.refreshCounts);
  const [confirm, setConfirm] = useState(false);
  const [resetting, setResetting] = useState(false);
  const reset = async () => {
    setResetting(true);
    try {
      await api.post('/admin/reset-demo');
      setConfirm(false);
      await refreshCounts();
      toast.success('Demo reset', 'All data has been restored to the starting state.');
      if (user) navigate(HOME[personaOf(user, context)], { replace: true });
    } catch (e) { toast.error('Reset failed', errMsg(e)); } finally { setResetting(false); }
  };
  return (
    <div className="space-y-5">
      <ConfigForm section="demo" title="Demo behaviour" values={values} onSaved={onSaved} only={['injectPaymentFailure', 'allowSameUserChecker', 'injectCoreErrorRate', 'stepFloorMs', 'upiApproveHoldMs']} />
      <Card title="Reset demo" subtitle="Restore every JSON file to the seed so the story can be run again">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="max-w-xl text-small text-fg-muted">Removes every case, policy, payment, claim and message created since the last reset. The four logins stay. This cannot be undone.</p>
          <Button variant="danger" leftIcon={<RotateCcw size={15} />} onClick={() => setConfirm(true)}>Reset demo</Button>
        </div>
      </Card>
      <Modal open={confirm} onClose={() => setConfirm(false)} title="Reset the demo?" size="sm" description="All data returns to the starting state. You stay signed in."
        footer={<div className="flex justify-end gap-2"><Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button><Button variant="danger" loading={resetting} onClick={() => void reset()}>Reset everything</Button></div>}>
        <p className="text-small text-fg-muted"><Badge tone="warn">Irreversible</Badge> Every record created during this session will be removed.</p>
      </Modal>
    </div>
  );
}



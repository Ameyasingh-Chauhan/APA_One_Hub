/** Filing a claim (docs/05 §7, docs/06 §6): pick the policy, say what happened (four picture cards), attach the documents
 *  against the claim checklist, review, submit. Policy validity, period and cover are checked live as green/red strips.
 *  On submit the claim is filed, the files are uploaded against their checklist rows, then WF-07 registers it with its
 *  animated pipeline, and the reference appears with an honest line about what happens next. */
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowRight, Car, CheckCircle2, FileUp, KeyRound, PanelTop, Search, ShieldCheck, Users, X } from 'lucide-react';
import { ChoiceTile } from '@/components/intake/ChoiceTile';
import { ProcessRunner } from '@/components/process/ProcessRunner';
import { Badge, Button, Card, EmptyState, Field, Skeleton, Stepper } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { ClaimType, Precheck, StartedClaimRun } from '@/lib/claimTypes';
import { cn } from '@/lib/cn';
import { formatDate, formatINR } from '@/lib/format';
import type { PolicyRow } from '@/lib/policyTypes';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { ValidityStrips } from './ClaimBits';

const TYPES: { id: ClaimType; title: string; body: string; Icon: typeof Car }[] = [
  { id: 'own_damage', title: 'Accident', body: 'Your vehicle was damaged in an accident.', Icon: Car },
  { id: 'theft', title: 'Theft', body: 'Your vehicle was stolen. It is settled at the IDV.', Icon: KeyRound },
  { id: 'windscreen', title: 'Glass', body: 'The windscreen or windows were broken. Glass carries no depreciation.', Icon: PanelTop },
  { id: 'third_party', title: 'Third party', body: 'Someone else claims against you.', Icon: Users },
];
const STEPS = [{ id: 'policy', label: 'Policy' }, { id: 'what', label: 'What happened' }, { id: 'docs', label: 'Documents' }, { id: 'review', label: 'Review' }];

export function ClaimWizard({ mode, initialPolicyId, base }: { mode: 'customer' | 'broker'; initialPolicyId?: string | null; base: string }) {
  const policies = useApi<PolicyRow[]>('/policies?status=active');
  const [step, setStep] = useState(0);
  const [q, setQ] = useState('');
  const [policyId, setPolicyId] = useState<string | null>(initialPolicyId ?? null);
  const [type, setType] = useState<ClaimType | null>(null);
  const [date, setDate] = useState('');
  const [time, setTime] = useState('');
  const [location, setLocation] = useState('');
  const [description, setDescription] = useState('');
  const [estimate, setEstimate] = useState('');
  const [check, setCheck] = useState<Precheck | null>(null);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [files, setFiles] = useState<Record<string, File[]>>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [run, setRun] = useState<StartedClaimRun | null>(null);
  const [done, setDone] = useState<Record<string, unknown> | null>(null);

  const motor = useMemo(() => (policies.data ?? []).filter((p) => p.product !== 'LIFE'), [policies.data]);
  const shown = motor.filter((p) => !q.trim() || `${p.id} ${p.customerName} ${p.subject}`.toLowerCase().includes(q.trim().toLowerCase()));
  const policy = motor.find((p) => p.id === policyId) ?? null;
  const amount = Number(estimate.replace(/[^\d]/g, '')) || 0;

  // Live policy check: validity, period, cover and an excess estimate, as the details are entered.
  useEffect(() => {
    if (!policyId || !type) return;
    const t = window.setTimeout(() => {
      api.post<Precheck>('/claims/precheck', { policyId, incidentDate: date || null, claimType: type, estimatedLoss: amount })
        .then((r) => { setCheck(r); setCheckError(null); })
        .catch((e) => setCheckError(e instanceof ApiError ? e.message : 'The policy could not be checked.'));
    }, 300);
    return () => window.clearTimeout(t);
  }, [policyId, type, date, amount]);

  const detailsOk = !!type && !!date && location.trim().length > 2 && description.trim().length >= 10 && (amount > 0 || type === 'third_party');
  const required = (check?.checklist ?? []).filter((c) => c.required);
  const missing = required.filter((c) => !(files[c.key]?.length));

  const submit = async () => {
    if (!policyId || !type) return;
    setSubmitting(true);
    setError(null);
    try {
      const filed = await api.post<StartedClaimRun>('/claims', { policyId, incidentDate: date, incidentTime: time || null, incidentLocation: location.trim(),
        description: description.trim(), estimatedLoss: amount, claimType: type, registerNow: false });
      for (const [key, list] of Object.entries(files)) {
        if (!list.length) continue;
        const form = new FormData();
        form.append('key', key);
        list.forEach((f) => form.append('files', f));
        try {
          await api.upload(`/claims/${encodeURIComponent(filed.claimId)}/documents`, form);
        } catch (e) {
          toast.error(`${key.replace(/_/g, ' ')} not uploaded`, e instanceof ApiError ? e.message : 'You can add it from the claim page.');
        }
      }
      setRun(await api.post<StartedClaimRun>(`/claims/${encodeURIComponent(filed.claimId)}/register`));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The claim could not be filed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  if (run) {
    const missingAfter = (done?.missing as string[] | undefined) ?? [];
    return (
      <div className="space-y-5">
        <ProcessRunner requestId={run.requestId} title="Registering your claim" steps={run.steps} onCompleted={(r) => setDone(r)} />
        {done && (
          <Card className="border-ok">
            <div className="flex flex-wrap items-start gap-4">
              <CheckCircle2 size={28} className="shrink-0 text-ok" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="text-h3 font-semibold text-fg">Claim {run.claimId} is registered</p>
                <p className="mt-1 text-small text-fg-muted">
                  {missingAfter.length
                    ? `${mode === 'customer' ? 'We' : 'The customer'} still need${mode === 'customer' ? '' : 's'} to send ${missingAfter.length} document${missingAfter.length === 1 ? '' : 's'} before it can be assessed. ${mode === 'customer' ? 'You can upload them on the claim page.' : ''}`
                    : mode === 'customer' ? 'Your broker is assessing it now. Most claims are decided within 3 working days, and we will tell you at each step.' : 'Every required document is in. Run the assessment from the claim page.'}
                </p>
              </div>
              <Link to={`${base}/${encodeURIComponent(run.claimId)}`}><Button rightIcon={<ArrowRight size={16} />}>Open the claim</Button></Link>
            </div>
          </Card>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <Card><Stepper steps={STEPS} current={step} onStepClick={(i) => setStep(i)} /></Card>

      {step === 0 && (
        <Card title="Which policy is this claim for?" subtitle="Motor policies that are active. Life claims go to APA's life claims desk.">
          {mode === 'broker' && <Field label="Search" placeholder="Policy, name or registration" leftIcon={<Search size={16} />} value={q} onChange={(e) => setQ(e.target.value)} className="mb-4" />}
          {policies.loading && !policies.data ? <Skeleton className="h-32" /> : shown.length === 0 ? (
            <EmptyState icon={<ShieldCheck size={22} />} title="No active motor policy" body="A claim is filed against an active motor policy." />
          ) : (
            <div role="radiogroup" aria-label="Policy" className="grid gap-3 sm:grid-cols-2">
              {shown.slice(0, 12).map((p) => (
                <button key={p.id} type="button" role="radio" aria-checked={policyId === p.id} onClick={() => setPolicyId(p.id)}
                  className={cn('rounded-card border-2 p-4 text-left transition-colors duration-150 focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring',
                    policyId === p.id ? 'border-primary bg-primary-soft' : 'border-border hover:border-border-strong')}>
                  <p className="font-semibold text-fg">{p.subject ?? p.id}</p>
                  <p className="text-caption text-fg-subtle">{p.id}{mode === 'broker' ? ` · ${p.customerName}` : ''}</p>
                  <p className="mt-2 text-small text-fg-muted">{String(p.coverType ?? '').replace(/_/g, ' ')} · IDV {formatINR(p.sumInsured)}</p>
                  <p className="text-caption text-fg-subtle">{formatDate(p.periodFrom)} to {formatDate(p.periodTo)}</p>
                </button>
              ))}
            </div>
          )}
          <div className="mt-5 flex justify-end"><Button disabled={!policy} rightIcon={<ArrowRight size={16} />} onClick={() => setStep(1)}>Continue</Button></div>
        </Card>
      )}

      {step === 1 && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr),340px]">
          <Card title="What happened?" subtitle={policy ? `${policy.subject} · ${policy.id}` : undefined}>
            <fieldset>
              <legend className="mb-2 text-small font-semibold text-fg">Type of claim</legend>
              <div role="radiogroup" className="grid gap-3 sm:grid-cols-2">
                {TYPES.map((t) => <ChoiceTile key={t.id} title={t.title} body={t.body} Icon={t.Icon} selected={type === t.id} onSelect={() => setType(t.id)}
                  tint="bg-primary-soft text-primary-text" ring="border-primary" />)}
              </div>
            </fieldset>
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <Field label="Date of the incident" type="date" value={date} max={new Date().toISOString().slice(0, 10)} onChange={(e) => setDate(e.target.value)} />
              <Field label="Time (approximately)" type="time" value={time} onChange={(e) => setTime(e.target.value)} />
              <Field label="Where it happened" placeholder="e.g. Baner Road, Pune" value={location} onChange={(e) => setLocation(e.target.value)} className="sm:col-span-2" />
              <label className="block text-small sm:col-span-2"><span className="mb-1.5 block font-medium text-fg">Describe what happened</span>
                <textarea rows={3} value={description} onChange={(e) => setDescription(e.target.value)} placeholder="A sentence or two is enough."
                  className="w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring" /></label>
              <Field label="Estimated cost (₹)" inputMode="numeric" placeholder="e.g. 45,000" value={estimate} onChange={(e) => setEstimate(e.target.value)}
                hint={type === 'third_party' ? 'Leave blank if you do not know yet.' : 'Your best guess; the assessor confirms it.'} />
            </div>
            <div className="mt-5 flex justify-between">
              <Button variant="outline" leftIcon={<ArrowLeft size={16} />} onClick={() => setStep(0)}>Back</Button>
              <Button disabled={!detailsOk} rightIcon={<ArrowRight size={16} />} onClick={() => setStep(2)}>Continue</Button>
            </div>
          </Card>
          <Card title="Policy check" subtitle="Checked as you type" className="h-fit lg:sticky lg:top-[88px]">
            {!type ? <p className="text-small text-fg-subtle">Choose the type of claim to check the cover.</p>
              : checkError ? <p role="alert" className="text-small text-danger">{checkError}</p>
                : check ? <ValidityStrips checks={check.checks} compact /> : <Skeleton className="h-40" />}
            {check && (!check.policyActive || !check.incidentInPeriod || !check.coverIncludesClaimType) && (
              <p className="mt-3 text-caption text-fg-muted">You can still file it. APA decides every claim and gives a written reason if it is declined.</p>
            )}
          </Card>
        </div>
      )}

      {step === 2 && (
        <Card title="Documents" subtitle="Attach what you have now. Anything missing can be added later from the claim page.">
          <ul className="divide-y divide-border rounded-card border border-border">
            {(check?.checklist ?? []).map((c) => {
              const list = files[c.key] ?? [];
              return (
                <li key={c.key} className="flex flex-wrap items-center gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-small font-semibold text-fg">{c.label} {!c.required && <span className="font-normal text-fg-subtle">(optional)</span>}</p>
                    <p className="text-caption text-fg-subtle">{list.length ? list.map((f) => f.name).join(', ') : c.hint}</p>
                  </div>
                  {list.length ? <Badge tone="ok" dot>{list.length} file{list.length === 1 ? '' : 's'}</Badge> : <Badge tone={c.required ? 'warn' : 'neutral'} dot>{c.required ? 'Needed' : 'Optional'}</Badge>}
                  {list.length > 0 && <Button size="sm" variant="ghost" aria-label={`Remove ${c.label}`} leftIcon={<X size={14} />} onClick={() => setFiles((f) => ({ ...f, [c.key]: [] }))}>Remove</Button>}
                  <label className="inline-flex">
                    <input type="file" className="sr-only" accept=".pdf,.png,.jpg,.jpeg,.webp" multiple={c.key === 'damage_photos'}
                      onChange={(e) => { const picked = Array.from(e.target.files ?? []); e.target.value = ''; if (picked.length) setFiles((f) => ({ ...f, [c.key]: picked })); }} />
                    <span className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-input border border-border-strong px-3 text-small font-medium text-fg hover:bg-surface-2 focus-within:outline focus-within:outline-2 focus-within:outline-ring">
                      <FileUp size={14} aria-hidden="true" />{list.length ? 'Change' : 'Choose file'}</span>
                  </label>
                </li>
              );
            })}
          </ul>
          {missing.length > 0 && <p className="mt-3 text-caption text-fg-muted">{missing.length} required document{missing.length === 1 ? ' is' : 's are'} not attached yet. The claim is registered anyway and {mode === 'customer' ? 'you are' : 'the customer is'} asked for {missing.length === 1 ? 'it' : 'them'}.</p>}
          <div className="mt-5 flex justify-between">
            <Button variant="outline" leftIcon={<ArrowLeft size={16} />} onClick={() => setStep(1)}>Back</Button>
            <Button rightIcon={<ArrowRight size={16} />} onClick={() => setStep(3)}>Review</Button>
          </div>
        </Card>
      )}

      {step === 3 && policy && type && (
        <Card title="Check and submit">
          <dl className="grid gap-x-8 gap-y-3 text-small sm:grid-cols-2">
            <div><dt className="text-caption text-fg-subtle">Policy</dt><dd className="text-fg">{policy.subject} · {policy.id}</dd></div>
            <div><dt className="text-caption text-fg-subtle">Type</dt><dd className="text-fg">{TYPES.find((t) => t.id === type)?.title}</dd></div>
            <div><dt className="text-caption text-fg-subtle">When</dt><dd className="text-fg">{formatDate(date)}{time ? `, ${time}` : ''}</dd></div>
            <div><dt className="text-caption text-fg-subtle">Where</dt><dd className="text-fg">{location}</dd></div>
            <div className="sm:col-span-2"><dt className="text-caption text-fg-subtle">What happened</dt><dd className="text-fg">{description}</dd></div>
            <div><dt className="text-caption text-fg-subtle">Estimated cost</dt><dd className="tabular text-fg">{amount ? formatINR(amount) : 'Not known yet'}</dd></div>
            <div><dt className="text-caption text-fg-subtle">Documents</dt><dd className="text-fg">{Object.values(files).reduce((s, l) => s + l.length, 0)} attached{missing.length ? `, ${missing.length} still needed` : ''}</dd></div>
          </dl>
          {check && <div className="mt-4"><ValidityStrips checks={check.checks} compact /></div>}
          {error && <p role="alert" className="mt-4 rounded-input bg-danger-soft px-3 py-2 text-small text-danger">{error}</p>}
          <div className="mt-5 flex justify-between">
            <Button variant="outline" leftIcon={<ArrowLeft size={16} />} onClick={() => setStep(2)} disabled={submitting}>Back</Button>
            <Button size="lg" loading={submitting} onClick={() => void submit()}>Submit the claim</Button>
          </div>
        </Card>
      )}
    </div>
  );
}

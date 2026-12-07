import { useMemo, useState } from 'react';
import { AlertTriangle, Sparkles } from 'lucide-react';
import { HitlGate, type ModifySpec } from '@/components/hitl/HitlGate';
import { Badge, Button, Card, Skeleton } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { GateResult, GatesView } from '@/lib/gateTypes';
import { formatDate, formatINR } from '@/lib/format';
import type { PolicyDocLink, PolicyView, Wording } from '@/lib/policyTypes';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { DocList, DocViewer } from './PolicyDocs';

interface EditableField { path: string; label: string; text: string; rows: number }

/** Every piece of prose in the wording that a person may edit, with the path the server understands. */
function editable(w: Wording, cert: Record<string, string | null> | undefined): EditableField[] {
  const f = (path: string, label: string, text: string | null | undefined, rows = 3): EditableField => ({ path, label, text: text ?? '', rows });
  return [
    f('preamble', 'Operative clause', w.preamble),
    f('coverDescription', 'What the cover does', w.coverDescription, 6),
    ...w.clauses.flatMap((c, i) => [f(`clauses.${i}.title`, `Clause ${i + 1} title`, c.title, 1), f(`clauses.${i}.body`, `Clause ${i + 1}: ${c.title}`, c.body)]),
    ...w.conditionsPrecedent.map((t, i) => f(`conditionsPrecedent.${i}`, `Condition ${i + 1}`, t, 2)),
    ...w.generalExceptions.map((t, i) => f(`generalExceptions.${i}`, `Exception ${i + 1}`, t, 2)),
    f('claimsProcedure', 'Claims procedure', w.claimsProcedure),
    f('statutoryNotice', 'Statutory notice', w.statutoryNotice),
    f('intermediaryNotice', 'Intermediary notice', w.intermediaryNotice, 2),
    ...Object.entries(cert ?? {}).filter(([, v]) => typeof v === 'string').map(([k, v]) => f(`cert.${k}`, `Certificate: ${k.replace(/([A-Z])/g, ' $1').toLowerCase()}`, v as string, 2)),
  ];
}

const hasFigure = (t: string) => /\d/.test(t.replace(/\{\{[A-Z_]+\}\}/g, ''));

/** Gate 6 · Modify. The prose can be edited; a figure cannot be typed in (use a token) so the documents can never disagree with the quote. */
function WordingEditor({ caseId, policy, onSaved, onDone }: { caseId: string; policy: PolicyView; onSaved: () => void; onDone: () => void }) {
  const fields = useMemo(() => editable(policy.wording as Wording, policy.certificateWording as Record<string, string | null> | undefined), [policy]);
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const changed = fields.filter((f) => edits[f.path] !== undefined && edits[f.path] !== f.text);
  const figure = changed.find((f) => hasFigure(edits[f.path] as string));

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/cases/${caseId}/gates/6/modify`, { changes: changed.map((f) => ({ path: f.path, before: f.text, after: edits[f.path], reason: reason.trim() })) });
      toast.success('Wording saved', 'The schedule, policy document and certificate have been regenerated with your edits.');
      onSaved();
      onDone();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'That was not saved.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-[74vh] flex-col gap-3">
      <p className="text-small text-fg-muted">Edit the prose. Do not type amounts or dates: write a figure as a token such as <code className="rounded bg-surface-2 px-1">{'{{SUM_INSURED}}'}</code> and the portal inserts the value from the quote.</p>
      <details className="rounded-input border border-border px-3 py-2 text-caption text-fg-muted">
        <summary className="cursor-pointer font-medium text-fg">Tokens available and what they print now</summary>
        <ul className="mt-2 grid gap-x-4 gap-y-1 sm:grid-cols-2">{Object.entries(policy.tokens ?? {}).map(([k, v]) => <li key={k}><code>{`{{${k}}}`}</code> <span className="text-fg">{v}</span></li>)}</ul>
      </details>
      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
        {fields.map((f) => {
          const v = edits[f.path] ?? f.text;
          const bad = edits[f.path] !== undefined && hasFigure(v);
          return (
            <label key={f.path} className="block">
              <span className="mb-1 block text-caption font-medium text-fg-subtle">{f.label}{edits[f.path] !== undefined && edits[f.path] !== f.text && <span className="ml-2 text-primary-text">edited</span>}</span>
              <textarea value={v} rows={f.rows} onChange={(e) => setEdits((s) => ({ ...s, [f.path]: e.target.value }))} aria-invalid={bad || undefined}
                className={`w-full rounded-input border bg-surface px-3 py-2 text-small text-fg ${bad ? 'border-danger' : 'border-border-strong'}`} />
              {bad && <span role="alert" className="mt-1 block text-caption text-danger">This contains a figure. Use a token instead.</span>}
            </label>
          );
        })}
      </div>
      <label className="block"><span className="mb-1 block text-small font-medium text-fg">Why are you changing it? (required)</span>
        <input value={reason} onChange={(e) => setReason(e.target.value)} className="h-10 w-full rounded-input border border-border-strong bg-surface px-3 text-small" placeholder="e.g. Aligned with the house style" /></label>
      {error && <p role="alert" className="text-small text-danger">{error}</p>}
      <div className="flex gap-2">
        <Button onClick={() => void save()} loading={busy} disabled={changed.length === 0 || !reason.trim() || !!figure}>Save {changed.length > 0 ? `${changed.length} change${changed.length === 1 ? '' : 's'}` : 'changes'}</Button>
        <Button variant="outline" onClick={onDone}>Cancel</Button>
      </div>
    </div>
  );
}

/** The policy waiting to be issued: what the wording says and why, the four documents, and the decision (gate 6). */
export function IssuanceReview({ caseId, gates, onChanged, onDecided }: { caseId: string; gates: GatesView; onChanged: () => void; onDecided: (r: GateResult) => void }) {
  const pol = useApi<PolicyView | null>(`/cases/${encodeURIComponent(caseId)}/policy`);
  const [doc, setDoc] = useState<PolicyDocLink | null>(null);
  const g6 = gates.gates.find((g) => g.stage === 6);
  const p = pol.data;
  if (pol.error) return <Card><p role="alert" className="text-small text-danger">{pol.error} <button type="button" className="font-semibold underline" onClick={() => void pol.refetch()}>Retry</button></p></Card>;
  if (!p || !p.filled || !p.wording) return <Skeleton className="h-64" />;
  const ai = p.wordingSource === 'vertex' || p.wordingSource === 'edited';
  const life = p.product === 'LIFE';

  const modify: ModifySpec = { title: 'Edit the wording', label: 'Edit wording', render: (close) => <WordingEditor caseId={caseId} policy={p} onSaved={() => { void pol.refetch(); onChanged(); }} onDone={close} /> };
  const stepFor = (key: string) => (p.rationale ?? []).find((s) => s.claim.toLowerCase().includes(key.replace(/_/g, ' ')) || s.ruleIds.some((r) => (p.wording?.clauses.find((c) => c.key === key)?.ruleIds ?? []).includes(r)));

  return (
    <div className="space-y-4">
      <Card title={`Policy ${p.id} is ready to issue`} subtitle={`${p.subject ?? ''} · version ${p.version ?? 1} · drafted ${p.draftedAt ? formatDate(p.draftedAt) : ''}`}
        actions={<Badge tone={ai ? 'info' : 'warn'} dot>{p.wordingSource === 'vertex' ? 'Wording drafted by AI' : p.wordingSource === 'edited' ? 'AI wording, edited by you' : 'Standard wording'}</Badge>}>
        <dl className="grid gap-3 sm:grid-cols-4">
          <div><dt className="text-caption text-fg-subtle">Total payable to APA</dt><dd className="tabular text-h3 font-semibold">{formatINR(p.grossPremium)}</dd></div>
          <div><dt className="text-caption text-fg-subtle">Suggested broker payout</dt><dd className="tabular text-h3 font-semibold">{formatINR(p.commission ?? 0)}</dd></div>
          <div><dt className="text-caption text-fg-subtle">APA's share</dt><dd className="tabular text-h3 font-semibold">{formatINR(p.netToInsurer ?? 0)}</dd></div>
          <div><dt className="text-caption text-fg-subtle">Period</dt><dd className="text-small font-medium">{formatDate(p.periodFrom)} to {formatDate(p.periodTo)}</dd></div>
        </dl>
        <p className="mt-3 flex items-start gap-2 text-small text-fg-muted"><Sparkles size={15} className="mt-0.5 shrink-0 text-info" aria-hidden="true" />
          Every amount, limit and date in these documents is the one the customer accepted. The AI wrote prose only{ai ? '' : ' (and was not used this time)'}; a figure it wrote would have been refused.
          Issuing creates APA's payment link, which the broker forwards to the customer.</p>
        {p.wordingNote && <p className="mt-2 flex items-start gap-2 text-small text-warn"><AlertTriangle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />{p.wordingNote}</p>}
        <h3 className="mb-2 mt-5 text-small font-semibold text-fg">The four documents</h3>
        <DocList docs={p.documents} onOpen={setDoc} />
        {!life && p.dmvicRef && <p className="mt-2 text-caption text-fg-subtle">Certificate lodged as <span className="font-mono">{p.dmvicRef}</span>.</p>}
      </Card>

      <Card title="What the policy says" subtitle="Read it as the customer will. Each clause shows the rule it comes from.">
        <p className="text-small text-fg">{p.filled.preamble}</p>
        {p.filled.coverDescription.split('\n').filter(Boolean).map((t, i) => <p key={i} className="mt-2 text-small text-fg-muted">{t}</p>)}
        <ul className="mt-4 divide-y divide-border rounded-input border border-border">
          {p.filled.clauses.map((c, i) => {
            const why = stepFor(c.key);
            return (
              <li key={c.key} className="px-3 py-2.5">
                <p className="flex flex-wrap items-center gap-2 text-small font-semibold text-fg">{i + 1}. {c.title}
                  {c.ruleIds.map((r) => <span key={r} className="rounded bg-surface-2 px-1 font-mono text-[10px] font-normal text-fg-subtle">{r}</span>)}</p>
                <p className="mt-0.5 text-small text-fg-muted">{c.body}</p>
                <p className="mt-0.5 text-caption text-fg-subtle">Included because: {why?.working ?? c.triggeredBy}</p>
              </li>
            );
          })}
        </ul>
        {(p.omitted?.length ?? 0) > 0 && <div className="mt-3 rounded-input bg-surface-2 p-3"><p className="text-caption font-semibold text-fg">Left out because no rule provides it</p>
          <ul className="mt-1 list-disc pl-5 text-caption text-fg-muted">{p.omitted?.map((o) => <li key={o}>{o}</li>)}</ul></div>}
      </Card>

      {g6 && g6.open && (
        <HitlGate caseId={caseId} gate={g6} modify={modify} onDecided={onDecided} onChanged={onChanged}
          summary={<p className="text-small text-fg-muted">Issuing the policy sends the documents and the debit note to the broker. Nothing reaches the customer until the broker sends the payment link.</p>}
          approveLabel="Issue the policy" rejectLabel="Regenerate" rejectPrompt="What should be different when the documents are regenerated?"
          approveConfirm={{ title: `Issue ${p.id}`, confirm: 'Issue it', noteLabel: 'A note for the broker (optional)',
            body: <p>The policy and its debit note ({p.debitNoteId}) go to {p.debitNote ? 'the broker' : 'the broker'}. The premium is {formatINR(p.grossPremium)}, as accepted.</p> }} />
      )}
      <DocViewer doc={doc} onClose={() => setDoc(null)} />
    </div>
  );
}

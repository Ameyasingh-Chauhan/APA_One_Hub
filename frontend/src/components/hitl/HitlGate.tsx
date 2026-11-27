import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Check, ChevronDown, Lock, Pencil, RotateCcw, ShieldAlert, X } from 'lucide-react';
import { Badge, Button, Card, Drawer, Modal, Tooltip } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatRelative } from '@/lib/format';
import type { GateChange, GateResult, GateRow } from '@/lib/gateTypes';
import { anime, animate, drawPath, prefersReducedMotion, shake } from '@/lib/motion';

export interface ModifySpec {
  /** Drawer heading, e.g. "Correct the extracted data" */
  title: string;
  /** Button label, e.g. "Modify" */
  label?: string;
  render: (close: () => void) => ReactNode;
}

const display = (v: unknown): string => (v === null || v === undefined || v === '' ? 'empty' : typeof v === 'boolean' ? (v ? 'Yes' : 'No') : String(v));

/** The three controls every gate has, always in this order and always looking the same:
 *  Approve (solid green), Modify (white outline), Reject (outline red). It shows what the server says is blocking
 *  Approve, takes a reason for Reject (and, at intake and OCR review, what to ask the customer for), keeps a
 *  decided gate as a read-only receipt with an audited Reopen, and treats Modify as preparation, not a decision. */
export interface RejectOption {
  id: string;
  /** the choice, e.g. "Request information" */
  label: string;
  hint: string;
  /** the confirm button, e.g. "Send back to the broker" */
  confirm: string;
}

export interface ApproveConfirm {
  title: string;
  body: ReactNode;
  /** optional note that travels with the decision (e.g. a covering note to the customer) */
  noteLabel?: string;
  confirm: string;
}

export function HitlGate({ caseId, gate, requestable = [], summary, modify, onDecided, onChanged, approveLabel: approveLabelProp, rejectLabel = 'Reject',
  rejectOptions, rejectPrompt, approveConfirm, readOnlyNote, decisionPath }: {
  caseId: string;
  /** where the decision is posted; defaults to the case gate (a claim's gate 8 passes `/claims/{id}/gates/8/decision`) */
  decisionPath?: string;
  gate: GateRow;
  /** gate-specific wording for the approve button (e.g. "Accept the risk") */
  approveLabel?: string;
  rejectLabel?: string;
  /** several ways to say no (decline, or refer back): the person picks one; its id is sent as `outcome` */
  rejectOptions?: RejectOption[];
  rejectPrompt?: string;
  /** a sheet shown before approving (e.g. what will be sent to the customer) */
  approveConfirm?: ApproveConfirm;
  /** shown instead of the controls when the gate is open but not this person's to decide */
  readOnlyNote?: string;
  /** documents the broker can ask the customer for when rejecting (stages 1 and 2) */
  requestable?: { key: string; label: string }[];
  summary?: ReactNode;
  modify?: ModifySpec;
  onDecided: (result: GateResult) => void;
  /** after anything that changes the gate without deciding it (a reopen) */
  onChanged: () => void;
}) {
  const [mode, setMode] = useState<'idle' | 'rejecting' | 'reopening'>('idle');
  const [comment, setComment] = useState('');
  const [items, setItems] = useState<string[]>([]);
  const [busy, setBusy] = useState<'approve' | 'reject' | 'reopen' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drawer, setDrawer] = useState(false);
  const [done, setDone] = useState<'approve' | null>(null);
  const [outcome, setOutcome] = useState<string | null>(null);
  const [sheet, setSheet] = useState(false);
  const card = useRef<HTMLDivElement>(null);
  const ring = useRef<HTMLSpanElement>(null);
  const tick = useRef<SVGPathElement>(null);

  useEffect(() => {
    setMode('idle');
    setComment('');
    setItems([]);
    setError(null);
    setBusy(null);
    setDone(null);
    setOutcome(null);
    setSheet(false);
  }, [gate.stage, gate.status, gate.phase]);

  const decide = async (decision: 'approve' | 'reject') => {
    setBusy(decision);
    setError(null);
    try {
      const res = await api.post<GateResult>(decisionPath ?? `/cases/${caseId}/gates/${gate.stage}/decision`, {
        decision, comment: comment.trim() || null, requestedItems: decision === 'reject' && asksCustomer ? items : undefined,
        outcome: decision === 'reject' ? (outcome ?? rejectOptions?.[0]?.id) : undefined,
      });
      if (decision === 'approve' && !prefersReducedMotion()) {
        // The button fills, a tick is drawn over it, the card flashes a green ring; then the next stage appears.
        setDone('approve');
        requestAnimationFrame(() => {
          drawPath(tick.current, 240);
          if (ring.current) animate({ targets: ring.current, scale: [0.985, 1.03], opacity: [0.9, 0], duration: 520, easing: 'easeOutCubic' });
        });
        window.setTimeout(() => onDecided(res), 520);
      } else {
        if (decision === 'reject') {
          shake(card.current);
          if (ring.current) {
            ring.current.style.borderColor = 'var(--danger)';
            animate({ targets: ring.current, scale: [0.985, 1.03], opacity: [0.9, 0], duration: 460, easing: 'easeOutCubic' });
          }
        }
        window.setTimeout(() => onDecided(res), decision === 'reject' && !prefersReducedMotion() ? 380 : 0);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'That did not go through. Please try again.');
      if (decision === 'reject') shake(card.current);
      setBusy(null);
      setDone(null);
    }
  };

  const reopen = async () => {
    setBusy('reopen');
    setError(null);
    try {
      await api.post(`/cases/${caseId}/gates/${gate.stage}/reopen`, { comment: comment.trim() });
      onChanged();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not reopen it. Please try again.');
    } finally {
      setBusy(null);
    }
  };

  const decided = gate.status === 'approved' || gate.status === 'rejected';
  // The customer is asked (with a checklist of what to send) at intake and OCR review, and at the proposal when the broker picks that.
  const asksCustomer = gate.stage <= 2 || (outcome ?? rejectOptions?.[0]?.id) === 'ask_customer';
  const first = gate.blockers[0];

  /* ---- a decided gate is a receipt ---- */
  if (decided && !gate.open) {
    return (
      <Card className={cn(gate.status === 'approved' ? 'border-ok' : 'border-danger')}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-2 text-h3 font-semibold text-fg">
              <span className={cn('grid h-6 w-6 place-items-center rounded-full text-surface', gate.status === 'approved' ? 'bg-ok' : 'bg-danger')}>
                {gate.status === 'approved' ? <Check size={14} strokeWidth={3} aria-hidden="true" /> : <X size={14} strokeWidth={3} aria-hidden="true" />}
              </span>
              Gate {gate.stage} · {gate.name}
              <Badge tone={gate.status === 'approved' ? 'ok' : 'danger'} dot>{gate.status === 'approved' ? 'Approved' : 'Rejected'}</Badge>
            </p>
            <p className="mt-1 text-small text-fg-muted">
              {gate.byName ?? 'Someone'} · {gate.at ? formatRelative(gate.at) : ''}
            </p>
            {gate.comment && <p className="mt-2 rounded-input bg-surface-2 px-3 py-2 text-small text-fg">“{gate.comment}”</p>}
          </div>
          {gate.canReopen && mode === 'idle' && <Button variant="outline" size="sm" leftIcon={<RotateCcw size={14} />} onClick={() => setMode('reopening')}>Reopen</Button>}
        </div>
        {gate.makerChecker?.required && (
          <p className="mt-2 text-small text-fg-muted">Maker: {gate.makerChecker.makerName ?? 'the underwriter'}{gate.makerChecker.checker ? ` · checked by ${gate.makerChecker.checkerName ?? 'a second underwriter'}${gate.makerChecker.checker.sameAsMaker ? ' (demo: the same person)' : ''}` : ''}. {gate.makerChecker.reasons.join('; ')}</p>
        )}
        <Changes changes={gate.modifications} />
        {mode === 'reopening' && (
          <Composer label="Why are you reopening it?" value={comment} onChange={setComment} error={error}
            confirm={<Button size="sm" loading={busy === 'reopen'} disabled={comment.trim().length < 3} onClick={() => void reopen()}>Reopen this gate</Button>}
            onCancel={() => { setMode('idle'); setError(null); }} />
        )}
      </Card>
    );
  }

  /* ---- not open ---- */
  if (!gate.open) {
    return (
      <Card>
        <p className="flex items-center gap-2 text-small text-fg-muted"><Lock size={15} aria-hidden="true" />Gate {gate.stage} · {gate.name} is not open yet.</p>
      </Card>
    );
  }

  /* ---- open, but not for this person ---- */
  if (!gate.canDecide) {
    return (
      <Card>
        <p className="flex items-center gap-2 text-small text-fg-muted"><ShieldAlert size={15} aria-hidden="true" />
          {readOnlyNote ?? `Gate ${gate.stage} · ${gate.name} is waiting for the ${gate.phase === 'customer' ? 'customer' : gate.actor}.`}</p>
      </Card>
    );
  }

  /* ---- open and yours to decide ---- */
  const approveLabel = approveLabelProp ?? (gate.stage === 1 ? 'Approve and read the documents' : 'Approve');
  const APPROVE = (
    <Button variant="success" size="lg" loading={busy === 'approve' && !done} disabled={gate.blockers.length > 0 || busy !== null}
                      leftIcon={done === 'approve' ? (
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path ref={tick} d="M5 12.5l4.5 4.5L19 7.5" /></svg>
                      ) : <Check size={18} strokeWidth={3} aria-hidden="true" />}
                      onClick={() => (approveConfirm ? setSheet(true) : void decide('approve'))}>
                      {done === 'approve' ? 'Approved' : approveLabel}
                    </Button>
  );
  return (
    <div ref={card} className="relative">
      <span ref={ring} aria-hidden="true" className="pointer-events-none absolute inset-0 rounded-card border-2 border-ok opacity-0" />
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-2 text-h3 font-semibold text-fg">
              <span className="grid h-6 min-w-6 place-items-center rounded-full bg-primary-solid px-1.5 text-caption font-bold text-primary-solid-fg">{gate.stage}</span>
              {gate.name}
              {gate.status === 'pending' && gate.history.length > 0 && <Badge tone="info">Reopened</Badge>}
            </p>
            <p className="mt-1 text-small text-fg-muted">{gate.subtitle}</p>
          </div>
          {gate.modifications.length > 0 && <Badge tone="info">{gate.modifications.length} change{gate.modifications.length === 1 ? '' : 's'} recorded</Badge>}
        </div>

        {summary && <div className="mt-4">{summary}</div>}

        {gate.blockers.length > 0 && (
          <div role="status" className="mt-4 rounded-input border border-warn bg-warn-soft px-3 py-2.5">
            <p className="text-small font-semibold text-fg">Before you can approve</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-small text-fg-muted">{gate.blockers.map((b) => <li key={b}>{b}</li>)}</ul>
          </div>
        )}

        {mode === 'rejecting' ? (
          <Composer label={rejectPrompt ?? (asksCustomer ? 'What is wrong, and what should the customer send?' : 'Why is it being sent back?')} value={comment} onChange={setComment} error={error}
            extra={(rejectOptions?.length || (asksCustomer && requestable.length > 0)) ? (
              <>
              {rejectOptions && rejectOptions.length > 0 && (
              <fieldset className="mt-3">
                  <legend className="text-small font-medium text-fg">What happens next</legend>
                  <div className="mt-1.5 grid gap-1.5 sm:grid-cols-2" role="radiogroup">
                    {rejectOptions.map((o) => {
                      const on = (outcome ?? rejectOptions[0]?.id) === o.id;
                      return (
                        <label key={o.id} className={cn('flex cursor-pointer items-start gap-2 rounded-input border px-3 py-2 text-small', on ? 'border-danger bg-danger-soft' : 'border-border hover:bg-surface-2')}>
                          <input type="radio" name="reject-outcome" className="mt-1 h-4 w-4 accent-[var(--danger)]" checked={on} onChange={() => setOutcome(o.id)} />
                          <span><span className="block font-medium text-fg">{o.label}</span><span className="block text-caption text-fg-subtle">{o.hint}</span></span>
                        </label>
                      );
                    })}
                  </div>
                </fieldset>
              )}
              {asksCustomer && requestable.length > 0 && (
              <fieldset className="mt-3">
                  <legend className="text-small font-medium text-fg">Ask the customer for</legend>
                  <div className="mt-1.5 grid gap-1.5 sm:grid-cols-2">
                    {requestable.map((r) => (
                      <label key={r.key} className="flex cursor-pointer items-center gap-2 rounded-input border border-border px-3 py-2 text-small text-fg hover:bg-surface-2">
                        <input type="checkbox" className="h-4 w-4 accent-[var(--primary)]" checked={items.includes(r.key)}
                          onChange={(e) => setItems((x) => (e.target.checked ? [...x, r.key] : x.filter((k) => k !== r.key)))} />
                        {r.label}
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}
              </>
            ) : null}
            confirm={<Button variant="danger" size="sm" loading={busy === 'reject'} disabled={comment.trim().length < 3} onClick={() => void decide('reject')}>
              {rejectOptions ? (rejectOptions.find((o) => o.id === (outcome ?? rejectOptions[0]?.id))?.confirm ?? 'Send back') : gate.stage <= 2 ? 'Send back to the customer' : 'Send back'}</Button>}
            onCancel={() => { setMode('idle'); setError(null); }} />
        ) : (
          <>
            {error && <p role="alert" className="mt-4 rounded-input border border-danger bg-danger-soft px-3 py-2 text-small text-danger">{error}</p>}
            <div className="mt-5 flex flex-wrap items-center gap-2">
              {/* Approve · Modify · Reject: this order, at every gate */}
              {first ? (
                <Tooltip content={first} side="top"><span className="inline-flex">{APPROVE}</span></Tooltip>
              ) : APPROVE}
              {modify && <Button variant="outline" size="lg" leftIcon={<Pencil size={16} aria-hidden="true" />} onClick={() => setDrawer(true)} disabled={busy !== null}>{modify.label ?? 'Modify'}</Button>}
              <Button variant="danger" size="lg" leftIcon={<X size={16} aria-hidden="true" />} onClick={() => setMode('rejecting')} disabled={busy !== null}>{rejectLabel}</Button>
            </div>
          </>
        )}
        <Changes changes={gate.modifications} compact />
      </Card>
      {approveConfirm && (
        <Modal open={sheet} onClose={() => busy === null && setSheet(false)} dismissible={busy === null} size="md" title={approveConfirm.title}
          footer={<><Button variant="outline" onClick={() => setSheet(false)} disabled={busy !== null}>Cancel</Button>
            <Button variant="success" loading={busy === 'approve'} onClick={() => { setSheet(false); void decide('approve'); }}>{approveConfirm.confirm}</Button></>}>
          <div className="space-y-3 text-small text-fg-muted">
            {approveConfirm.body}
            {approveConfirm.noteLabel && (
              <label className="block"><span className="mb-1 block font-medium text-fg">{approveConfirm.noteLabel}</span>
                <textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={3}
                  className="w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none" /></label>
            )}
          </div>
        </Modal>
      )}
      {modify && (
        <Drawer open={drawer} onClose={() => setDrawer(false)} title={modify.title} description="Saving records each change on this gate. It stays open: changing something is not a decision." width="lg">
          {modify.render(() => { setDrawer(false); onChanged(); })}
        </Drawer>
      )}
    </div>
  );
}

function Composer({ label, value, onChange, error, extra, confirm, onCancel }: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  error: string | null;
  extra?: ReactNode;
  confirm: ReactNode;
  onCancel: () => void;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    ref.current?.focus();
    if (ref.current?.parentElement && !prefersReducedMotion()) {
      anime({ targets: ref.current.parentElement, opacity: [0, 1], translateY: [8, 0], duration: 200, easing: 'easeOutCubic' });
    }
  }, []);
  return (
    <div className="mt-4 rounded-card border border-border bg-surface-2 p-4">
      <label className="block text-small font-medium text-fg" htmlFor="gate-comment">{label}</label>
      <textarea id="gate-comment" ref={ref} value={value} onChange={(e) => onChange(e.target.value)} rows={3}
        className="mt-1.5 w-full rounded-input border border-border-strong bg-surface p-3 text-body text-fg focus:border-ring focus:outline-none focus:ring-[3px] focus:ring-[color-mix(in_srgb,var(--ring)_30%,transparent)]" />
      {extra}
      {error && <p role="alert" className="mt-3 text-small text-danger">{error}</p>}
      <div className="mt-3 flex flex-wrap gap-2">{confirm}<Button variant="ghost" size="sm" onClick={onCancel}>Cancel</Button></div>
    </div>
  );
}

function Changes({ changes, compact = false }: { changes: GateChange[]; compact?: boolean }) {
  const real = changes.filter((c) => c.kind !== 'confirm');
  if (real.length === 0) return null;
  return (
    <details className={cn('group', compact ? 'mt-4' : 'mt-3')}>
      <summary className="flex cursor-pointer list-none items-center gap-1.5 text-small font-medium text-fg-muted hover:text-fg">
        <ChevronDown size={14} className="transition-transform duration-200 group-open:rotate-180" aria-hidden="true" />
        {real.length} change{real.length === 1 ? '' : 's'} on this gate
      </summary>
      <ul className="mt-2 space-y-1.5">
        {real.map((c, i) => (
          <li key={`${c.path}-${i}`} className="rounded-input bg-surface-2 px-3 py-2 text-small">
            <span className="font-mono text-caption text-fg-subtle">{c.path}</span>
            <span className="block text-fg">{display(c.before)} <span className="text-fg-subtle">→</span> <strong>{display(c.after)}</strong></span>
            {c.reason && <span className="block text-caption text-fg-subtle">{c.reason}</span>}
          </li>
        ))}
      </ul>
    </details>
  );
}

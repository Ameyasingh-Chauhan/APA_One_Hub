import { useEffect, useRef, useState } from 'react';
import { Cell, Pie, PieChart, Tooltip } from 'recharts';
import { ChartTip } from '@/components/charts/ChartKit';
import { useChartTheme } from '@/theme/ThemeProvider';
import { Check, ChevronDown, ShieldCheck, Sparkles } from 'lucide-react';
import { Badge, Button } from '@/components/ui';
import { cn } from '@/lib/cn';
import { formatDate, formatKES } from '@/lib/format';
import { countUp, D, prefersReducedMotion } from '@/lib/motion';
import type { OptionWords, Quote, QuoteOption, QuoteWords } from '@/lib/quoteTypes';
import type { ProductId } from '@/lib/caseTypes';

const LABEL: Record<string, string> = {
  idv: 'Your vehicle, up to the IDV', thirdPartyProperty: 'Third-party property damage', thirdPartyInjury: 'Third-party injury or death', ownerDriverPA: 'Compulsory PA (owner-driver)',
  compulsoryDeductible: 'Compulsory deductible', partsDepreciation: 'Depreciation on parts',
  deathBenefit: 'Paid to your family on death', accidentalDeath: 'If death is by accident', criticalIllness: 'On a listed serious illness', premiumWaiver: 'Premium waiver',
  suicideExclusion: 'Suicide', naturalDeathWaiting: 'Death from natural causes', criticalIllnessWaiting: 'Serious illness waiting period',
};
const COVER: Record<string, string> = { comprehensive: 'Comprehensive (package)', own_damage: 'Standalone own damage', third_party: 'Third-party only',
  term: 'Term life', whole_life: 'Whole life', endowment: 'Endowment', education: 'Education plan', funeral: 'Funeral cover' };
export const label = (k: string) => LABEL[k] ?? k.replace(/([A-Z])/g, ' $1').replace(/^./, (c) => c.toUpperCase());
const val = (v: number | string) => (typeof v === 'number' ? formatKES(v) : v);

/** A number that counts to its new value (so a re-rate is seen happening, not just replaced). */
export function Money({ value, className }: { value: number; className?: string }) {
  const [v, setV] = useState(value);
  const last = useRef(value);
  useEffect(() => {
    const stop = countUp(last.current, value, setV, D.slow);
    last.current = value;
    return stop;
  }, [value]);
  return <span className={cn('tabular', className)}>{formatKES(v)}</span>;
}

/** Where the premium goes: a small donut (2px surface gaps, categorical slots in fixed order) with the amounts in the legend. */
function Donut({ b }: { b: QuoteOption['breakdown'] }) {
  const c = useChartTheme();
  const motor = b.idv !== undefined;
  const basic = b.basicPremium + b.loadings.reduce((n, l) => n + l.amount, 0) - b.ncd.amount;
  const addons = b.extras.filter((e) => e.kind !== 'liability').reduce((n, l) => n + l.amount, 0);
  const liability = b.extras.filter((e) => e.kind === 'liability').reduce((n, l) => n + l.amount, 0);
  const levies = b.levies.reduce((n, l) => n + l.amount, 0);
  const data = [{ name: motor ? 'Own damage' : 'Basic premium and loadings', value: basic, fill: c.series[0] ?? c.blue },
    { name: motor ? 'Add-ons' : 'Riders', value: addons, fill: c.series[1] ?? c.blue },
    { name: 'Third party and PA', value: liability, fill: c.series[3] ?? c.blue },
    { name: 'GST', value: levies, fill: c.series[2] ?? c.blue }].filter((d) => d.value > 0);
  const total = data.reduce((n, d) => n + d.value, 0);
  return (
    <div className="flex items-center gap-3">
      <PieChart width={76} height={76} role="img" aria-label={`How the premium is made up: ${data.map((d) => `${d.name} ${formatKES(d.value)}`).join(', ')}`}>
        <Pie data={data} dataKey="value" nameKey="name" innerRadius={22} outerRadius={36} paddingAngle={data.length > 1 ? 3 : 0} cornerRadius={3} stroke={c.surface} strokeWidth={2}
          isAnimationActive={!prefersReducedMotion()} animationDuration={500}>
          {data.map((d) => <Cell key={d.name} fill={d.fill} />)}
        </Pie>
        <Tooltip content={<ChartTip format="kes" />} wrapperStyle={{ zIndex: 20 }} />
      </PieChart>
      <ul className="min-w-0 space-y-0.5 text-caption text-fg-muted">
        {data.map((d) => (
          <li key={d.name} className="flex items-center gap-1.5">
            <span className="h-2 w-2 shrink-0 rounded-[2px]" style={{ background: d.fill }} aria-hidden="true" />
            <span className="truncate">{d.name}</span>
            <span className="ml-auto pl-2 font-medium tabular-nums text-fg">{total ? Math.round((d.value / total) * 100) : 0}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Row({ k, v, strong, sub, rule }: { k: string; v: string; strong?: boolean; sub?: string | null; rule?: string }) {
  return (
    <div className={cn('flex items-baseline justify-between gap-3 py-1', strong && 'border-t border-border pt-2 font-semibold text-fg')}>
      <span className="min-w-0 text-small text-fg-muted">
        <span className={strong ? 'text-fg' : ''}>{k}</span>
        {rule && <span className="ml-1.5 rounded bg-surface-2 px-1 font-mono text-[10px] text-fg-subtle">{rule}</span>}
        {sub && <span className="block text-caption text-fg-subtle">{sub}</span>}
      </span>
      <span className="tabular shrink-0 text-small text-fg">{v}</span>
    </div>
  );
}

export function Breakdown({ b }: { b: QuoteOption['breakdown'] }) {
  const motor = b.idv !== undefined;
  const idvBasis = b.basicBasis.idvBasis as { declaredValue?: number; ageYears?: number; depreciationRate?: number } | null | undefined;
  const addons = b.extras.filter((e) => e.kind !== 'liability');
  const liability = b.extras.filter((e) => e.kind === 'liability');
  return (
    <div>
      {motor && idvBasis && (
        <Row k="Insured Declared Value (IDV)" v={formatKES(b.idv)} rule="MP-IDV-01"
          sub={`${formatKES(idvBasis.declaredValue)} less ${Math.round((idvBasis.depreciationRate ?? 0) * 100)}% depreciation (vehicle ${idvBasis.ageYears ?? 0} year${idvBasis.ageYears === 1 ? '' : 's'} old)`} />
      )}
      {(!motor || b.basicPremium > 0) && (
        <Row k={motor ? 'Own damage premium' : 'Basic premium'} v={formatKES(b.basicPremium)}
          sub={motor && typeof b.basicBasis.working === 'string' ? b.basicBasis.working : null} rule={motor ? 'MP-RATE-01' : undefined} />
      )}
      {b.loadings.map((l) => <Row key={l.key} k={l.label} v={formatKES(l.amount)} rule={l.ruleId} sub={l.reason} />)}
      {b.ncd.amount > 0 && <Row k={`${motor ? 'No Claim Bonus' : 'No-claim discount'} (${Math.round(b.ncd.rate * 100)}%, ${b.ncd.claimFreeYears} year${b.ncd.claimFreeYears === 1 ? '' : 's'})`} v={`− ${formatKES(b.ncd.amount)}`} rule="MP-NCD-01" />}
      {addons.map((e) => <Row key={e.key} k={e.label} v={formatKES(e.amount)} rule={e.ruleId} />)}
      {liability.length > 0 && <p className="mb-0.5 mt-2 text-caption font-medium uppercase tracking-wide text-fg-subtle">Fixed by IRDAI and the Motor Vehicles Act</p>}
      {liability.map((e) => <Row key={e.key} k={e.label} v={formatKES(e.amount)} rule={e.ruleId} />)}
      <Row k="Net premium" v={formatKES(b.subtotal)} strong />
      <p className="mb-0.5 mt-2 text-caption font-medium uppercase tracking-wide text-fg-subtle">Tax, collected for the Government of India</p>
      {b.levies.map((l) => <Row key={l.key} k={l.label} v={formatKES(l.amount)} rule={l.ruleId} />)}
      <Row k="Total payable to APA" v={formatKES(b.totalPayable)} strong />
      {(b.notes ?? []).map((n) => <p key={n} className="mt-1 text-caption text-warn">{n}</p>)}
    </div>
  );
}

/** The insurer's quote as cards: name, price, what is included, and the working behind the price. In the broker's and the
 *  underwriter's view each card has "Why this premium?"; in the customer's it is a choice with plain words under it. */
export function QuoteOptions({ quote, product, words, onWhy, selectable = false, selectedId = null, onSelect, expandWords = false, internal = false }: {
  quote: Pick<Quote, 'options' | 'customerDecision'> & { status?: string };
  product: ProductId;
  words?: QuoteWords | null;
  onWhy?: (o: QuoteOption) => void;
  selectable?: boolean;
  selectedId?: string | null;
  onSelect?: (id: string) => void;
  expandWords?: boolean;
  /** broker / underwriter: show commission and net to the insurer */
  internal?: boolean;
}) {
  const life = product === 'LIFE';
  const accepted = quote.customerDecision?.optionId ?? null;
  const w = (id: string): OptionWords | undefined => words?.options.find((o) => o.optionId === id);
  return (
    <div role={selectable ? 'radiogroup' : undefined} aria-label="Quote options" className={cn('grid grid-cols-1 gap-4 pt-1', quote.options.length >= 3 ? 'md:grid-cols-2 2xl:grid-cols-3' : 'lg:grid-cols-2')}>
      {quote.options.map((o) => {
        const on = selectable ? selectedId === o.id : accepted === o.id;
        const words_ = w(o.id);
        const inst = o.breakdown.instalment;
        return (
          <article key={o.id} className={cn('relative flex min-w-0 flex-col rounded-card border-2 bg-surface p-4 shadow-sm transition-[border-color,box-shadow] duration-200',
            on ? 'border-ok shadow-md' : 'border-border')}>
            {o.recommended && <span className="absolute -top-2.5 left-4 inline-flex h-5 items-center gap-1 rounded-full bg-primary-solid px-2 text-[11px] font-semibold text-primary-solid-fg"><Sparkles size={11} aria-hidden="true" />Recommended</span>}
            {accepted === o.id && <span className="absolute -top-2.5 right-4"><Badge tone="ok" dot className="bg-surface">Accepted{quote.customerDecision?.at ? ` · ${formatDate(quote.customerDecision.at)}` : ''}</Badge></span>}
            <header className="mt-1 flex items-start justify-between gap-2">
              <div className="min-w-0">
                <h3 className="text-h3 font-semibold text-fg">{o.name}</h3>
                <p className="text-small text-fg-subtle">{COVER[o.coverType] ?? o.coverType}{life ? ` · sum assured ${formatKES(o.sumInsured)}` : o.sumInsured ? ` · IDV ${formatKES(o.sumInsured)}` : ''}</p>
              </div>
            </header>

            <p className="mt-3 text-h1 font-semibold leading-none text-fg"><Money value={o.breakdown.totalPayable} /></p>
            <p className="mt-1 text-small text-fg-subtle">
              {life ? 'a year, with GST' : 'for the year, with GST'}{inst && inst.periodsPerYear > 1 && <> · <strong className="text-fg">{formatKES(inst.amount)}</strong> {inst.frequency.replace('_', '-')}</>}
            </p>

            {words_ && (
              <div className="mt-3 space-y-2 text-small">
                <p className="font-medium text-fg">{words_.headline}</p>
                {(expandWords || true) && (
                  <>
                    <ul className="space-y-1">{words_.whatsCovered.map((c) => <li key={c} className="flex gap-2 text-fg-muted"><Check size={14} className="mt-0.5 shrink-0 text-ok" strokeWidth={3} aria-hidden="true" />{c}</li>)}</ul>
                    <details className="group rounded-input bg-surface-2 px-3 py-2">
                      <summary className="flex cursor-pointer list-none items-center gap-1 font-medium text-fg-muted"><ChevronDown size={14} className="transition-transform group-open:rotate-180" aria-hidden="true" />What is not covered</summary>
                      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-fg-muted">{words_.whatsNotCovered.map((c) => <li key={c}>{c}</li>)}</ul>
                      <p className="mt-2 text-fg-muted">{words_.excessExplained}</p>
                    </details>
                    <p className="text-fg-muted"><strong className="text-fg">Why this one: </strong>{words_.whyThisOption} <span className="text-fg-subtle">{words_.tradeOff}</span></p>
                  </>
                )}
              </div>
            )}

            <details className="group mt-3 rounded-input border border-border">
              <summary className="flex cursor-pointer list-none items-center justify-between px-3 py-2 text-small font-medium text-fg">
                How the price is made up<ChevronDown size={14} className="transition-transform group-open:rotate-180" aria-hidden="true" />
              </summary>
              <div className="border-t border-border px-3 py-2"><Breakdown b={o.breakdown} />{internal && (
                <div className="mt-2 border-t border-dashed border-border pt-2">
                  <Row k="Suggested broker payout" v={formatKES(o.breakdown.commission)}
                    sub={o.breakdown.commissionBasis?.text ?? 'APA decides the final payout after it receives the premium.'} rule={o.breakdown.commissionBasis?.ruleId} />
                  <Row k="APA's share" v={formatKES(o.breakdown.netToInsurer)} />
                </div>)}
              </div>
            </details>
            <div className="mt-3"><Donut b={o.breakdown} /></div>

            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div><p className="text-caption font-semibold uppercase tracking-wide text-fg-subtle">{life ? 'Benefits' : 'Limits'}</p>
                <dl className="mt-1 space-y-1">{Object.entries(o.limits).map(([k, v]) => <div key={k} className="text-small"><dt className="text-fg-subtle">{label(k)}</dt><dd className="tabular text-fg">{val(v)}</dd></div>)}</dl></div>
              <div><p className="text-caption font-semibold uppercase tracking-wide text-fg-subtle">{life ? 'Waiting periods and exclusions' : 'On an own-damage claim'}</p>
                <dl className="mt-1 space-y-1">{Object.entries(o.excesses).map(([k, v]) => <div key={k} className="text-small"><dt className="text-fg-subtle">{label(k)}</dt><dd className="text-fg">{val(v)}</dd></div>)}</dl></div>
            </div>
            {o.clauses && o.clauses.length > 0 && (
              <div className="mt-3 rounded-input border border-info bg-info-soft px-3 py-2 text-small"><p className="font-semibold text-fg">Added conditions</p>
                <ul className="mt-0.5 list-disc pl-5 text-fg-muted">{o.clauses.map((c) => <li key={c}>{c}</li>)}</ul></div>
            )}
            {o.amendedTerms && o.amendedTerms.length > 0 && !selectable && (
              <p className="mt-2 flex items-start gap-1.5 text-caption text-info"><ShieldCheck size={13} className="mt-0.5 shrink-0" aria-hidden="true" />Amended by the underwriter: {o.amendedTerms.map((t) => t.reason).filter(Boolean).join('; ')}</p>
            )}

            <div className="mt-auto flex flex-wrap items-center gap-2 pt-4">
              {onWhy && <Button variant="outline" size="sm" leftIcon={<Sparkles size={14} />} onClick={() => onWhy(o)}>Why this premium?</Button>}
              {selectable && (
                <Button variant={on ? 'success' : 'outline'} size="sm" role="radio" aria-checked={on} onClick={() => onSelect?.(o.id)} leftIcon={on ? <Check size={14} strokeWidth={3} /> : undefined}>
                  {on ? 'Chosen' : 'Choose this option'}
                </Button>
              )}
            </div>
          </article>
        );
      })}
    </div>
  );
}

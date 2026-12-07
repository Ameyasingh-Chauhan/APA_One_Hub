import type { ReactNode } from 'react';
import { ArrowLeft, ArrowRight, Bike, Bus, Car, CarTaxiFront, FileCheck2, GraduationCap, HeartPulse, Hourglass, Infinity as InfinityIcon, PiggyBank, Truck, type LucideIcon } from 'lucide-react';
import { Button, Card, Field } from '@/components/ui';
import type { ProductDoc, ProductId, ProductInfo } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { formatINR } from '@/lib/format';

/** What the applicant tells us before any document is read. It decides which documents are asked for and it is the price's starting point. */
export interface Intake {
  vehicleType: string | null;
  coverType: string | null;
  sumInsured: string;
  periodFrom: string;
  planType: string | null;
  sumAssured: string;
  /** Life: how many years the plan runs (term, endowment and education plans) */
  termYears: string;
  /** Life: how often premiums are paid */
  premiumFrequency: string;
}

const todayIso = () => new Date().toISOString().slice(0, 10);

export const emptyIntake = (): Intake => ({ vehicleType: null, coverType: null, sumInsured: '', periodFrom: todayIso(), planType: null, sumAssured: '', termYears: '20', premiumFrequency: 'annual' });

const VEHICLE_ICON: Record<string, LucideIcon> = { two_wheeler: Bike, three_wheeler: CarTaxiFront, four_wheeler: Car, commercial: Truck, psv: Bus };
const PLAN_ICON: Record<string, LucideIcon> = { term: Hourglass, whole_life: InfinityIcon, endowment: PiggyBank, education: GraduationCap, funeral: HeartPulse };
/** Plans that run for a fixed number of years; whole life and funeral cover run for life. */
const TERM_PLANS = ['term', 'endowment', 'education'];
const TERMS = ['5', '10', '15', '20', '25', '30', '35', '40'];
const FREQUENCIES = [{ id: 'annual', label: 'Every year' }, { id: 'half_yearly', label: 'Every 6 months' }, { id: 'quarterly', label: 'Every 3 months' }, { id: 'monthly', label: 'Every month' }];
const PLAN_BLURB: Record<string, string> = {
  term: 'Cover for a fixed number of years',
  whole_life: 'Cover for your whole life',
  endowment: 'Cover plus a payout at maturity',
  education: 'Funds a child’s education',
  funeral: 'A lump sum for funeral costs',
};
export const COVER_TYPES = [
  { id: 'comprehensive', label: 'Comprehensive (package)', blurb: 'Your own vehicle (accident, theft, fire), third parties, and personal accident cover' },
  { id: 'own_damage', label: 'Standalone own damage', blurb: 'Only your own vehicle; you already have a valid third-party policy' },
  { id: 'third_party', label: 'Third-party only', blurb: 'The legal minimum under the Motor Vehicles Act: injury and damage to others' },
];

function Option({ label, blurb, Icon, on, onPick }: { label: string; blurb: string; Icon: LucideIcon; on: boolean; onPick: () => void }) {
  return (
    <button type="button" role="radio" aria-checked={on} onClick={onPick}
      className={cn('flex min-h-[64px] items-start gap-3 rounded-card border-2 p-3 text-left transition-[border-color,background-color] duration-150',
        on ? 'border-primary bg-primary-soft' : 'border-border bg-surface hover:border-border-strong hover:bg-surface-2')}>
      <span className={cn('grid h-10 w-10 shrink-0 place-items-center rounded-input', on ? 'bg-primary-solid text-surface' : 'bg-surface-2 text-fg-muted')} aria-hidden="true"><Icon size={20} /></span>
      <span className="min-w-0"><span className="block text-body font-semibold text-fg">{label}</span><span className="block text-caption text-fg-muted">{blurb}</span></span>
    </button>
  );
}

function Group({ label, children, cols = 'sm:grid-cols-2' }: { label: string; children: ReactNode; cols?: string }) {
  return (
    <div className="mb-5">
      <p className="mb-2 text-small font-medium text-fg">{label}</p>
      <div role="radiogroup" aria-label={label} className={cn('grid gap-2.5', cols)}>{children}</div>
    </div>
  );
}

function DocList({ docs }: { docs: ProductDoc[] }) {
  const required = docs.filter((d) => d.required);
  const optional = docs.filter((d) => !d.required);
  return (
    <div aria-live="polite">
      <p className="text-small font-semibold text-fg">Required</p>
      <ul className="mt-2 space-y-1.5">
        {required.map((d) => <li key={d.key} className="flex items-start gap-2 text-small text-fg"><FileCheck2 size={16} className="mt-0.5 shrink-0 text-ok" aria-hidden="true" />{d.label}</li>)}
      </ul>
      {optional.length > 0 && (
        <>
          <p className="mt-3 text-caption font-medium text-fg-subtle">Optional</p>
          <ul className="mt-1 space-y-1">{optional.map((d) => <li key={d.key} className="text-caption text-fg-muted">{d.label}{d.when ? ` (${d.when})` : ''}</li>)}</ul>
        </>
      )}
    </div>
  );
}

/** Whether the details are complete, and what is missing if not. */
export function intakeProblem(product: ProductId, v: Intake): string | null {
  if (product === 'LIFE') {
    if (!v.planType) return 'Choose the type of plan.';
    if (!(Number(v.sumAssured) >= 100000)) return 'Enter the sum assured (at least ₹1,00,000).';
    return null;
  }
  if (!v.vehicleType) return 'Choose the type of vehicle.';
  if (!v.coverType) return 'Choose the type of cover.';
  if (v.coverType !== 'third_party' && !(Number(v.sumInsured) >= 20000)) return 'Enter the ex-showroom price of the vehicle (at least ₹20,000).';
  return null;
}

export function intakePayload(product: ProductId, v: Intake): Record<string, unknown> {
  if (product === 'LIFE') {
    return { life: { planType: v.planType, sumAssured: Number(v.sumAssured), premiumFrequency: v.premiumFrequency,
      ...(v.planType && TERM_PLANS.includes(v.planType) ? { termYears: Number(v.termYears) } : {}) } };
  }
  return {
    vehicle: { vehicleType: v.vehicleType },
    requestedCover: { type: v.coverType, ...(v.coverType !== 'third_party' ? { sumInsured: Number(v.sumInsured) } : {}), periodFrom: v.periodFrom },
  };
}

/** The "details" step of a new application: the class of vehicle and the cover (Motor), or the plan and the sum assured (Life). */
export function IntakeDetails({ product, info, value, onChange, onBack, onContinue, loading }: {
  product: ProductId;
  info: ProductInfo | undefined;
  value: Intake;
  onChange: (v: Intake) => void;
  onBack: () => void;
  onContinue: () => void;
  loading: boolean;
}) {
  const set = (patch: Partial<Intake>) => onChange({ ...value, ...patch });
  const problem = intakeProblem(product, value);
  const vt = info?.vehicleTypes?.find((t) => t.id === value.vehicleType);
  const docs = product === 'LIFE'
    ? (info?.documents.new_business ?? []).filter((d) => d.required || ['life_proposal_form', 'beneficiary_form', 'medical_report'].includes(d.key))
    : (vt?.documents ?? []);

  return (
    <div className="grid gap-6 lg:grid-cols-5">
      <Card data-enter className="lg:col-span-3" title={product === 'LIFE' ? 'About the cover you want' : 'About the vehicle and the cover'}
        subtitle={product === 'LIFE' ? 'These set the price and the documents we ask for' : 'The type of vehicle sets the price and the documents we ask for'}>
        {product === 'LIFE' ? (
          <>
            <Group label="Type of plan">
              {(info?.plans ?? []).map((p) => (
                <Option key={p.id} label={p.label} blurb={PLAN_BLURB[p.id] ?? ''} Icon={PLAN_ICON[p.id] ?? HeartPulse} on={value.planType === p.id} onPick={() => set({ planType: p.id })} />
              ))}
            </Group>
            <Field label="Sum assured (₹)" type="number" inputMode="numeric" min={100000} step={100000} value={value.sumAssured} placeholder="e.g. 10000000 (₹1 crore)"
              onChange={(e) => set({ sumAssured: e.target.value })}
              hint={Number(value.sumAssured) > 0 ? formatINR(Number(value.sumAssured)) : 'The amount paid out on a claim. Above ₹50,00,000 a medical report is also needed.'} />
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              {value.planType && TERM_PLANS.includes(value.planType) ? (
                <label className="block">
                  <span className="text-small font-medium text-fg">How many years of cover</span>
                  <select value={value.termYears} onChange={(e) => set({ termYears: e.target.value })}
                    className="mt-1.5 h-10 w-full rounded-input border border-border bg-surface px-3 text-body text-fg">
                    {TERMS.map((t) => <option key={t} value={t}>{t} years</option>)}
                  </select>
                  <span className="mt-1 block text-caption text-fg-subtle">The plan runs this long. Your age at the end must be 75 or under.</span>
                </label>
              ) : value.planType ? (
                <p className="self-center text-small text-fg-muted">{value.planType === 'funeral' ? 'Funeral cover' : 'Whole life cover'} has no end date: it runs for as long as premiums are paid.</p>
              ) : null}
              <label className="block">
                <span className="text-small font-medium text-fg">Pay premiums</span>
                <select value={value.premiumFrequency} onChange={(e) => set({ premiumFrequency: e.target.value })}
                  className="mt-1.5 h-10 w-full rounded-input border border-border bg-surface px-3 text-body text-fg">
                  {FREQUENCIES.map((f) => <option key={f.id} value={f.id}>{f.label}</option>)}
                </select>
                <span className="mt-1 block text-caption text-fg-subtle">Paying more often adds a small loading (shown on the quote).</span>
              </label>
            </div>
          </>
        ) : (
          <>
            <Group label="Type of vehicle">
              {(info?.vehicleTypes ?? []).map((t) => (
                <Option key={t.id} label={t.label} blurb={t.blurb} Icon={VEHICLE_ICON[t.id] ?? Car} on={value.vehicleType === t.id} onPick={() => set({ vehicleType: t.id })} />
              ))}
            </Group>
            <Group label="Type of cover" cols="sm:grid-cols-1">
              {COVER_TYPES.map((c) => <Option key={c.id} label={c.label} blurb={c.blurb} Icon={Car} on={value.coverType === c.id} onPick={() => set({ coverType: c.id })} />)}
            </Group>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Ex-showroom price (₹)" type="number" inputMode="numeric" min={20000} step={5000} value={value.sumInsured} placeholder="e.g. 750000"
                disabled={value.coverType === 'third_party'} onChange={(e) => set({ sumInsured: e.target.value })}
                hint={value.coverType === 'third_party' ? 'Not needed for third-party only cover.' : Number(value.sumInsured) > 0 ? `${formatINR(Number(value.sumInsured))}. The IDV (sum insured) is this less depreciation for the vehicle's age.` : 'The IDV (sum insured) is worked out from this and the vehicle\'s age.'} />
              <Field label="Cover starts on" type="date" min={todayIso()} value={value.periodFrom} onChange={(e) => set({ periodFrom: e.target.value })} hint="Motor cover runs for one year and is renewed each year." />
            </div>
          </>
        )}
      </Card>
      <div className="lg:col-span-2">
        <Card data-enter title={product === 'LIFE' ? 'Documents you will need' : vt ? `Documents for a ${vt.label.toLowerCase()}` : 'Documents you will need'}
          subtitle="You upload these next; each one is recognised as it lands">
          {docs.length > 0 ? <DocList docs={docs} /> : <p className="text-small text-fg-muted">Choose the type of vehicle to see exactly what is needed.</p>}
          <div className="mt-5 flex gap-2">
            <Button variant="outline" onClick={onBack} leftIcon={<ArrowLeft size={16} />}>Back</Button>
            <Button className="flex-1" size="lg" disabled={problem !== null} loading={loading} onClick={onContinue} rightIcon={<ArrowRight size={18} />}>Continue to documents</Button>
          </div>
          {problem && <p className="mt-2 text-center text-caption text-fg-subtle">{problem}</p>}
        </Card>
      </div>
    </div>
  );
}

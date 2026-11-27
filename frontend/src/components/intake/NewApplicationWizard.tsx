import { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, FilePlus2, RefreshCw } from 'lucide-react';
import { Button, Card, Stepper } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { CaseDetailData, CustomerCaseView, CustomerSummary, ProductDoc, ProductId, ProductInfo, RenewalRow, StartedRun } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { fromCustomerView } from '@/lib/customerView';
import { useEntrance } from '@/lib/hooks';
import { PRODUCT_META, PRODUCT_ORDER } from '@/lib/products';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { PageHeader } from '@/pages/common/PageHeader';
import { ChoiceTile, TileGrid } from './ChoiceTile';
import { CustomerPicker } from './CustomerPicker';
import { emptyIntake, IntakeDetails, intakePayload, type Intake } from './IntakeDetails';
import { RenewalPicker } from './RenewalPicker';
import { UploadStep } from './UploadStep';

type Biz = 'new_business' | 'renewal';
type Phase = 'product' | 'type' | 'who' | 'details' | 'docs';

const msg = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

function DocHint({ docs }: { docs: ProductDoc[] | undefined }) {
  if (!docs) return null;
  const required = docs.filter((d) => d.required);
  if (required.length === 0) return null;
  return (
    <span className="block">
      <span className="block text-caption font-medium text-fg-subtle">You will need</span>
      <span className="mt-1 flex flex-wrap gap-1">
        {required.map((d) => <span key={d.key} className="rounded-full bg-surface-2 px-2 py-0.5 text-[11px] text-fg-muted">{d.label.replace(/ \(.*\)$/, '')}</span>)}
      </span>
    </span>
  );
}

/** The "new application" journey for both portals.
 *
 *   1  Type of business        Motor or Life, as two tiles
 *   2  New or renewal          what documents that means is shown on each tile
 *   3  Customer / Policy       broker + new: pick or add a customer · renewal: pick the policy (and so the customer)
 *                              customer + new: skipped, it is their own application
 *   4  Documents               upload, watch each file being recognised
 *   5  Extract & review        broker: the animated extraction pipeline · customer: send to the broker
 */
export function NewApplicationWizard({ mode }: { mode: 'broker' | 'customer' }) {
  const [params, setParams] = useSearchParams();
  const caseId = params.get('case');
  const ref = useEntrance<HTMLDivElement>();
  const products = useApi<ProductInfo[]>('/products');
  const rawDetail = useApi<CaseDetailData | CustomerCaseView>(caseId ? `/cases/${caseId}` : null);
  const detailCase = rawDetail.data ? ('case' in rawDetail.data ? rawDetail.data.case : fromCustomerView(rawDetail.data).case) : null;

  const [phase, setPhase] = useState<Phase>('product');
  const [product, setProduct] = useState<ProductId | null>(null);
  const [biz, setBiz] = useState<Biz | null>(null);
  const [customer, setCustomer] = useState<CustomerSummary | null>(null);
  const [policy, setPolicy] = useState<RenewalRow | null>(null);
  const renewId = params.get('renew');
  const renewProduct = params.get('product') as ProductId | null;
  useEffect(() => {
    if (!renewId || caseId) return;
    setProduct(renewProduct === 'LIFE' ? 'LIFE' : 'MOTOR_PRIVATE');
    setBiz('renewal');
    setPhase('who');
  }, [renewId, renewProduct, caseId]);
  const [creating, setCreating] = useState(false);
  const [intake, setIntake] = useState<Intake>(emptyIntake);
  const [extractRun, setExtractRun] = useState<StartedRun | null>(null);
  const [submitted, setSubmitted] = useState(false);

  const info = useMemo(() => Object.fromEntries((products.data ?? []).map((p) => [p.id, p])) as Record<string, ProductInfo>, [products.data]);
  const meta = product ? PRODUCT_META[product] : null;
  const skipWho = mode === 'customer' && biz === 'new_business';

  // Once a case exists we are in the documents step, whatever the URL was when the page loaded.
  const inDocs = caseId !== null;
  const shownBiz = inDocs ? (detailCase?.businessType ?? biz) : biz;
  const renewal = shownBiz === 'renewal';

  const steps = useMemo(() => [
    { id: 'product', label: 'Type of business' },
    { id: 'type', label: 'New or renewal' },
    ...(mode === 'customer' && !renewal ? [] : [{ id: 'who', label: renewal ? 'Policy to renew' : 'Customer' }]),
    ...(renewal ? [] : [{ id: 'details', label: product === 'LIFE' ? 'Plan' : 'Vehicle and cover' }]),
    { id: 'docs', label: 'Documents' },
    { id: 'finish', label: mode === 'broker' ? 'Extract & review' : 'Send to broker' },
  ], [mode, renewal, product]);
  const currentId = inDocs ? (extractRun || submitted ? 'finish' : 'docs') : phase;
  const current = Math.max(0, steps.findIndex((s) => s.id === currentId));

  const create = async () => {
    if (!product || !biz) return;
    setCreating(true);
    try {
      const c = await api.post<{ id: string }>('/cases', {
        product, businessType: biz,
        ...(biz === 'renewal' && policy ? { renewalOfPolicyId: policy.policyId, customerId: policy.customerId } : {}),
        ...(biz === 'new_business' && customer ? { customerId: customer.id } : {}),
        ...(biz === 'new_business' ? intakePayload(product, intake) : {}),
      });
      setParams({ case: c.id }, { replace: true });
    } catch (e) {
      toast.error('Could not start the application', msg(e, 'Please try again.'));
    } finally {
      setCreating(false);
    }
  };

  const goNextFromType = () => {
    if (skipWho) setPhase('details');
    else setPhase('who');
  };

  // A step change should land at the top of the card, not leave the user mid-page.
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    ref.current?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  }, [phase, ref]);

  const title = mode === 'broker' ? 'New submission' : renewal ? 'Renew insurance' : 'Buy insurance';
  const subtitle = mode === 'broker' ? 'Choose the type of business, then upload the documents and let the platform read them'
    : 'Choose what you want to insure and upload your documents. Your broker takes it from there.';

  return (
    <div ref={ref}>
      <PageHeader title={title} subtitle={subtitle} />
      <Card data-enter className="mb-6"><Stepper steps={steps} current={current} /></Card>

      {inDocs ? (
        <UploadStep caseId={caseId} mode={mode} extractRun={extractRun} setExtractRun={setExtractRun} submitted={submitted} onSubmitted={() => setSubmitted(true)} />
      ) : phase === 'product' ? (
        <div className="grid gap-6 lg:grid-cols-5 [&>*]:min-w-0">
          <Card data-enter className="lg:col-span-3" title="What would you like to insure?" subtitle="This decides the documents, the questions and the rules that apply">
            <TileGrid label="Type of business">
              {PRODUCT_ORDER.map((id) => {
                const m = PRODUCT_META[id];
                return (
                  <ChoiceTile key={id} title={`${m.label} insurance`} body={m.blurb} Icon={m.Icon} selected={product === id}
                    onSelect={() => { setProduct(id); setPolicy(null); }} tint={m.tint} ring={m.ring}
                    footer={<DocHint docs={info[id]?.documents.new_business} />} />
                );
              })}
            </TileGrid>
          </Card>
          <Card data-enter className="lg:col-span-2" title="Ready?" subtitle="Next you choose new business or a renewal">
            <dl className="space-y-2 text-small">
              <div className="flex justify-between gap-3"><dt className="text-fg-subtle">Insurance</dt><dd className="font-medium">{meta ? `${meta.label} insurance` : 'Not chosen yet'}</dd></div>
            </dl>
            <Button className="mt-5" fullWidth size="lg" disabled={!product} onClick={() => setPhase('type')} rightIcon={<ArrowRight size={18} />}>Continue</Button>
            {!product && <p className="mt-2 text-center text-caption text-fg-subtle">Choose Motor or Life to continue.</p>}
          </Card>
        </div>
      ) : phase === 'type' && product && meta ? (
        <div className="grid gap-6 lg:grid-cols-5 [&>*]:min-w-0">
          <Card data-enter className="lg:col-span-3" title={`${meta.label} insurance: new or renewal?`} subtitle="Each one needs a different set of documents">
            <TileGrid label="New or renewal">
              <ChoiceTile title={`New ${meta.label.toLowerCase()} insurance`} body={mode === 'broker' ? 'A first-time application for a customer.' : 'A first-time application for you.'}
                Icon={FilePlus2} selected={biz === 'new_business'} onSelect={() => { setBiz('new_business'); setPolicy(null); }} tint={meta.tint} ring={meta.ring}
                footer={<DocHint docs={info[product]?.documents.new_business} />} />
              <ChoiceTile title="Renew an existing policy" body={mode === 'broker' ? 'Choose from customers whose policy is due or has lapsed.' : 'Choose one of your policies that is due or has lapsed.'}
                Icon={RefreshCw} selected={biz === 'renewal'} onSelect={() => { setBiz('renewal'); setCustomer(null); }} tint={meta.tint} ring={meta.ring}
                footer={<DocHint docs={info[product]?.documents.renewal} />} />
            </TileGrid>
          </Card>
          <Card data-enter className="lg:col-span-2" title="Ready?" subtitle={skipWho ? 'Next you describe what you want to insure' : biz === 'renewal' ? 'Next you choose the policy' : 'Next you choose the customer'}>
            <dl className="space-y-2 text-small">
              <div className="flex justify-between gap-3"><dt className="text-fg-subtle">Insurance</dt><dd className="font-medium">{meta.label}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-fg-subtle">Type</dt><dd className="font-medium">{biz === 'renewal' ? 'Renewal' : biz === 'new_business' ? 'New business' : 'Not chosen yet'}</dd></div>
            </dl>
            <div className="mt-5 flex gap-2">
              <Button variant="outline" onClick={() => setPhase('product')} leftIcon={<ArrowLeft size={16} />}>Back</Button>
              <Button className="flex-1" size="lg" disabled={!biz} loading={creating} onClick={goNextFromType} rightIcon={<ArrowRight size={18} />}>
                {'Continue'}
              </Button>
            </div>
          </Card>
        </div>
      ) : phase === 'who' && product && biz ? (
        <div className="grid gap-6 lg:grid-cols-5 [&>*]:min-w-0">
          <div className="lg:col-span-3">
            {biz === 'renewal'
              ? <RenewalPicker preselectId={renewId} product={product} selected={policy} onSelect={setPolicy} own={mode === 'customer'} />
              : <CustomerPicker selected={customer} onSelect={setCustomer} />}
          </div>
          <div className="lg:col-span-2">
            <Card data-enter title="Ready?" subtitle={biz === 'renewal' ? 'You will upload documents next' : 'Next you describe what you want to insure'}>
              <dl className="space-y-2 text-small">
                <div className="flex justify-between gap-3"><dt className="text-fg-subtle">Insurance</dt><dd className="font-medium">{meta?.label}</dd></div>
                <div className="flex justify-between gap-3"><dt className="text-fg-subtle">Type</dt><dd className="font-medium">{biz === 'renewal' ? 'Renewal' : 'New business'}</dd></div>
                {mode === 'broker' && <div className="flex justify-between gap-3"><dt className="text-fg-subtle">Customer</dt><dd className="font-medium">{(biz === 'renewal' ? policy?.customerName : customer?.fullName) ?? 'Not chosen yet'}</dd></div>}
                {biz === 'renewal' && <div className="flex justify-between gap-3"><dt className="text-fg-subtle">Policy</dt><dd className="font-mono font-medium">{policy?.policyId ?? 'Not chosen yet'}</dd></div>}
              </dl>
              <div className="mt-5 flex gap-2">
                <Button variant="outline" onClick={() => setPhase('type')} leftIcon={<ArrowLeft size={16} />}>Back</Button>
                <Button className={cn('flex-1')} size="lg" disabled={biz === 'renewal' ? !policy : !customer} loading={creating} onClick={() => (biz === 'renewal' ? void create() : setPhase('details'))} rightIcon={<ArrowRight size={18} />}>
                  {biz === 'renewal' ? 'Continue to documents' : 'Continue'}
                </Button>
              </div>
              {(biz === 'renewal' ? !policy : !customer) && <p className="mt-2 text-center text-caption text-fg-subtle">{biz === 'renewal' ? 'Choose the policy to renew.' : 'Choose a customer to continue.'}</p>}
            </Card>
          </div>
        </div>
      ) : phase === 'details' && product && biz === 'new_business' ? (
        <IntakeDetails product={product} info={info[product]} value={intake} onChange={setIntake}
          onBack={() => setPhase(skipWho ? 'type' : 'who')} onContinue={() => void create()} loading={creating} />
      ) : null}
    </div>
  );
}

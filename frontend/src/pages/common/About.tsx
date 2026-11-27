import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { Badge, Button, Card } from '@/components/ui';
import { api } from '@/lib/api';
import { useEntrance } from '@/lib/hooks';
import type { Health } from '@/lib/types';
import { homePathFor, useAuth } from '@/store/auth';
import { PageHeader } from './PageHeader';

const ROWS: [string, string, 'real' | 'simulated'][] = [
  ['OCR / document intelligence', 'Google Vertex AI (Gemini): real calls, with a labelled fallback if unavailable', 'real'],
  ['APAG core (policy, claims, finance)', 'Simulated in the backend, with realistic latency and a toggleable injected error', 'simulated'],
  ['AutomationEdge workflow engine', 'Simulated in the backend, using the same start → requestId → progress → result contract', 'simulated'],
  ['DMS', 'Generated files on disk plus a document index', 'simulated'],
  ['APA payment gateway (UPI, net banking, card, NEFT)', 'Deterministic success, with a "simulate failure" demo toggle', 'simulated'],
  ['Email / SMS', 'Written to the notification store and shown in the in-app Outbox', 'simulated'],
  ['Data', 'JSON files, seeded with fictitious customers, vehicles, policies and figures', 'simulated'],
];

/** What is real and what is simulated, so nobody mistakes the demo for production (docs/01 §7). */
export default function About() {
  const user = useAuth((s) => s.user);
  const [health, setHealth] = useState<Health | null>(null);
  const ref = useEntrance<HTMLDivElement>();
  useEffect(() => {
    api.get<Health>('/health').then(setHealth).catch(() => setHealth(null));
  }, []);
  return (
    <div ref={ref} className="mx-auto max-w-4xl">
      <PageHeader title="About this demo" subtitle="ACMA One Hub: a working demonstration of digitised insurance: Motor and Life"
        actions={<Link to={homePathFor(user)}><Button variant="outline" leftIcon={<ArrowLeft size={16} />}>Back</Button></Link>} />
      <Card data-enter title="AI in use" className="mb-4">
        {health ? (
          health.vertex.enabled
            ? <p className="text-body">Extraction and wording use <strong>{health.vertex.model}</strong> on Vertex AI ({health.vertex.location}).</p>
            : <p className="text-body text-warn">Vertex AI is unavailable, so extraction runs in clearly labelled fallback mode.</p>
        ) : <p className="text-small text-fg-subtle">Checking…</p>}
      </Card>
      <Card data-enter title="Real and simulated" padded={false}>
        <ul className="divide-y divide-border">
          {ROWS.map(([sys, how, kind]) => (
            <li key={sys} className="flex flex-col gap-1 px-5 py-3 sm:flex-row sm:items-center sm:gap-4 sm:px-6">
              <span className="font-medium sm:w-64 sm:shrink-0">{sys}</span>
              <span className="flex-1 text-small text-fg-muted">{how}</span>
              <Badge tone={kind === 'real' ? 'ok' : 'neutral'} dot>{kind === 'real' ? 'Real' : 'Simulated'}</Badge>
            </li>
          ))}
        </ul>
      </Card>
      <Card data-enter title="Assumptions to confirm with APA" subtitle="Plausible figures and choices made for the demo, not supplied by the business" className="mt-4">
        <ul className="list-disc space-y-1.5 pl-5 text-small text-fg-muted">
          {ASSUMPTIONS.map((a) => <li key={a}>{a}</li>)}
        </ul>
      </Card>
      <Card data-enter title="Demo controls" className="mt-4">
        <p className="text-small text-fg-muted">The broker's <strong>Administration → Demo controls</strong> can fail the first payment attempt on each debit note
          (Try again then succeeds), inject core-system errors, allow one login to be both maker and checker, and <strong>Reset demo</strong> to the seed.</p>
      </Card>
    </div>
  );
}

const ASSUMPTIONS = [
  'Motor follows the India Motor Tariff structure: IDV from the ex-showroom price less age depreciation, OD rates by class, cc and age (Zone A), the IRDAI third-party tariff (June 2022), ₹750 compulsory PA, NCB 20–50%, the compulsory deductible and depreciation on parts. GST is 18% (4.5% / 2.25% on savings life plans). The OD rates, add-on prices and Life rates are indicative and need APA underwriting sign-off; the engine and every AI prompt read the one rule book, so correcting them is a single edit.',
  'The customer pays APA directly (Insurance Act s.64VB). APA decides each broker payout after the premium is received; the suggestion is 15% of OD and 2.5% of TP for Motor, 25% of the first-year premium for Life.',
  'Maker-checker applies above a motor IDV of ₹25,00,000 or a premium of ₹1,00,000; a claim settlement above ₹2,50,000 needs a second approval.',
  'Missing required documents are advisory by default; Administration can make them a hard gate.',
  'Claim settlements are paid by APA to the customer; the broker issues the payment in the portal.',
  'Customer names, vehicle registrations and some identity fields in the demo data are still the original fictitious set.',
  'Customer self-service is shown as customer-initiated, broker-assisted business: a look beyond the Phase 1 scope.',
];

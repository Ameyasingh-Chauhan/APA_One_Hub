import { useRef, useState, type ReactNode } from 'react';
import { CheckCircle2, FilePlus2, Pencil, Search, X } from 'lucide-react';
import { Logo } from '@/components/shell/Logo';
import { ThemeToggle } from '@/components/shell/ThemeToggle';
import {
  Avatar, Badge, Button, Card, ConfidenceChip, CopyRef, CountBadge, Drawer, Dropdown, EmptyState, Field, FileDropzone,
  KpiCard, Modal, ProgressBar, Skeleton, Spinner, StatusPill, Stepper, Switch, Table, Tabs, Timeline, Tooltip,
  type Column, type FileRow,
} from '@/components/ui';
import { formatINR, formatINRCompact } from '@/lib/format';
import { drawPath, shake } from '@/lib/motion';
import { toast } from '@/store/toast';

interface Row { id: string; insured: string; reg: string; type: string; status: string; premium: number }
const ROWS: Row[] = [
  { id: 'SUB-2026-004127', insured: 'Ameya Chauhan', reg: 'KDJ 483S', type: 'New business', status: 'ocr_review', premium: 58078 },
  { id: 'SUB-2026-004126', insured: 'Achieng Ouma', reg: 'KDM 310H', type: 'New business', status: 'submitted_to_broker', premium: 76150 },
  { id: 'SUB-2026-004119', insured: 'Njeri Mwangi', reg: 'KDQ 600T', type: 'New business', status: 'underwriting_pool', premium: 261288 },
  { id: 'SUB-2026-004108', insured: 'Kiprotich Langat', reg: 'KDC 233Q', type: 'New business', status: 'policy_active', premium: 214560 },
  { id: 'SUB-2026-004114', insured: 'Mutua Kilonzo', reg: 'KCT 551E', type: 'New business', status: 'uw_rejected', premium: 0 },
];
const COLUMNS: Column<Row>[] = [
  { key: 'id', header: 'Reference', render: (r) => <span className="font-mono text-small">{r.id}</span>, sortable: true },
  { key: 'insured', header: 'Insured', render: (r) => r.insured, sortable: true },
  { key: 'reg', header: 'Reg. no.', render: (r) => r.reg },
  { key: 'type', header: 'Type', render: (r) => r.type, hideOnMobile: true },
  { key: 'status', header: 'Status', render: (r) => <StatusPill status={r.status} /> },
  { key: 'premium', header: 'Premium', render: (r) => (r.premium ? formatINR(r.premium) : '—'), numeric: true },
];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-overline font-semibold uppercase text-fg-subtle">{title}</h2>
      {children}
    </section>
  );
}

/** Dev-only: every component from docs/02 §4, for the light/dark and 360/1440 checks. */
export default function KitchenSink() {
  const [modal, setModal] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [tab, setTab] = useState('overview');
  const [step, setStep] = useState(1);
  const [sw, setSw] = useState(true);
  const [loadingTable, setLoadingTable] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [kpi, setKpi] = useState(1840000);
  const [files, setFiles] = useState<FileRow[]>([
    { id: 'f1', name: 'logbook_KDJ483S.jpg', sizeBytes: 1842003, status: 'classified', detectedType: 'Logbook', confidence: 0.97 },
    { id: 'f2', name: 'proposal_form_signed.pdf', sizeBytes: 912000, status: 'classifying' },
    { id: 'f3', name: 'kra_pin.pdf', sizeBytes: 220000, status: 'uploading', progress: 0.62 },
  ]);
  const rejectRef = useRef<HTMLDivElement>(null);
  const tickRef = useRef<SVGPathElement>(null);
  const [approved, setApproved] = useState(false);

  return (
    <div className="min-h-screen bg-bg">
      <header className="sticky top-0 z-header flex h-header items-center justify-between border-b border-border bg-surface px-4 sm:px-6">
        <Logo />
        <div className="flex items-center gap-2">
          <span className="hidden text-small text-fg-subtle sm:inline">Kitchen sink · dev only</span>
          <ThemeToggle />
        </div>
      </header>

      <main className="mx-auto max-w-content space-y-10 px-4 py-8 sm:px-6">
        <Section title="Buttons">
          <div className="flex flex-wrap gap-2">
            <Button>Primary</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="outline" leftIcon={<Pencil size={16} />}>Modify</Button>
            <Button variant="success" leftIcon={<CheckCircle2 size={16} />}>Approve</Button>
            <Button variant="danger" leftIcon={<X size={16} />}>Reject</Button>
            <Button loading>Saving</Button>
            <Button disabled>Disabled</Button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm">Small</Button><Button size="md">Medium</Button><Button size="lg" rightIcon={<FilePlus2 size={18} />}>Large</Button>
          </div>
        </Section>

        <Section title="Decision feedback (anime.js)">
          <div ref={rejectRef} className="flex flex-wrap items-center gap-3 rounded-card border border-border bg-surface p-4">
            <Button variant="success" onClick={() => { setApproved(true); requestAnimationFrame(() => drawPath(tickRef.current)); }}
              leftIcon={approved ? (
                <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path ref={tickRef} d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /></svg>
              ) : <CheckCircle2 size={16} />}>
              {approved ? 'Approved' : 'Approve'}
            </Button>
            <Button variant="danger" onClick={() => shake(rejectRef.current)}>Reject (shake)</Button>
            <Button variant="ghost" onClick={() => setApproved(false)}>Reset</Button>
          </div>
        </Section>

        <Section title="Badges & status pills">
          <div className="flex flex-wrap gap-2">
            {['submitted_to_broker', 'ocr_review', 'underwriting_pool', 'awaiting_checker', 'policy_active', 'uw_rejected', 'overdue', 'part_settled', 'withdrawn'].map((s) => <StatusPill key={s} status={s} />)}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="primary">New business</Badge><Badge tone="info">Renewal</Badge><Badge tone="warn" dot>SLA at risk</Badge>
            <CountBadge count={3} /><CountBadge count={128} />
          </div>
        </Section>

        <Section title="Confidence, references, avatars, tooltips">
          <div className="flex flex-wrap items-center gap-3">
            <ConfidenceChip value={0.98} /><ConfidenceChip value={0.84} /><ConfidenceChip value={0.48} onWhy={() => toast.info('Why 48%?', 'The chassis digit "8" was partly obscured by glare.')} />
            <CopyRef value="SUB-2026-004127" /><CopyRef value="P/MP/26/00418" />
            <Avatar initials="SK" /><Avatar initials="AC" tone="blue" />
            <Tooltip content="Tooltips work on hover and keyboard focus"><Button variant="outline" size="sm">Hover or focus me</Button></Tooltip>
          </div>
        </Section>

        <Section title="KPI cards">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <KpiCard label="Open submissions" value={18} delta={0.12} spark={[8, 10, 9, 12, 11, 14, 13, 15, 14, 17, 16, 18]} secondary="vs last week" />
            <KpiCard label="Awaiting your input" value={5} emphasis secondary="missing items / low-confidence fields" />
            <KpiCard label="Issued this week" value={9} delta={-0.08} spark={[4, 6, 5, 7, 9, 8, 10, 9, 7, 8, 10, 9]} secondary="avg 5h 20m to issue" />
            <KpiCard label="Premium due" value={kpi} format={formatINRCompact} secondary={<>7 debit notes · <span className="text-danger">2 overdue</span></>} />
          </div>
          <Button variant="outline" size="sm" onClick={() => setKpi((v) => v + 125000)}>Change premium due (counts from previous)</Button>
        </Section>

        <Section title="Tabs & stepper">
          <Card>
            <Tabs label="Case sections" value={tab} onChange={setTab}
              items={[{ id: 'overview', label: 'Overview' }, { id: 'docs', label: 'Documents', count: 4 }, { id: 'quote', label: 'Quote' }, { id: 'audit', label: 'Audit' }, { id: 'msgs', label: 'Messages', count: 2 }]} />
            <p className="mt-4 text-small text-fg-muted">Active tab: {tab}</p>
            <div className="mt-6">
              <Stepper current={step} onStepClick={setStep} steps={[{ id: 'a', label: 'Business type' }, { id: 'b', label: 'Upload documents' }, { id: 'c', label: 'Review & confirm' }, { id: 'd', label: 'Submit' }]} />
              <div className="mt-4 flex gap-2">
                <Button variant="outline" size="sm" onClick={() => setStep((s) => Math.max(0, s - 1))}>Back</Button>
                <Button size="sm" onClick={() => setStep((s) => Math.min(3, s + 1))}>Continue</Button>
              </div>
            </div>
          </Card>
        </Section>

        <Section title="Table">
          <Card padded={false} title="Recent submissions" subtitle={`${selected.size} selected`}
            actions={<Button variant="outline" size="sm" onClick={() => { setLoadingTable(true); window.setTimeout(() => setLoadingTable(false), 1500); }}>Show skeleton</Button>}>
            <Table columns={COLUMNS} rows={ROWS} rowKey={(r) => r.id} loading={loadingTable} selectable selected={selected} onSelectedChange={setSelected}
              onRowClick={(r) => toast.info(`Open ${r.id}`)} mobileTitle={(r) => r.id} caption="Recent submissions" />
          </Card>
          <Card padded={false}><Table columns={COLUMNS} rows={[]} rowKey={(r) => r.id}
            empty={<EmptyState title="No submissions match" body="Try clearing a filter." action={<Button variant="outline">Clear filters</Button>} />} /></Card>
        </Section>

        <Section title="Forms">
          <Card>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Registration number" placeholder="KDJ 483S" hint="As shown on the logbook" />
              <Field label="KRA PIN" defaultValue="A0034912" error="A KRA PIN is a letter, nine digits and a letter, e.g. A003491291Z." />
              <Field label="Search" leftIcon={<Search size={16} />} placeholder="Search…" />
              <Switch checked={sw} onChange={setSw} label="Completeness is a hard gate" />
            </div>
          </Card>
        </Section>

        <Section title="File dropzone">
          <FileDropzone rows={files} onFiles={(acc, rej) => {
            rej.forEach((r) => toast.error('File not accepted', r.reason));
            setFiles((f) => [...f, ...acc.map((a) => ({ id: crypto.randomUUID(), name: a.name, sizeBytes: a.size, status: 'classified' as const, detectedType: 'Other', confidence: 0.6 }))]);
          }} />
        </Section>

        <Section title="Progress, skeleton, spinner">
          <Card>
            <div className="grid gap-5 sm:grid-cols-2">
              <ProgressBar value={0.91} tone="ok" label="Overall confidence" showValue />
              <ProgressBar value={0.42} label="Extracting" showValue />
              <div className="space-y-2"><Skeleton className="h-4 w-3/4" /><Skeleton className="h-4 w-1/2" /><Skeleton className="h-20" /></div>
              <div className="flex items-center gap-3 text-fg-subtle"><Spinner /> Loading…</div>
            </div>
          </Card>
        </Section>

        <Section title="Timeline">
          <Card>
            <Timeline items={[
              { id: '1', at: new Date(Date.now() - 3 * 3600e3).toISOString(), title: 'Application submitted to broker', tone: 'primary' },
              { id: '2', at: new Date(Date.now() - 2 * 3600e3).toISOString(), title: 'Document set approved', meta: 'Santosh Kute', tone: 'ok' },
              { id: '3', at: new Date(Date.now() - 50 * 60e3).toISOString(), title: 'Extracted 23 fields · 91% confidence', meta: 'Gemini', tone: 'info' },
              { id: '4', at: new Date(Date.now() - 5 * 60e3).toISOString(), title: 'Chassis number corrected', meta: 'NZE141-9108B12 → NZE141-9108812', tone: 'warn' },
            ]} relative />
          </Card>
        </Section>

        <Section title="Overlays & toasts">
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => setModal(true)}>Open modal</Button>
            <Button variant="outline" onClick={() => setDrawer(true)}>Open drawer</Button>
            <Dropdown label="Actions" align="left" trigger={({ open, toggle, id }) => (
              <Button variant="outline" onClick={toggle} aria-haspopup="menu" aria-expanded={open} aria-controls={id}>Dropdown</Button>
            )} items={[{ id: 'a', label: 'Open case' }, { id: 'b', label: 'Message customer' }, { id: 'c', label: 'Withdraw', danger: true, divider: true }]} />
            <Button variant="outline" onClick={() => toast.success('Quote sent', '2 options sent to Ameya Chauhan.')}>Success toast</Button>
            <Button variant="outline" onClick={() => toast.info('Extraction started', 'AE-558121 · 4 documents')}>Info toast</Button>
            <Button variant="outline" onClick={() => toast.error('Core unavailable', 'APAG core did not respond in time.', { label: 'Retry', onClick: () => toast.success('Retried') })}>Error toast (sticky)</Button>
          </div>
        </Section>

        <Section title="Empty state">
          <Card><EmptyState title="No claims yet" body="When a customer files a claim it appears here." action={<Button>Intimate a claim</Button>} /></Card>
        </Section>
      </main>

      <Modal open={modal} onClose={() => setModal(false)} title="Send 2 options to Ameya Chauhan"
        description="An email and SMS will be sent with a link to review the quote."
        footer={<><Button variant="outline" onClick={() => setModal(false)}>Cancel</Button><Button onClick={() => { setModal(false); toast.success('Quote sent'); }}>Send quote</Button></>}>
        <Field label="Covering note (optional)" placeholder="Hi Ameya, here are your options…" />
      </Modal>
      <Drawer open={drawer} onClose={() => setDrawer(false)} title="Modify quote" description="Changes re-rate live; nothing is sent until you approve."
        footer={<><Button variant="outline" onClick={() => setDrawer(false)}>Cancel</Button><Button onClick={() => setDrawer(false)}>Save changes</Button></>}>
        <div className="space-y-4">
          <Field label="Sum insured" defaultValue="1,250,000" />
          <Switch checked={sw} onChange={setSw} label="Excess protector" />
        </div>
      </Drawer>
    </div>
  );
}

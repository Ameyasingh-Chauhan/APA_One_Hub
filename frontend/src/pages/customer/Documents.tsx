import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, FileText, FolderOpen, Receipt } from 'lucide-react';
import { DocThumb } from '@/components/documents/DocThumb';
import { DocViewer } from '@/components/policy/PolicyDocs';
import { Button, Card, EmptyState, Skeleton } from '@/components/ui';
import { formatDate, formatINR } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { MyDocuments } from '@/lib/meTypes';
import type { PolicyDocLink } from '@/lib/policyTypes';
import { downloadPdf } from '@/lib/receipt';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

/** Every document in one place: what was issued to you, your receipts, and what you uploaded. */
export default function CustomerDocuments() {
  const ref = useEntrance<HTMLDivElement>();
  const res = useApi<MyDocuments>('/me/documents');
  const [doc, setDoc] = useState<PolicyDocLink | null>(null);
  const d = res.data;
  const open = (label: string, url: string) => setDoc({ kind: 'debit_note', label, url, generatedAt: null });
  return (
    <div ref={ref} className="mx-auto max-w-3xl space-y-5">
      <PageHeader title="Documents" subtitle="Your policy documents, receipts and everything you have sent us" />
      {res.error && <Card><p role="alert" className="text-small text-danger">We couldn't load your documents. {res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>}
      {!d && !res.error && <><Skeleton className="h-40" /><Skeleton className="h-40" /></>}
      {d && (
        <>
          <Card data-enter title="Issued to you" subtitle="Policy documents from ACMA Insurance">
            {d.issued.length === 0 ? <p className="text-small text-fg-subtle">None yet. Your policy documents appear here once a policy is issued.</p> : (
              <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 [&>li]:min-w-0">
                {d.issued.map((x) => (
                  <li key={`${x.policyId}-${x.kind}`}>
                    <button type="button" onClick={() => open(`${x.label} · ${x.policyId}`, x.url)}
                      className="flex w-full items-center gap-3 rounded-card border border-border p-3 text-left hover:bg-surface-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
                      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-input bg-primary-soft text-primary-text"><FileText size={18} aria-hidden="true" /></span>
                      <span className="min-w-0"><span className="block font-medium text-fg">{x.label}</span><span className="block truncate text-caption text-fg-subtle">{x.subject} · {x.policyId}</span></span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card data-enter title="Receipts" subtitle="Premiums you paid and claim payments you received">
            {d.receipts.length === 0 ? <p className="text-small text-fg-subtle">No receipts yet.</p> : (
              <ul className="divide-y divide-border">
                {d.receipts.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center gap-3 py-2.5">
                    <Receipt size={18} className="shrink-0 text-fg-subtle" aria-hidden="true" />
                    <span className="min-w-0 flex-1"><span className="block text-small font-medium text-fg">{r.label} {r.receiptNo}</span>
                      <span className="block text-caption text-fg-subtle">{formatDate(r.at)} · {r.policyId}</span></span>
                    <span className="tabular text-small text-fg">{formatINR(r.amount)}</span>
                    <Button size="sm" variant="ghost" leftIcon={<Download size={14} />} aria-label={`Download ${r.label} ${r.receiptNo}`}
                      onClick={() => void downloadPdf(r.url.replace(/^\/api/, ''), `${r.receiptNo}.pdf`).catch(() => toast.error('Not downloaded', 'Please try again.'))}>PDF</Button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <Card data-enter title="You uploaded">
            {d.uploaded.length === 0 ? <EmptyState icon={<FolderOpen size={22} />} title="Nothing uploaded yet" /> : (
              <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 [&>li]:min-w-0">
                {d.uploaded.map((u) => (
                  <li key={u.id} className="flex items-center gap-3 rounded-card border border-border p-2.5">
                    <button type="button" onClick={() => open(`${u.label} · ${u.filename}`, u.url)} aria-label={`Open ${u.label}`} className="shrink-0 rounded focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring">
                      <DocThumb docId={u.id} className="h-14 w-11 rounded border border-border object-cover" alt="" /></button>
                    <span className="min-w-0 flex-1"><span className="block truncate text-small font-medium text-fg">{u.label}</span>
                      <span className="block truncate text-caption text-fg-subtle">{u.filename}</span>
                      <Link to={u.href} className="text-caption font-medium text-primary-text hover:underline">{u.for}</Link></span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
      <DocViewer doc={doc} onClose={() => setDoc(null)} />
    </div>
  );
}

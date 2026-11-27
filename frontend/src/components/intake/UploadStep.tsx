import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Check, CircleDashed, FilePlus2, RefreshCw, RotateCcw, Send, XCircle } from 'lucide-react';
import { ExtractionResult } from '@/components/cases/ExtractionResult';
import { ProcessRunner } from '@/components/process/ProcessRunner';
import { Badge, Button, Card, CopyRef, FileDropzone, Skeleton, type FileRow } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { CaseDetailData, CustomerCaseView, DocRecord, StartedRun, UploadResult } from '@/lib/caseTypes';
import { fromCustomerView } from '@/lib/customerView';
import { cn } from '@/lib/cn';
import { CATEGORY_LABEL, CHECKLIST_KEY, docLabel } from '@/lib/docs';
import { PRODUCT_META } from '@/lib/products';
import { useApi } from '@/lib/useApi';
import { useWorkflowRun } from '@/lib/workflow';
import { toast } from '@/store/toast';

interface LocalUpload {
  localId: string;
  name: string;
  sizeBytes: number;
  docId?: string;
  progress: number;
  state: 'uploading' | 'uploaded' | 'failed';
  error?: string;
}

const msg = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

/** Step 4 of the wizard: upload the documents the product needs, watch them being recognised, then either
 *  extract (broker) or send to the broker (customer). The same component serves both portals. */
export function UploadStep({ caseId, mode, extractRun, setExtractRun, submitted, onSubmitted }: {
  caseId: string;
  mode: 'broker' | 'customer';
  extractRun: StartedRun | null;
  setExtractRun: (r: StartedRun | null) => void;
  submitted: boolean;
  onSubmitted: () => void;
}) {
  const navigate = useNavigate();
  const raw = useApi<CaseDetailData | CustomerCaseView>(`/cases/${caseId}`);
  const detail = useMemo(() => ({
    ...raw,
    data: raw.data ? ('case' in raw.data ? raw.data : fromCustomerView(raw.data)) : null,
  }), [raw]);
  const [uploads, setUploads] = useState<LocalUpload[]>([]);
  const [classifyRun, setClassifyRun] = useState<StartedRun | null>(null);
  const [starting, setStarting] = useState(false);
  const [sending, setSending] = useState(false);
  const cls = useWorkflowRun(classifyRun?.requestId ?? null, classifyRun?.steps ?? []);
  const classifying = classifyRun !== null && (cls.status === 'running' || cls.status === 'connecting');
  const uploading = uploads.some((u) => u.state === 'uploading');
  const base = mode === 'broker' ? '/broker/submissions' : '/customer/applications';

  // Refresh the case (checklist, document records) whenever a classification run ends.
  const { refetch } = detail;
  useEffect(() => {
    if (cls.status === 'completed' || cls.status === 'failed') void refetch();
  }, [cls.status, refetch]);

  // Reattach to an extraction that was still running when the page was reloaded.
  const d = detail.data;
  useEffect(() => {
    if (mode !== 'broker' || extractRun || !d || d.case.status !== 'extracting') return;
    const live = d.runs.find((r) => r.workflowId === 'WF-02' && (r.status === 'running' || r.status === 'queued'));
    if (!live) return;
    api.get<{ id: string; correlationId: string; steps: StartedRun['steps'] }>(`/workflows/runs/${live.id}`)
      .then((r) => setExtractRun({ requestId: r.id, correlationId: r.correlationId, steps: r.steps }))
      .catch(() => undefined);
  }, [d, extractRun, setExtractRun, mode]);

  const serverDocs = useMemo(() => (d?.documents ?? []).filter((x) => !x.superseded), [d]);
  // Documents that were split into several (a scan holding more than one) are shown as their parts.
  const supersededIds = useMemo(() => new Set((d?.documents ?? []).filter((x) => x.superseded).map((x) => x.id)), [d]);
  const byId = useMemo(() => Object.fromEntries(serverDocs.map((x) => [x.id, x])) as Record<string, DocRecord>, [serverDocs]);

  const rows: FileRow[] = useMemo(() => {
    const out: FileRow[] = [];
    const classified = (id: string, name: string, size: number, cat: string | null, conf: number | null): FileRow =>
      ({ id, name, sizeBytes: size, status: 'classified', detectedType: docLabel(cat), confidence: conf ?? undefined });
    for (const u of uploads) {
      if (u.state === 'uploading') { out.push({ id: u.localId, name: u.name, sizeBytes: u.sizeBytes, status: 'uploading', progress: u.progress }); continue; }
      if (u.state === 'failed') { out.push({ id: u.localId, name: u.name, sizeBytes: u.sizeBytes, status: 'failed', error: u.error }); continue; }
      const server = u.docId ? byId[u.docId] : undefined;
      const item = u.docId ? cls.items[u.docId] : undefined;
      if (u.docId && supersededIds.has(u.docId)) continue;
      if (item?.status === 'failed') { out.push({ id: u.docId ?? u.localId, name: u.name, sizeBytes: u.sizeBytes, status: 'failed', error: item.data.error as string }); continue; }
      if (item?.status === 'classified') { out.push(classified(u.docId ?? u.localId, u.name, u.sizeBytes, item.data.category as string, item.data.confidence as number)); continue; }
      if (server?.classifiedAs && item?.status !== 'classifying') { out.push(classified(server.id, u.name, u.sizeBytes, server.classifiedAs, server.classificationConfidence)); continue; }
      out.push({ id: u.docId ?? u.localId, name: u.name, sizeBytes: u.sizeBytes, status: 'classifying' });
    }
    const local = new Set(uploads.map((u) => u.docId));
    for (const s of serverDocs) {
      if (!local.has(s.id)) out.push(s.classifiedAs ? classified(s.id, s.originalFilename, s.sizeBytes, s.classifiedAs, s.classificationConfidence)
        : { id: s.id, name: s.originalFilename, sizeBytes: s.sizeBytes, status: 'classifying' });
    }
    return out;
  }, [uploads, byId, serverDocs, cls.items, supersededIds]);

  const classifiedCount = rows.filter((r) => r.status === 'classified').length;

  const startClassify = useCallback(async (ids: string[]) => {
    try {
      setClassifyRun(await api.post<StartedRun>(`/cases/${caseId}/documents/classify`, { documentIds: ids }));
    } catch (e) {
      toast.error('Could not classify the documents', msg(e, 'Please try again.'));
    }
  }, [caseId]);

  const onFiles = (accepted: File[], rejected: { file: File; reason: string }[]) => {
    rejected.forEach((r) => toast.error('File not accepted', r.reason));
    if (accepted.length === 0) return;
    const batch = accepted.map((file) => ({ file, localId: crypto.randomUUID() }));
    setUploads((u) => [...u, ...batch.map((b) => ({ localId: b.localId, name: b.file.name, sizeBytes: b.file.size, progress: 0, state: 'uploading' as const }))]);
    const patch = (localId: string, p: Partial<LocalUpload>) => setUploads((u) => u.map((x) => (x.localId === localId ? { ...x, ...p } : x)));
    void Promise.all(batch.map(async ({ file, localId }) => {
      const form = new FormData();
      form.append('files', file, file.name);
      try {
        const res = await api.upload<UploadResult>(`/cases/${caseId}/documents`, form, (progress) => patch(localId, { progress }));
        const doc = res.documents[0];
        if (!doc) throw new ApiError('UPLOAD_FAILED', res.rejected[0]?.message ?? 'The file was not accepted.', 422, '');
        patch(localId, { docId: doc.id, state: 'uploaded', progress: 1 });
        return doc.id;
      } catch (e) {
        patch(localId, { state: 'failed', error: msg(e, 'The upload failed.') });
        toast.error(`${file.name} was not uploaded`, msg(e, 'Please try again.'));
        return null;
      }
    })).then((ids) => {
      const ok = ids.filter((i): i is string => i !== null);
      if (ok.length > 0) void startClassify(ok);
    });
  };

  const remove = async (id: string) => {
    const upload = uploads.find((u) => u.docId === id || u.localId === id);
    if (!id.startsWith('DOC-')) { setUploads((u) => u.filter((x) => x.localId !== id)); return; }
    try {
      await api.del(`/documents/${id}`);
      setUploads((u) => u.filter((x) => x.docId !== id));
      await refetch();
    } catch (e) {
      toast.error(`Could not remove ${upload?.name ?? 'the document'}`, msg(e, 'Please try again.'));
    }
  };

  const extract = async (force = false) => {
    setStarting(true);
    try {
      setExtractRun(await api.post<StartedRun>(`/cases/${caseId}/extract`, { force }));
    } catch (e) {
      toast.error('Could not start extraction', msg(e, 'Please try again.'));
    } finally {
      setStarting(false);
    }
  };

  const sendToBroker = async () => {
    setSending(true);
    try {
      await api.post(`/cases/${caseId}/submit`);
      onSubmitted();
    } catch (e) {
      toast.error('Could not send your application', msg(e, 'Please try again.'));
    } finally {
      setSending(false);
    }
  };

  const retryRun = async () => {
    if (!extractRun) return;
    try {
      setExtractRun(await api.post<StartedRun>(`/workflows/runs/${extractRun.requestId}/retry`));
    } catch (e) {
      toast.error('Could not retry', msg(e, 'Please try again.'));
    }
  };

  // Live checklist: ticks as classification chips arrive, then settles on the server's answer.
  const checklist = (d?.case.checklist ?? []).map((c) => {
    const have = c.status === 'present' || rows.some((r) => r.status === 'classified' && CHECKLIST_KEY[Object.entries(CATEGORY_LABEL).find(([, v]) => v === r.detectedType)?.[0] ?? ''] === c.key);
    return { ...c, status: have ? ('present' as const) : c.status };
  });
  const missingRequired = checklist.filter((c) => c.required && c.status !== 'present');
  const meta = d ? PRODUCT_META[d.case.product] : null;

  if (extractRun) {
    return (
      <ProcessRunner
        requestId={extractRun.requestId} title="Reading your documents" steps={extractRun.steps}
        onCompleted={() => void refetch()} onRetry={() => void retryRun()}
        onContinueManually={() => navigate(`${base}/${caseId}`)}
        renderResult={(result) => (
          <ExtractionResult result={result} retrying={starting} onRetryAi={() => void extract(false)}
            actions={<>
              <Link to={`${base}/${caseId}?tab=data`}><Button rightIcon={<ArrowRight size={16} />}>Review extracted data</Button></Link>
              <Button variant="outline" onClick={() => setExtractRun(null)}>Add more documents</Button>
            </>} />
        )}
      />
    );
  }

  if (submitted) {
    return (
      <Card data-enter className="mx-auto max-w-xl text-center">
        <span className="mx-auto grid h-14 w-14 place-items-center rounded-full bg-ok text-surface"><Check size={28} strokeWidth={3} aria-hidden="true" /></span>
        <h2 className="mt-4 text-h2 font-semibold text-fg">Sent to your broker</h2>
        <p className="mt-1 text-body text-fg-muted">
          {d ? `${d.organisation?.name ?? 'Your broker'} has your ${meta?.label.toLowerCase()} ${d.case.businessType === 'renewal' ? 'renewal' : 'application'}` : 'Your broker has your application'}
          {' '}and will review it. We will tell you when something needs you.
        </p>
        <p className="mt-3"><CopyRef value={caseId} /></p>
        <div className="mt-5 flex justify-center gap-2">
          <Link to="/customer/applications"><Button rightIcon={<ArrowRight size={16} />}>Track my application</Button></Link>
          <Link to="/customer"><Button variant="outline">Back to home</Button></Link>
        </div>
      </Card>
    );
  }

  const status = d?.case.status;
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="space-y-4 lg:col-span-2">
        <Card data-enter>
          <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <CopyRef value={caseId} />
            {meta && <Badge tone={d?.case.product === 'LIFE' ? 'info' : 'primary'}><meta.Icon size={12} aria-hidden="true" />{meta.label}</Badge>}
            {d && <span className="text-small text-fg-muted">{mode === 'broker' ? `${d.customer.fullName} · ` : ''}{d.case.businessType === 'renewal' ? 'Renewal' : 'New business'}</span>}
          </div>
          <FileDropzone rows={rows} onFiles={onFiles} onRemove={(id) => void remove(id)} />
          {cls.status === 'failed' && cls.error && (
            <div role="alert" className="mt-4 rounded-input border border-danger bg-danger-soft p-3 text-small">
              <p className="flex items-center gap-2 font-semibold text-danger"><XCircle size={16} aria-hidden="true" />Classification didn't finish</p>
              <p className="mt-1 text-fg-muted">{cls.error.message}</p>
              <Button size="sm" className="mt-2" leftIcon={<RotateCcw size={14} />} onClick={() => classifyRun && void api.post<StartedRun>(`/workflows/runs/${classifyRun.requestId}/retry`).then(setClassifyRun).catch((e) => toast.error('Could not retry', msg(e, 'Please try again.')))}>Retry</Button>
            </div>
          )}
        </Card>
        <div data-enter className="flex flex-wrap items-center gap-3">
          {mode === 'broker' ? (
            <Button size="lg" onClick={() => void extract(false)} loading={starting} disabled={classifiedCount === 0 || classifying || uploading}
              leftIcon={status === 'ocr_review' ? <RefreshCw size={18} /> : <FilePlus2 size={18} />}>
              {status === 'ocr_review' ? 'Re-run extraction' : 'Extract data'}
            </Button>
          ) : status === 'awaiting_customer_docs' ? (
            <Link to={`/customer/applications/${caseId}`}><Button size="lg" variant="outline">Back to my application</Button></Link>
          ) : (
            <Button size="lg" onClick={() => void sendToBroker()} loading={sending} disabled={classifiedCount === 0 || classifying || uploading} leftIcon={<Send size={18} />}>
              Send to my broker
            </Button>
          )}
          <p className="text-small text-fg-subtle">
            {uploading ? 'Uploading…' : classifying ? 'Working out what each file is…'
              : classifiedCount === 0 ? 'Add at least one document to continue.'
                : mode === 'customer' && missingRequired.length > 0 ? `${classifiedCount} ready. Your broker will ask for ${missingRequired.length === 1 ? 'the missing document' : `the ${missingRequired.length} missing documents`} if you send now.`
                  : `${classifiedCount} document${classifiedCount === 1 ? '' : 's'} ready`}
          </p>
          {mode === 'broker' && d && status && !['draft', 'submitted_to_broker'].includes(status) && (
            <Link to={`${base}/${caseId}`} className="text-small font-semibold text-primary-text hover:underline">Open the case</Link>
          )}
        </div>
      </div>

      <div className="space-y-4">
        <Card data-enter title="Required documents" subtitle="Ticks as each file is recognised">
          {!d ? <Skeleton className="h-32" /> : (
            <ul className="space-y-2.5" aria-label="Document checklist">
              {checklist.map((c) => (
                <li key={c.key} className="flex items-start gap-2.5 text-small">
                  <span className="mt-0.5 shrink-0">
                    {c.status === 'present' ? <Check size={16} className="text-ok" strokeWidth={3} aria-label="Present" />
                      : c.status === 'missing' ? <XCircle size={16} className="text-danger" aria-label="Missing" />
                        : <CircleDashed size={16} className="text-fg-subtle" aria-label={c.status === 'conditional' ? 'Conditional' : 'Optional'} />}
                  </span>
                  <span className="min-w-0">
                    <span className={cn(c.status === 'present' ? 'text-fg' : 'text-fg-muted')}>{c.label}</span>
                    {c.status !== 'present' && c.note && <span className="block text-caption text-fg-subtle">{c.note}</span>}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
        {mode === 'broker' && d?.organisation && (
          <Card data-enter title="Other ways to submit">
            <p className="text-small text-fg-muted">Email the documents to the portal and a case is created automatically for registered brokers.</p>
            <p className="mt-2"><CopyRef value="submissions@apa-onehub.example" /></p>
          </Card>
        )}
      </div>
    </div>
  );
}

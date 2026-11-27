import { useEffect, useState } from 'react';
import { ProcessRunner } from '@/components/process/ProcessRunner';
import { api, ApiError } from '@/lib/api';
import type { CaseDetailData, StartedRun } from '@/lib/caseTypes';
import { toast } from '@/store/toast';

/** The generation of the policy (WF-05), shown live while it runs and again if it failed, with Retry. Reattaches to a run already in
 *  progress, so reloading the page mid-run still shows it. Used by the insurer and by the broker. */
export function PolicyIssue({ data, onChanged, start }: { data: CaseDetailData; onChanged: () => void; start?: StartedRun | null }) {
  const status = data.case.status;
  const [run, setRun] = useState<StartedRun | null>(start ?? null);

  useEffect(() => {
    if (start) setRun(start);
  }, [start]);

  useEffect(() => {
    if (run || status !== 'generating_policy') return;
    const latest = data.runs.find((r) => r.workflowId === 'WF-05');
    if (!latest) return;
    api.get<{ id: string; correlationId: string; steps: StartedRun['steps'] }>(`/workflows/runs/${latest.id}`)
      .then((r) => setRun({ requestId: r.id, correlationId: r.correlationId, steps: r.steps }))
      .catch(() => undefined);
  }, [data.runs, status, run]);

  if (!run) return null;
  const retry = async () => {
    try {
      setRun(await api.post<StartedRun>(`/cases/${data.case.id}/issue`));
      onChanged();
    } catch (e) {
      toast.error('Could not restart it', e instanceof ApiError ? e.message : 'Please try again.');
    }
  };
  return (
    <ProcessRunner requestId={run.requestId} title="Generating the policy" steps={run.steps} onCompleted={() => onChanged()} onRetry={() => void retry()}
      renderResult={(r) => (
        <p className="text-small text-fg">Policy <span className="font-mono font-semibold">{String(r.policyId)}</span> is drafted with {Array.isArray(r.documents) ? r.documents.length : 4} documents
          {r.wordingSource === 'fallback' ? ', using the standard wording.' : ', with wording drafted by AI and every figure taken from the quote.'}</p>
      )} />
  );
}

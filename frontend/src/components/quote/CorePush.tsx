import { useEffect, useState } from 'react';
import { ProcessRunner } from '@/components/process/ProcessRunner';
import { api, ApiError } from '@/lib/api';
import type { CaseDetailData, StartedRun } from '@/lib/caseTypes';
import { toast } from '@/store/toast';

/** The registration with the insurer's core (WF-04), shown live while it runs and again if it failed, with Retry. It reattaches
 *  to a run already in progress, so reloading the page mid-push still shows it. */
export function CorePush({ data, onChanged }: { data: CaseDetailData; onChanged: () => void }) {
  const status = data.case.status;
  const [run, setRun] = useState<StartedRun | null>(null);

  useEffect(() => {
    if (run || !['pushing_to_core', 'core_error'].includes(status)) return;
    const latest = data.runs.find((r) => r.workflowId === 'WF-04');
    if (!latest) return;
    api.get<{ id: string; correlationId: string; steps: StartedRun['steps'] }>(`/workflows/runs/${latest.id}`)
      .then((r) => setRun({ requestId: r.id, correlationId: r.correlationId, steps: r.steps }))
      .catch(() => undefined);
  }, [data.runs, status, run]);

  if (!run) return null;
  const retry = async () => {
    try {
      setRun(await api.post<StartedRun>(`/cases/${data.case.id}/core/retry`));
      onChanged();
    } catch (e) {
      toast.error('Could not retry', e instanceof ApiError ? e.message : 'Please try again.');
    }
  };
  return (
    <ProcessRunner requestId={run.requestId} title="Registering with the insurer's core" steps={run.steps} onCompleted={() => onChanged()} onRetry={() => void retry()}
      renderResult={(r) => (
        <p className="text-small text-fg">Accepted by the core as <span className="font-mono font-semibold">{String(r.coreRef)}</span>. {String(r.option)} · KES {Number(r.premium).toLocaleString('en-KE')}.
          The policy is prepared next.</p>
      )} />
  );
}

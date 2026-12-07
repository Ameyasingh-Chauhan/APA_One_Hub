import { useEffect, useState } from 'react';
import { ProcessRunner } from '@/components/process/ProcessRunner';
import { Info } from 'lucide-react';
import { api, ApiError } from '@/lib/api';
import { formatINR } from '@/lib/format';
import type { CaseDetailData, StartedRun } from '@/lib/caseTypes';
import { toast } from '@/store/toast';

/** The registration with the insurer's core (WF-04), shown live while it runs and again if it failed, with Retry. It reattaches
 *  to a run already in progress, so reloading the page mid-push still shows it. */
export function CorePush({ data, onChanged, audience = 'broker' }: { data: CaseDetailData; onChanged: () => void; audience?: 'broker' | 'insurer' }) {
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
    <div className="space-y-2">
      <p className="flex items-start gap-2 rounded-input border border-info bg-info-soft px-3 py-2 text-small text-fg">
        <Info size={16} className="mt-0.5 shrink-0 text-info" aria-hidden="true" />
        <span>{audience === 'broker'
          ? <><strong>Automatic: nothing for you to do.</strong> The customer accepted the quote, so their application is being registered in APA's core system. APA then issues the policy, and you forward APA's payment link to the customer.</>
          : <><strong>Automatic.</strong> The customer accepted the quote. Once the core accepts it, the policy documents are drafted for you to issue.</>}</span>
      </p>
    <ProcessRunner requestId={run.requestId} title="Registering with the insurer's core" steps={run.steps} onCompleted={() => onChanged()} onRetry={() => void retry()}
      renderResult={(r) => (
        <p className="text-small text-fg">Accepted by the core as <span className="font-mono font-semibold">{String(r.coreRef)}</span>. {String(r.option)} · {formatINR(Number(r.premium))}.
          The policy is prepared next.</p>
      )} />
    </div>
  );
}

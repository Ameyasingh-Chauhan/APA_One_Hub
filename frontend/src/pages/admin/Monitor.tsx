import { WorkflowMonitor } from '@/components/reports/WorkflowMonitor';
import { PageHeader } from '../common/PageHeader';

export default function AdminMonitor() {
  return (
    <div>
      <PageHeader title="Workflow monitor" subtitle="Every AutomationEdge-shaped run: correlation id, steps, timings, logs and retry" />
      <WorkflowMonitor base="/broker" />
    </div>
  );
}

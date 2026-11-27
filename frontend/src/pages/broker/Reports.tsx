import { useSearchParams } from 'react-router-dom';
import { BrokerAnalytics } from '@/components/reports/BrokerAnalytics';
import { DocumentRepository } from '@/components/reports/DocumentRepository';
import { IntegrationMap } from '@/components/reports/IntegrationMap';
import { ReportsTab } from '@/components/reports/ReportsTab';
import { WorkflowMonitor } from '@/components/reports/WorkflowMonitor';
import { TabPanel, Tabs } from '@/components/ui';
import { PageHeader } from '../common/PageHeader';

const TABS = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'reports', label: 'Reports' },
  { id: 'documents', label: 'Documents' },
  { id: 'integration', label: 'System integration' },
  { id: 'monitor', label: 'Workflow monitor' },
];

/** Reports & documents (docs/05 §9). The tab lives in the URL so every view can be linked to. */
export default function BrokerReports() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((t) => t.id === params.get('tab')) ? (params.get('tab') as string) : 'dashboard';
  return (
    <div>
      <PageHeader title="Reports & documents" subtitle="How the book is performing, every report and document, and the systems behind it" />
      <Tabs label="Report sections" items={TABS} value={tab} onChange={(t) => setParams(t === 'dashboard' ? {} : { tab: t }, { replace: true })} className="mb-5" />
      <TabPanel id="dashboard" value={tab}><BrokerAnalytics /></TabPanel>
      <TabPanel id="reports" value={tab}><ReportsTab /></TabPanel>
      <TabPanel id="documents" value={tab}><DocumentRepository /></TabPanel>
      <TabPanel id="integration" value={tab}><IntegrationMap /></TabPanel>
      <TabPanel id="monitor" value={tab}><WorkflowMonitor /></TabPanel>
    </div>
  );
}

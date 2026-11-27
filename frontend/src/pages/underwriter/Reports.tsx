import { useSearchParams } from 'react-router-dom';
import { DocumentRepository } from '@/components/reports/DocumentRepository';
import { InsurerAnalytics } from '@/components/reports/InsurerAnalytics';
import { ReportsTab } from '@/components/reports/ReportsTab';
import { TabPanel, Tabs } from '@/components/ui';
import { PageHeader } from '../common/PageHeader';

const TABS = [{ id: 'dashboard', label: 'Dashboard' }, { id: 'reports', label: 'Reports' }, { id: 'documents', label: 'Documents' }];

/** The insurer's reports: underwriting decisions, production, claims and broker balances, the report catalogue and the documents. */
export default function UnderwriterReports() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.some((t) => t.id === params.get('tab')) ? (params.get('tab') as string) : 'dashboard';
  return (
    <div>
      <PageHeader title="Reports" subtitle="Underwriting, production, claims and what brokers owe APA" />
      <Tabs label="Report sections" items={TABS} value={tab} onChange={(t) => setParams(t === 'dashboard' ? {} : { tab: t }, { replace: true })} className="mb-5" />
      <TabPanel id="dashboard" value={tab}><InsurerAnalytics /></TabPanel>
      <TabPanel id="reports" value={tab}><ReportsTab /></TabPanel>
      <TabPanel id="documents" value={tab}><DocumentRepository base="/underwriter" /></TabPanel>
    </div>
  );
}

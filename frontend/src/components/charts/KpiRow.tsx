import { Banknote, CheckCircle2, ClipboardCheck, Clock, FileStack, Gauge, ScanText, ShieldCheck, Users, Wallet, Wrench, type LucideIcon } from 'lucide-react';
import { KpiCard, Skeleton } from '@/components/ui';
import type { Kpi } from '@/lib/reportTypes';
import { fmt } from './ChartKit';

const ICONS: Record<string, LucideIcon> = {
  submissions: FileStack, turnaround: Clock, ftc: CheckCircle2, accuracy: ScanText, premium: Banknote, selfService: Users,
  pending: ClipboardCheck, acceptance: ShieldCheck, uwTime: Clock, claimsPaid: Wrench, netOutstanding: Wallet,
};

/** A row of stat tiles from a report's KPI list; each tile formats by its kind and may link to its detail. */
export function KpiRow({ kpis, links = {}, emphasis, cols = 'xl:grid-cols-6' }: { kpis: Kpi[] | null; links?: Record<string, string>; emphasis?: string; cols?: string }) {
  return (
    <div className={`grid gap-4 sm:grid-cols-2 lg:grid-cols-3 ${cols}`}>
      {kpis ? kpis.map((k) => (
        <div key={k.key} data-enter>
          <KpiCard label={k.label} value={k.value} format={(n) => fmt(n, k.format === 'inr' ? 'inrCompact' : k.format)} delta={k.delta ?? undefined}
            deltaLabel={k.deltaLabel} invertDelta={k.invert} secondary={k.secondary} target={k.target} spark={k.spark} icon={ICONS[k.key] ?? Gauge}
            emphasis={k.key === emphasis} to={links[k.key]} />
        </div>
      )) : Array.from({ length: 6 }, (_, i) => <Skeleton key={i} className="h-[150px] rounded-card" />)}
    </div>
  );
}

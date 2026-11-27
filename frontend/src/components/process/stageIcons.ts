import {
  CircleDot, Cpu, FileCheck, Gauge, GitCompareArrows, Inbox, Layers, ScanSearch, ShieldCheck, Sparkles, type LucideIcon,
} from 'lucide-react';

/** One icon per kind of pipeline step, so a stage says what it does before it is read. */
const BY_ID: Record<string, LucideIcon> = {
  receive: Inbox, upload: Inbox,
  classify: ScanSearch,
  ocr: Layers, prepare: Layers,
  extract: Sparkles,
  cross_check: GitCompareArrows,
  validate: ShieldCheck, rules: ShieldCheck, duplicate: ShieldCheck,
  checklist: FileCheck,
  score: Gauge,
};

export const stageIcon = (id: string): LucideIcon => BY_ID[id] ?? (id.includes('core') ? Cpu : CircleDot);

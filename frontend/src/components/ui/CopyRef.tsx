import { useState, type MouseEvent } from 'react';
import { Check, Copy } from 'lucide-react';
import { cn } from '@/lib/cn';

/** A reference number with click-to-copy (SUB-2026-004127, P/MP/26/00418 …). */
export function CopyRef({ value, className }: { value: string; className?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async (e: MouseEvent) => {
    e.stopPropagation();                 // copying must never trigger the row it sits in
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1400);
    } catch {
      /* clipboard blocked — the text remains selectable */
    }
  };
  return (
    <button type="button" onClick={(e) => void copy(e)} aria-label={copied ? `${value} copied` : `Copy ${value}`}
      className={cn('group inline-flex items-center gap-1.5 rounded-md px-1 -mx-1 font-mono text-small font-medium tabular text-fg hover:bg-surface-2', className)}>
      <span className="select-all">{value}</span>
      {copied ? <Check size={14} className="text-ok" aria-hidden="true" />
        : <Copy size={14} className="text-fg-subtle opacity-60 transition-opacity group-hover:opacity-100" aria-hidden="true" />}
      <span aria-live="polite" className="sr-only">{copied ? 'Copied' : ''}</span>
    </button>
  );
}

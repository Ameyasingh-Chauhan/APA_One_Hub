import { useId, useRef, useState, type DragEvent, type ReactNode } from 'react';
import { Camera, CheckCircle2, FileText, Image as ImageIcon, Trash2, UploadCloud, XCircle } from 'lucide-react';
import { cn } from '@/lib/cn';
import { Button } from './Button';
import { ProgressBar } from './ProgressBar';
import { Spinner } from './Spinner';

export const ACCEPTED = ['pdf', 'png', 'jpg', 'jpeg', 'webp', 'docx', 'xlsx'];
export const MAX_MB = 20;

export type FileRowStatus = 'uploading' | 'classifying' | 'classified' | 'failed';

export interface FileRow {
  id: string;
  name: string;
  sizeBytes: number;
  status: FileRowStatus;
  /** 0..1 while uploading */
  progress?: number;
  /** e.g. "Logbook" */
  detectedType?: string;
  confidence?: number;
  error?: string;
}

/** Validate before upload; return a readable reason or null (docs/06 §11 tone). */
export function validateFile(f: File): string | null {
  const ext = f.name.split('.').pop()?.toLowerCase() ?? '';
  if (!ACCEPTED.includes(ext)) return `${f.name} is a .${ext || '?'} file — use PDF, an image, Word or Excel.`;
  const mb = f.size / (1024 * 1024);
  if (mb > MAX_MB) return `That file is ${Math.round(mb)} MB — the limit is ${MAX_MB} MB. Try a photo instead of a scan.`;
  return null;
}

export function FileDropzone({ onFiles, rows = [], hint, className, compact = false, capture = true, onRemove, disabled = false }: {
  onFiles: (accepted: File[], rejected: { file: File; reason: string }[]) => void;
  rows?: FileRow[];
  hint?: ReactNode;
  className?: string;
  compact?: boolean;
  capture?: boolean;
  /** shows a remove button on finished rows */
  onRemove?: (id: string) => void;
  disabled?: boolean;
}) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const camera = useRef<HTMLInputElement>(null);
  const id = useId();

  const take = (list: FileList | null) => {
    if (!list || disabled) return;
    const accepted: File[] = [];
    const rejected: { file: File; reason: string }[] = [];
    Array.from(list).forEach((f) => {
      const reason = validateFile(f);
      if (reason) rejected.push({ file: f, reason });
      else accepted.push(f);
    });
    onFiles(accepted, rejected);
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    take(e.dataTransfer.files);
  };

  return (
    <div className={className}>
      <div
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={cn('flex flex-col items-center justify-center rounded-card border-2 border-dashed text-center transition-colors duration-150',
          compact ? 'gap-2 px-4 py-6' : 'gap-3 px-6 py-10',
          over ? 'border-primary bg-primary-soft' : 'border-border-strong bg-surface-2', disabled && 'opacity-60')}
      >
        <UploadCloud size={compact ? 28 : 36} className={over ? 'text-primary' : 'text-fg-subtle'} aria-hidden="true" />
        <div>
          <p className="font-semibold text-fg">Drag and drop files here</p>
          <p className="mt-1 max-w-md text-small text-fg-subtle">
            {hint ?? `PDF, image, Word or Excel. Handwritten forms and phone photos are supported. Up to ${MAX_MB} MB per file.`}
          </p>
        </div>
        <div className="flex flex-wrap justify-center gap-2">
          <Button variant="outline" size="sm" disabled={disabled} onClick={() => input.current?.click()} leftIcon={<FileText size={16} />}>Choose files</Button>
          {capture && (
            <Button variant="outline" size="sm" disabled={disabled} onClick={() => camera.current?.click()} leftIcon={<Camera size={16} />}>Take a photo</Button>
          )}
        </div>
        <input ref={input} id={id} type="file" multiple className="sr-only" accept={ACCEPTED.map((e) => `.${e}`).join(',')}
          onChange={(e) => { take(e.target.files); e.target.value = ''; }} />
        <input ref={camera} type="file" accept="image/*" capture="environment" className="sr-only"
          onChange={(e) => { take(e.target.files); e.target.value = ''; }} />
      </div>

      {rows.length > 0 && (
        <ul className="mt-3 divide-y divide-border rounded-card border border-border bg-surface">
          {rows.map((r) => (
            <li key={r.id} className="flex items-center gap-3 px-4 py-3">
              {/\.(png|jpe?g|webp)$/i.test(r.name) ? <ImageIcon size={18} className="shrink-0 text-fg-subtle" aria-hidden="true" />
                : <FileText size={18} className="shrink-0 text-fg-subtle" aria-hidden="true" />}
              <div className="min-w-0 flex-1">
                <p className="truncate text-small font-medium text-fg">{r.name}</p>
                {r.status === 'uploading' ? <ProgressBar value={r.progress ?? 0} className="mt-1.5" label={`Uploading ${r.name}`} />
                  : <p className="text-caption text-fg-subtle">{r.sizeBytes < 1024 * 1024 ? `${Math.max(1, Math.round(r.sizeBytes / 1024))} KB` : `${(r.sizeBytes / 1024 / 1024).toFixed(1)} MB`}</p>}
              </div>
              <FileStatus row={r} />
              {onRemove && (r.status === 'classified' || r.status === 'failed') && (
                <button type="button" onClick={() => onRemove(r.id)} aria-label={`Remove ${r.name}`}
                  className="grid h-9 w-9 shrink-0 place-items-center rounded-input text-fg-subtle hover:bg-surface-2 hover:text-danger">
                  <Trash2 size={16} />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function FileStatus({ row }: { row: FileRow }) {
  if (row.status === 'uploading') return <span className="text-caption text-fg-subtle">Uploading</span>;
  if (row.status === 'classifying')
    return <span className="inline-flex items-center gap-1.5 text-caption text-info"><Spinner size={12} />Classifying</span>;
  if (row.status === 'failed')
    return <span className="inline-flex items-center gap-1.5 text-caption text-danger" title={row.error}><XCircle size={14} />Failed</span>;
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-caption font-medium text-ok">
      <CheckCircle2 size={14} aria-hidden="true" />
      {row.detectedType}{row.confidence !== undefined && ` (${Math.round(row.confidence * 100)}%)`}
    </span>
  );
}

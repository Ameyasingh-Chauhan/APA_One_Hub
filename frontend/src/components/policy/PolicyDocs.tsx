import { useEffect, useState } from 'react';
import { Download, Eye, FileText } from 'lucide-react';
import { Button, Modal, Spinner } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { formatRelative } from '@/lib/format';
import type { PolicyDocLink } from '@/lib/policyTypes';
import { toast } from '@/store/toast';

const pathOf = (url: string) => url.replace(/^\/api/, '');

/** A PDF in a modal. The file is fetched with the bearer header and shown from an object URL, so no token ever goes in a URL. */
export function DocViewer({ doc, onClose }: { doc: PolicyDocLink | null; onClose: () => void }) {
  const [src, setSrc] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!doc) return;
    let url: string | null = null;
    let cancelled = false;
    setSrc(null);
    setError(null);
    api.blob(pathOf(doc.url))
      .then((b) => {
        if (cancelled) return;
        url = URL.createObjectURL(b);
        setSrc(url);
      })
      .catch((e) => !cancelled && setError(e instanceof ApiError ? e.message : 'The document could not be opened.'));
    return () => {
      cancelled = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [doc]);

  return (
    <Modal open={doc !== null} onClose={onClose} size="lg" title={doc?.label ?? 'Document'}
      footer={doc && <Button variant="outline" leftIcon={<Download size={16} />} onClick={() => void download(doc)}>Download</Button>}>
      <div className="h-[68vh] overflow-hidden rounded-input border border-border bg-surface-2">
        {error ? <p role="alert" className="p-4 text-small text-danger">{error}</p>
          : src ? <iframe title={doc?.label ?? 'Document'} src={src} className="h-full w-full" />
            : <div className="grid h-full place-items-center"><Spinner label="Opening the document" /></div>}
      </div>
    </Modal>
  );
}

async function download(doc: PolicyDocLink): Promise<void> {
  try {
    const b = await api.blob(pathOf(doc.url));
    const a = document.createElement('a');
    a.href = URL.createObjectURL(b);
    a.download = `${doc.label.replace(/\s+/g, '-').toLowerCase()}.pdf`;
    a.click();
    window.setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) {
    toast.error('Could not download it', e instanceof ApiError ? e.message : 'Please try again.');
  }
}

/** The documents of a policy, each with View and Download. */
export function DocList({ docs, onOpen }: { docs: PolicyDocLink[]; onOpen: (d: PolicyDocLink) => void }) {
  if (docs.length === 0) return <p className="text-small text-fg-muted">No documents are available to you yet.</p>;
  return (
    <ul className="divide-y divide-border rounded-input border border-border">
      {docs.map((d) => (
        <li key={d.kind} className="flex items-center justify-between gap-3 px-3 py-2.5">
          <span className="flex min-w-0 items-center gap-2.5"><FileText size={18} className="shrink-0 text-fg-subtle" aria-hidden="true" />
            <span className="min-w-0"><span className="block truncate text-small font-medium text-fg">{d.label}</span>
              {d.generatedAt && <span className="block text-caption text-fg-subtle">PDF · {formatRelative(d.generatedAt)}</span>}</span></span>
          <span className="flex shrink-0 gap-1.5">
            <Button size="sm" variant="outline" leftIcon={<Eye size={14} />} onClick={() => onOpen(d)}>View</Button>
            <Button size="sm" variant="ghost" aria-label={`Download ${d.label}`} onClick={() => void download(d)}><Download size={15} /></Button>
          </span>
        </li>
      ))}
    </ul>
  );
}

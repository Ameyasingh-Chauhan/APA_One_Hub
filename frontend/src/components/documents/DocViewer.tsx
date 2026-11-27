import { Download } from 'lucide-react';
import { Button, Modal, Skeleton } from '@/components/ui';
import type { DocRecord } from '@/lib/caseTypes';
import { docLabel } from '@/lib/docs';
import { useBlobUrl } from '@/lib/useBlobUrl';

/** Opens a stored document. Images and PDFs render inline (fetched with the auth header). */
export function DocViewer({ doc, onClose }: { doc: DocRecord | null; onClose: () => void }) {
  return (
    <Modal open={!!doc} onClose={onClose} size="lg" title={doc?.originalFilename ?? ''} description={doc ? docLabel(doc.classifiedAs) : undefined}>
      {doc && <Body doc={doc} />}
    </Modal>
  );
}

function Body({ doc }: { doc: DocRecord }) {
  const { url, error } = useBlobUrl(`/documents/${doc.id}/file`);
  const isImage = doc.mimeType.startsWith('image/');
  const isPdf = doc.mimeType === 'application/pdf';
  if (error) return <p role="alert" className="py-6 text-center text-small text-danger">This document could not be loaded. Close this and try again.</p>;
  if (!url) return <Skeleton className="h-[60vh] w-full" />;
  if (isImage) return <img src={url} alt={doc.originalFilename} className="mx-auto max-h-[70vh] rounded-input border border-border" />;
  if (isPdf) return <iframe src={url} title={doc.originalFilename} className="h-[70vh] w-full rounded-input border border-border" />;
  return (
    <div className="py-8 text-center">
      <p className="text-fg-muted">This file type can't be previewed here.</p>
      <a href={url} download={doc.originalFilename} className="mt-3 inline-block">
        <Button leftIcon={<Download size={16} />}>Download</Button>
      </a>
    </div>
  );
}

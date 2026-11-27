import { FileText } from 'lucide-react';
import { Skeleton } from '@/components/ui';
import { cn } from '@/lib/cn';
import { useBlobUrl } from '@/lib/useBlobUrl';

/** A document's thumbnail, fetched with the auth header (no token in a URL). */
export function DocThumb({ docId, className, alt = '' }: { docId: string; className?: string; alt?: string }) {
  const { url, error } = useBlobUrl(`/documents/${docId}/thumb`);
  if (error) {
    return (
      <span className={cn('grid place-items-center rounded-md bg-surface-2 text-fg-subtle', className)} aria-hidden="true">
        <FileText size={18} />
      </span>
    );
  }
  if (!url) return <Skeleton className={cn('rounded-md', className)} />;
  return <img src={url} alt={alt} className={cn('rounded-md border border-border bg-surface-2 object-cover object-top', className)} />;
}

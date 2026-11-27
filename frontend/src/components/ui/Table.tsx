import type { ReactNode } from 'react';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { cn } from '@/lib/cn';
import { Button } from './Button';
import { Skeleton } from './Skeleton';

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  /** Right-aligned, tabular numerals (money, counts). */
  numeric?: boolean;
  sortable?: boolean;
  className?: string;
  /** Hide this column in the stacked mobile card. */
  hideOnMobile?: boolean;
}

interface TableProps<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  loading?: boolean;
  skeletonRows?: number;
  empty?: ReactNode;
  onRowClick?: (row: T) => void;
  selectable?: boolean;
  selected?: Set<string>;
  onSelectedChange?: (next: Set<string>) => void;
  sort?: { key: string; dir: 'asc' | 'desc' };
  onSortChange?: (s: { key: string; dir: 'asc' | 'desc' }) => void;
  caption?: string;
  /** Primary cell for the stacked mobile card header. */
  mobileTitle?: (row: T) => ReactNode;
  className?: string;
}

export function Table<T>({
  columns, rows, rowKey, loading, skeletonRows = 6, empty, onRowClick, selectable, selected, onSelectedChange,
  sort, onSortChange, caption, mobileTitle, className,
}: TableProps<T>) {
  const sel = selected ?? new Set<string>();
  const allKeys = rows.map(rowKey);
  const allSelected = allKeys.length > 0 && allKeys.every((k) => sel.has(k));
  const toggle = (k: string) => {
    const next = new Set(sel);
    if (next.has(k)) next.delete(k);
    else next.add(k);
    onSelectedChange?.(next);
  };
  const toggleAll = () => onSelectedChange?.(allSelected ? new Set() : new Set(allKeys));

  const showEmpty = !loading && rows.length === 0;

  return (
    <div className={className}>
      {/* Desktop / tablet: a real table with a sticky header. */}
      <div className="hidden overflow-x-auto md:block">
        <table className="w-full border-collapse text-left">
          {caption && <caption className="sr-only">{caption}</caption>}
          <thead className="sticky top-0 z-[1] bg-surface-2">
            <tr>
              {selectable && (
                <th scope="col" className="w-10 px-4 py-2.5">
                  <input type="checkbox" aria-label="Select all rows" checked={allSelected} onChange={toggleAll}
                    className="h-4 w-4 accent-[var(--primary-solid)]" />
                </th>
              )}
              {columns.map((c) => {
                const active = sort?.key === c.key;
                return (
                  <th key={c.key} scope="col" aria-sort={active ? (sort?.dir === 'asc' ? 'ascending' : 'descending') : undefined}
                    className={cn('whitespace-nowrap px-4 py-2.5 text-overline font-semibold uppercase text-fg-subtle', c.numeric && 'text-right', c.className)}>
                    {c.sortable && onSortChange ? (
                      <button type="button" className="inline-flex items-center gap-1 uppercase hover:text-fg"
                        onClick={() => onSortChange({ key: c.key, dir: active && sort?.dir === 'asc' ? 'desc' : 'asc' })}>
                        {c.header}
                        {active ? (sort?.dir === 'asc' ? <ChevronUp size={12} /> : <ChevronDown size={12} />) : <ChevronDown size={12} className="opacity-30" />}
                      </button>
                    ) : c.header}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {loading && Array.from({ length: skeletonRows }).map((_, i) => (
              <tr key={`sk-${i}`} className="border-t border-border">
                {selectable && <td className="px-4 py-3"><Skeleton className="h-4 w-4" /></td>}
                {columns.map((c) => (
                  <td key={c.key} className="px-4 py-3"><Skeleton className={cn('h-4', c.numeric ? 'ml-auto w-16' : 'w-3/4')} /></td>
                ))}
              </tr>
            ))}
            {!loading && rows.map((row) => {
              const k = rowKey(row);
              return (
                <tr key={k} onClick={onRowClick ? () => onRowClick(row) : undefined}
                  className={cn('border-t border-border transition-colors duration-150 hover:bg-surface-2', onRowClick && 'cursor-pointer',
                    sel.has(k) && 'bg-primary-soft hover:bg-primary-soft')}>
                  {selectable && (
                    <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}>
                      <input type="checkbox" aria-label={`Select ${k}`} checked={sel.has(k)} onChange={() => toggle(k)}
                        className="h-4 w-4 accent-[var(--primary-solid)]" />
                    </td>
                  )}
                  {columns.map((c) => (
                    <td key={c.key} className={cn('px-4 py-3 text-body text-fg', c.numeric && 'whitespace-nowrap text-right tabular', c.className)}>{c.render(row)}</td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Mobile: stacked cards (docs/02 §10). */}
      <ul className="divide-y divide-border md:hidden">
        {loading && Array.from({ length: Math.min(skeletonRows, 4) }).map((_, i) => (
          <li key={`msk-${i}`} className="space-y-2 p-4"><Skeleton className="h-4 w-1/2" /><Skeleton className="h-3 w-3/4" /></li>
        ))}
        {!loading && rows.map((row) => {
          const k = rowKey(row);
          const Body = (
            <>
              {mobileTitle && <div className="mb-2 font-semibold">{mobileTitle(row)}</div>}
              <dl className="grid grid-cols-2 gap-x-4 gap-y-1.5">
                {columns.filter((c) => !c.hideOnMobile).map((c) => (
                  <div key={c.key} className="min-w-0">
                    <dt className="text-caption text-fg-subtle">{c.header}</dt>
                    <dd className={cn('truncate text-small text-fg', c.numeric && 'tabular')}>{c.render(row)}</dd>
                  </div>
                ))}
              </dl>
            </>
          );
          // Not a <button>: cells may hold their own buttons (copy reference), and buttons cannot nest.
          return (
            <li key={k}>
              <div className={cn('p-4', onRowClick && 'cursor-pointer hover:bg-surface-2')} onClick={onRowClick ? () => onRowClick(row) : undefined}>
                {Body}
                {onRowClick && (
                  <Button size="sm" variant="outline" className="mt-3" onClick={(e) => { e.stopPropagation(); onRowClick(row); }}>Open</Button>
                )}
              </div>
            </li>
          );
        })}
      </ul>

      {showEmpty && <div className="p-6">{empty ?? <p className="text-center text-fg-subtle">Nothing to show yet.</p>}</div>}
    </div>
  );
}

import { useEffect, useState } from 'react';
import { Check, Search, UserPlus } from 'lucide-react';
import { Badge, Button, Card, EmptyState, Field, Skeleton } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import type { CustomerSummary } from '@/lib/caseTypes';
import { cn } from '@/lib/cn';
import { useApi } from '@/lib/useApi';
import { toast } from '@/store/toast';

const msg = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

/** Pick who a new submission is for: search the broker's customers, or add a new one. */
export function CustomerPicker({ selected, onSelect }: { selected: CustomerSummary | null; onSelect: (c: CustomerSummary) => void }) {
  const [q, setQ] = useState('');
  const [dq, setDq] = useState('');
  const [adding, setAdding] = useState(false);
  useEffect(() => {
    const id = window.setTimeout(() => setDq(q.trim()), 250);
    return () => window.clearTimeout(id);
  }, [q]);
  const list = useApi<CustomerSummary[]>(`/customers?q=${encodeURIComponent(dq)}&limit=8`);

  return (
    <Card data-enter title="Who is it for?" subtitle="Search existing customers by name, PIN, ID or phone"
      actions={<Button size="sm" variant="outline" leftIcon={<UserPlus size={15} />} onClick={() => setAdding((a) => !a)}>{adding ? 'Cancel' : 'New customer'}</Button>}>
      {adding ? (
        <NewCustomerForm onCreated={(c) => { onSelect(c); setAdding(false); void list.refetch(); }} />
      ) : (
        <>
          <Field label="Search customers" value={q} onChange={(e) => setQ(e.target.value)} leftIcon={<Search size={16} />} placeholder="e.g. Ameya, A003491291Z, 0711…" />
          <div className="mt-3" role="radiogroup" aria-label="Customers" aria-busy={list.loading}>
            {list.loading && !list.data && [0, 1, 2].map((i) => <Skeleton key={i} className="mb-2 h-14" />)}
            {list.error && <p role="alert" className="text-small text-danger">{list.error} <button type="button" className="font-semibold underline" onClick={() => void list.refetch()}>Retry</button></p>}
            {list.data?.length === 0 && <EmptyState title="No customer matches" body="Check the spelling, or add them as a new customer." className="py-6" />}
            <ul className="space-y-2">
              {list.data?.map((c) => {
                const on = selected?.id === c.id;
                return (
                  <li key={c.id}>
                    <button type="button" role="radio" aria-checked={on} onClick={() => onSelect(c)}
                      className={cn('flex w-full items-center gap-3 rounded-input border p-3 text-left transition-colors duration-150', on ? 'border-primary bg-primary-soft' : 'border-border hover:bg-surface-2')}>
                      <span className={cn('grid h-5 w-5 shrink-0 place-items-center rounded-full border-2', on ? 'border-primary bg-primary text-primary-fg' : 'border-border-strong')}>
                        {on && <Check size={12} strokeWidth={3} aria-hidden="true" />}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium text-fg">{c.fullName}</span>
                        <span className="block truncate text-caption text-fg-subtle">{[c.kraPin, c.phone, c.town].filter(Boolean).join(' · ') || 'No details on file'}</span>
                      </span>
                      <Badge tone={c.type === 'company' ? 'info' : 'neutral'}>{c.type === 'company' ? 'Company' : 'Individual'}</Badge>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        </>
      )}
    </Card>
  );
}

function NewCustomerForm({ onCreated }: { onCreated: (c: CustomerSummary) => void }) {
  const [f, setF] = useState({ fullName: '', type: 'individual', kraPin: '', nationalId: '', phone: '', email: '', town: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((x) => ({ ...x, [k]: e.target.value }));
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      onCreated(await api.post<CustomerSummary>('/customers', f));
      toast.success('Customer added', f.fullName);
    } catch (e) {
      setError(msg(e, 'Could not add the customer. Please try again.'));
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={(e) => { e.preventDefault(); void submit(); }} className="grid gap-3 sm:grid-cols-2" noValidate>
      <Field className="sm:col-span-2" label="Full name" value={f.fullName} onChange={set('fullName')} autoComplete="off" />
      <div className="sm:col-span-2">
        <span className="mb-1.5 block text-small font-medium text-fg">Customer type</span>
        <div className="flex gap-2" role="radiogroup" aria-label="Customer type">
          {(['individual', 'company'] as const).map((t) => (
            <button key={t} type="button" role="radio" aria-checked={f.type === t} onClick={() => setF((x) => ({ ...x, type: t }))}
              className={cn('h-10 rounded-input border px-4 text-small font-medium', f.type === t ? 'border-primary bg-primary-soft text-fg' : 'border-border text-fg-muted hover:bg-surface-2')}>
              {t === 'individual' ? 'Individual' : 'Company'}
            </button>
          ))}
        </div>
      </div>
      <Field label="KRA PIN" value={f.kraPin} onChange={set('kraPin')} placeholder="A003491291Z" />
      <Field label="National ID" value={f.nationalId} onChange={set('nationalId')} inputMode="numeric" />
      <Field label="Phone" value={f.phone} onChange={set('phone')} inputMode="tel" />
      <Field label="Email" value={f.email} onChange={set('email')} type="email" />
      <Field label="Town" value={f.town} onChange={set('town')} />
      {error && <p role="alert" className="rounded-input border border-danger bg-danger-soft px-3 py-2 text-small text-danger sm:col-span-2">{error}</p>}
      <div className="sm:col-span-2"><Button type="submit" loading={busy} disabled={f.fullName.trim().length < 3}>Add customer</Button></div>
    </form>
  );
}

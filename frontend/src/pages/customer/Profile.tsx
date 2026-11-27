import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Car, Eye, EyeOff, Mail, MessageSquare, Monitor, Moon, Phone, Sun } from 'lucide-react';
import { Avatar, Button, Card, Field, Modal, Skeleton, Switch } from '@/components/ui';
import { api, ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';
import { formatDate } from '@/lib/format';
import { useEntrance } from '@/lib/hooks';
import type { Channel, Profile } from '@/lib/meTypes';
import { useApi } from '@/lib/useApi';
import { useTheme, type ThemePref } from '@/theme/ThemeProvider';
import { toast } from '@/store/toast';
import { PageHeader } from '../common/PageHeader';

const CHANNELS: { id: Channel; label: string }[] = [{ id: 'in_app', label: 'In the app' }, { id: 'email', label: 'Email' }, { id: 'sms', label: 'SMS' }];

/** Profile (docs/06 §10): your details (PIN and ID masked, with a reveal), vehicles, how we contact you, the theme, and your broker.
 *  Changing the email or phone sends a one-time code to the new address first. */
export default function CustomerProfile() {
  const ref = useEntrance<HTMLDivElement>();
  const res = useApi<Profile>('/me/profile');
  const { pref, setPref } = useTheme();
  const [shown, setShown] = useState<Record<string, string>>({});
  const [prefs, setPrefs] = useState<Profile['preferences'] | null>(null);
  const [saving, setSaving] = useState(false);
  const [changing, setChanging] = useState<'email' | 'phone' | null>(null);
  const p = res.data;
  useEffect(() => { if (p) setPrefs(p.preferences); }, [p]);

  const reveal = async (field: 'kraPin' | 'nationalId') => {
    if (shown[field]) { setShown((s) => ({ ...s, [field]: '' })); return; }
    try {
      const r = await api.post<{ value: string }>('/me/profile/reveal', { field });
      setShown((s) => ({ ...s, [field]: r.value }));
    } catch (e) {
      toast.error('Not shown', e instanceof ApiError ? e.message : 'Please try again.');
    }
  };
  const savePrefs = async (next: Profile['preferences']) => {
    setPrefs(next);
    setSaving(true);
    try {
      await api.put('/me/preferences', { preferences: next });
    } catch (e) {
      toast.error('Not saved', e instanceof ApiError ? e.message : 'Please try again.');
      void res.refetch();
    } finally {
      setSaving(false);
    }
  };

  if (res.error && !p) return <Card className="mx-auto max-w-lg"><p role="alert" className="text-small text-danger">We couldn't load your profile. {res.error} <button type="button" className="font-semibold underline" onClick={() => void res.refetch()}>Try again</button></p></Card>;
  if (!p || !prefs) return <div className="mx-auto max-w-3xl space-y-4"><Skeleton className="h-10 w-60" /><Skeleton className="h-48" /><Skeleton className="h-48" /></div>;
  const row = (label: string, value: React.ReactNode, action?: React.ReactNode) => (
    <div className="flex flex-wrap items-center justify-between gap-2 py-2.5"><dt className="text-small text-fg-muted">{label}</dt>
      <dd className="flex items-center gap-2 text-small font-medium text-fg">{value}{action}</dd></div>
  );

  return (
    <div ref={ref} className="mx-auto max-w-3xl space-y-5">
      <PageHeader title="Profile" subtitle="Your details, how we contact you, and your broker" />

      <Card data-enter title={p.fullName} subtitle={p.occupation ?? undefined}>
        <dl className="divide-y divide-border">
          {row('Date of birth', formatDate(p.dateOfBirth))}
          {row('KRA PIN', <span className="font-mono">{shown.kraPin || p.kraPinMasked}</span>,
            <Button size="sm" variant="ghost" leftIcon={shown.kraPin ? <EyeOff size={14} /> : <Eye size={14} />} onClick={() => void reveal('kraPin')}>{shown.kraPin ? 'Hide' : 'Show'}</Button>)}
          {row('National ID', <span className="font-mono">{shown.nationalId || p.nationalIdMasked}</span>,
            <Button size="sm" variant="ghost" leftIcon={shown.nationalId ? <EyeOff size={14} /> : <Eye size={14} />} onClick={() => void reveal('nationalId')}>{shown.nationalId ? 'Hide' : 'Show'}</Button>)}
          {row('Email', p.email, <Button size="sm" variant="ghost" onClick={() => setChanging('email')}>Change</Button>)}
          {row('Phone', p.phone, <Button size="sm" variant="ghost" onClick={() => setChanging('phone')}>Change</Button>)}
          {row('Postal address', p.postalAddress || '—')}
          {row('Physical address', p.physicalAddress || '—')}
        </dl>
        <p className="mt-2 text-caption text-fg-subtle">Showing your PIN or ID is recorded, for your security.</p>
      </Card>

      {p.vehicles.length > 0 && (
        <Card data-enter title="Your vehicles">
          <ul className="divide-y divide-border">
            {p.vehicles.map((v) => (
              <li key={v.registrationNo} className="flex items-center gap-3 py-2.5">
                <span className="grid h-9 w-9 place-items-center rounded-full bg-surface-2 text-fg-muted"><Car size={16} aria-hidden="true" /></span>
                <span className="min-w-0 flex-1"><span className="block text-small font-semibold text-fg">{v.registrationNo}</span>
                  <span className="block text-caption text-fg-subtle">{[v.make, v.model, v.year].filter(Boolean).join(' ')}</span></span>
                <Link to={`/customer/policies?id=${encodeURIComponent(v.policyId)}`} className="text-small font-medium text-primary-text hover:underline">Policy</Link>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card data-enter title="How we contact you" subtitle={saving ? 'Saving…' : 'Choose, for each kind of message, where it reaches you.'}>
        <ul className="divide-y divide-border">
          {Object.entries(p.categories).map(([cat, label]) => (
            <li key={cat} className="flex flex-col gap-1 py-2.5 sm:flex-row sm:items-center sm:justify-between">
              <span className="text-small font-medium text-fg">{label}</span>
              <span className="flex flex-wrap gap-x-4">
                {CHANNELS.map((c) => (
                  <span key={c.id} className="inline-flex items-center gap-2 text-caption text-fg-muted">
                    <Switch checked={!!prefs[cat]?.[c.id]} label={`${label} by ${c.label}`} hideLabel
                      onChange={(on) => void savePrefs({ ...prefs, [cat]: { ...prefs[cat], [c.id]: on } as Record<Channel, boolean> })} />
                    <span aria-hidden="true">{c.label}</span>
                  </span>
                ))}
              </span>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-caption text-fg-subtle">Anything that needs you to act still shows in the app, whatever you choose.</p>
      </Card>

      <Card data-enter title="Theme">
        <div role="radiogroup" aria-label="Theme" className="grid grid-cols-3 gap-2">
          {([['light', 'Light', Sun], ['dark', 'Dark', Moon], ['system', 'Match device', Monitor]] as const).map(([id, label, Icon]) => (
            <button key={id} type="button" role="radio" aria-checked={pref === id} onClick={() => setPref(id as ThemePref)}
              className={cn('flex min-h-[44px] flex-col items-center gap-1 rounded-card border-2 p-3 text-small transition-colors', pref === id ? 'border-primary bg-primary-soft text-fg' : 'border-border text-fg-muted hover:border-border-strong')}>
              <Icon size={18} aria-hidden="true" />{label}</button>
          ))}
        </div>
      </Card>

      <Card data-enter title="Your broker">
        <div className="flex flex-wrap items-start gap-4">
          <Avatar initials="SB" size={48} />
          <div className="min-w-[200px] flex-1">
            <p className="font-semibold text-fg">{p.broker.name}</p>
            <p className="text-small text-fg-subtle">IRA licence {p.broker.licence}</p>
            <p className="mt-1 flex flex-wrap gap-x-4 text-small text-fg-muted">
              {p.broker.phone && <a href={`tel:${p.broker.phone.replace(/\s/g, '')}`} className="inline-flex items-center gap-1 hover:text-fg"><Phone size={14} aria-hidden="true" />{p.broker.phone}</a>}
              {p.broker.email && <a href={`mailto:${p.broker.email}`} className="inline-flex items-center gap-1 hover:text-fg"><Mail size={14} aria-hidden="true" />{p.broker.email}</a>}
            </p>
          </div>
          <Link to="/customer/messages" className="w-full sm:w-auto"><Button variant="outline" fullWidth leftIcon={<MessageSquare size={16} />}>Message your broker</Button></Link>
        </div>
      </Card>

      <ChangeContact field={changing} current={changing === 'email' ? p.email : p.phone} onClose={() => setChanging(null)} onDone={() => { setChanging(null); void res.refetch(); }} />
    </div>
  );
}

function ChangeContact({ field, current, onClose, onDone }: { field: 'email' | 'phone' | null; current: string | null; onClose: () => void; onDone: () => void }) {
  const [value, setValue] = useState('');
  const [code, setCode] = useState('');
  const [sent, setSent] = useState<{ sentTo: string; demoCode: string | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { setValue(''); setCode(''); setSent(null); setErr(null); }, [field]);
  const label = field === 'email' ? 'email address' : 'phone number';
  const send = async () => {
    setBusy(true);
    setErr(null);
    try {
      setSent(await api.post<{ sentTo: string; demoCode: string | null }>('/me/contact/otp', { field, value }));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'The code could not be sent. Please try again.');
    } finally {
      setBusy(false);
    }
  };
  const verify = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api.post('/me/contact/verify', { field, code });
      toast.success(`Your ${label} is updated`);
      onDone();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'That did not work. Please try again.');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={field !== null} onClose={() => !busy && onClose()} dismissible={!busy} size="sm" title={`Change your ${label}`}
      description={sent ? `We sent a 6-digit code to ${sent.sentTo}.` : `Now: ${current ?? '—'}. We send a code to the new ${label} to check it is yours.`}
      footer={<><Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button>
        {sent ? <Button loading={busy} disabled={code.trim().length !== 6} onClick={() => void verify()}>Confirm</Button>
          : <Button loading={busy} disabled={value.trim().length < 5} onClick={() => void send()}>Send code</Button>}</>}>
      {!sent ? (
        <Field label={`New ${label}`} value={value} onChange={(e) => setValue(e.target.value)} type={field === 'email' ? 'email' : 'tel'}
          inputMode={field === 'email' ? 'email' : 'tel'} autoComplete={field === 'email' ? 'email' : 'tel'} placeholder={field === 'email' ? 'name@example.com' : '0711 234 567'} error={err} />
      ) : (
        <>
          <Field label="Code" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} inputMode="numeric" autoComplete="one-time-code" placeholder="6 digits" error={err} />
          {sent.demoCode && <p className="mt-2 rounded-input bg-surface-2 px-3 py-2 text-caption text-fg-muted">Demo: no message is really sent. The code is <span className="font-mono font-semibold text-fg">{sent.demoCode}</span> (it is also in the Outbox).</p>}
          <button type="button" className="mt-2 text-caption font-medium text-primary-text hover:underline" onClick={() => { setSent(null); setCode(''); }}>Use a different {label}</button>
        </>
      )}
    </Modal>
  );
}

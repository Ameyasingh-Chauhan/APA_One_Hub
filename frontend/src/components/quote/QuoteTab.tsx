import { useEffect, useRef, useState } from 'react';
import { Info, Sparkles } from 'lucide-react';
import { Card, Spinner } from '@/components/ui';
import { api } from '@/lib/api';
import type { CaseDetailData } from '@/lib/caseTypes';
import { formatDate } from '@/lib/format';
import type { Quote, QuoteOption } from '@/lib/quoteTypes';
import { QuoteOptions } from './QuoteOptions';
import { RationaleDrawer } from './RationaleDrawer';

/** The insurer's final quote, as the broker sees it: every option, the working behind every price, and the plain-language wording the
 *  customer will read. The wording is written the first time the quote is opened, so it is ready before it is sent. */
export function QuoteTab({ data, onChanged }: { data: CaseDetailData; onChanged: () => void }) {
  const [why, setWhy] = useState<QuoteOption | null>(null);
  const [writing, setWriting] = useState(false);
  const asked = useRef<string | null>(null);
  const quote: Quote | null = [...data.quotes].reverse().find((q) => q.status !== 'superseded') ?? null;
  const product = data.case.product;

  useEffect(() => {
    if (!quote || quote.explanation || asked.current === quote.id || quote.status === 'pending_checker') return;
    asked.current = quote.id;
    setWriting(true);
    api.post(`/quotes/${quote.id}/explain`).then(() => onChanged()).catch(() => undefined).finally(() => setWriting(false));
  }, [quote, onChanged]);

  if (!quote) {
    return <Card><p className="flex items-center gap-2 text-small text-fg-muted"><Info size={16} aria-hidden="true" />There is no quote yet. The underwriter prices the risk when they accept it, and the quote appears here.</p></Card>;
  }
  const labels: Record<string, string> = { pending_checker: 'Waiting for the insurer\'s checker', issued: 'Ready for you to review and send', sent_to_customer: 'Sent to the customer, waiting for their decision',
    customer_approved: 'Accepted by the customer', customer_declined: 'Declined by the customer', expired: 'Expired' };
  const label = labels[quote.status] ?? quote.status;
  return (
    <div className="space-y-4">
      <Card title={`Quote ${quote.id}`} subtitle={`${label} · valid until ${formatDate(quote.validUntil)} · rule book ${quote.ruleBookVersion ?? '—'}`}>
        <p className="mb-3 flex items-start gap-2 text-small text-fg-muted"><Sparkles size={15} className="mt-0.5 shrink-0 text-primary" aria-hidden="true" />
          This is the insurer's price, set by its underwriter. You cannot change it here: you can send it as it is, or ask for a re-quote.</p>
        {quote.customerDecision?.comment && quote.status === 'customer_declined' && <p className="mb-3 rounded-input border border-warn bg-warn-soft px-3 py-2 text-small text-fg">The customer said: “{quote.customerDecision.comment}”</p>}
        <QuoteOptions quote={quote} product={product} words={quote.explanation} onWhy={setWhy} internal />
        {writing && <p className="mt-3 flex items-center gap-2 text-small text-fg-muted"><Spinner size={14} />Writing the plain-language version the customer will read…</p>}
        {quote.explanation && (
          <div className="mt-4 rounded-input border border-border bg-surface-2 p-3 text-small text-fg-muted">
            <p className="font-semibold text-fg">What the customer will read {quote.explanation.source === 'fallback' ? '(written without AI)' : '(AI-written, checked against the rule book)'}</p>
            <p className="mt-1">{quote.explanation.comparison}</p><p className="mt-1">{quote.explanation.statutoryNote}</p><p className="mt-1">{quote.explanation.nextStep}</p>
          </div>
        )}
      </Card>
      <RationaleDrawer quoteId={quote.id} option={why} product={product} onClose={() => setWhy(null)} />
    </div>
  );
}

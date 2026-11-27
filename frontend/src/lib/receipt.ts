import { api } from './api';

/** Download a protected PDF (receipt, document) through the API client, so the token never goes in a URL. */
export async function downloadPdf(path: string, filename: string): Promise<void> {
  const blob = await api.blob(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 4000);
}

export const downloadReceipt = (paymentId: string, receiptNo: string | null) =>
  downloadPdf(`/payments/${encodeURIComponent(paymentId)}/receipt`, `${receiptNo ?? paymentId}.pdf`);

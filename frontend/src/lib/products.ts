import { Car, HeartPulse, ShieldCheck, type LucideIcon } from 'lucide-react';
import type { ProductId } from './caseTypes';

export interface ProductMeta {
  id: ProductId;
  label: string;
  Icon: LucideIcon;
  /** What the insured subject is called in this product. */
  subject: string;
  blurb: string;
  /** Tailwind classes for the product's accent (token-based, so dark mode follows). */
  tint: string;
  ring: string;
}

export const PRODUCT_META: Record<ProductId, ProductMeta> = {
  MOTOR_PRIVATE: {
    id: 'MOTOR_PRIVATE', label: 'Motor', Icon: Car, subject: 'Vehicle',
    blurb: 'Two wheelers, cars and commercial vehicles: comprehensive, third party fire and theft, or third party only.',
    tint: 'bg-primary-soft text-primary-text', ring: 'border-primary',
  },
  LIFE: {
    id: 'LIFE', label: 'Life', Icon: HeartPulse, subject: 'Life assured',
    blurb: 'Term, whole life, endowment, education and funeral plans.',
    tint: 'bg-info-soft text-info', ring: 'border-info',
  },
};

export const PRODUCT_ORDER: ProductId[] = ['MOTOR_PRIVATE', 'LIFE'];

export const productLabel = (p: string | null | undefined): string => PRODUCT_META[(p as ProductId) ?? 'MOTOR_PRIVATE']?.label ?? 'Insurance';
export const ProductFallbackIcon = ShieldCheck;

import { create } from 'zustand';

export type ToastTone = 'success' | 'error' | 'info' | 'warning';

export interface ToastItem {
  id: string;
  tone: ToastTone;
  title: string;
  body?: string;
  action?: { label: string; onClick: () => void };
}

interface ToastState {
  items: ToastItem[];
  push: (t: Omit<ToastItem, 'id'>) => string;
  dismiss: (id: string) => void;
}

const MAX = 3;
const AUTO_MS = 5000;

export const useToasts = create<ToastState>((set, get) => ({
  items: [],
  push: (t) => {
    const id = crypto.randomUUID();
    // Max three on screen: the oldest makes way.
    set({ items: [...get().items, { ...t, id }].slice(-MAX) });
    // Errors stay until dismissed (docs/02 §4).
    if (t.tone !== 'error') window.setTimeout(() => get().dismiss(id), AUTO_MS);
    return id;
  },
  dismiss: (id) => set({ items: get().items.filter((x) => x.id !== id) }),
}));

export const toast = {
  success: (title: string, body?: string) => useToasts.getState().push({ tone: 'success', title, body }),
  info: (title: string, body?: string) => useToasts.getState().push({ tone: 'info', title, body }),
  warning: (title: string, body?: string) => useToasts.getState().push({ tone: 'warning', title, body }),
  error: (title: string, body?: string, action?: ToastItem['action']) =>
    useToasts.getState().push({ tone: 'error', title, body, action }),
};

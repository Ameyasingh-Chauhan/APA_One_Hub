import { create } from 'zustand';
import { api } from '@/lib/api';
import type { ShellCounts } from '@/lib/types';

const COLLAPSE_KEY = 'apa.menuCollapsed';

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSE_KEY) === '1';
  } catch {
    return false;
  }
}

interface UiState {
  menuCollapsed: boolean;
  mobileMenuOpen: boolean;
  paletteOpen: boolean;
  counts: ShellCounts | null;
  toggleCollapsed: () => void;
  setMobileMenu: (open: boolean) => void;
  setPalette: (open: boolean) => void;
  refreshCounts: () => Promise<void>;
}

export const useUi = create<UiState>((set, get) => ({
  menuCollapsed: readCollapsed(),
  mobileMenuOpen: false,
  paletteOpen: false,
  counts: null,
  toggleCollapsed: () => {
    const next = !get().menuCollapsed;
    try {
      localStorage.setItem(COLLAPSE_KEY, next ? '1' : '0');
    } catch {
      /* ignore */
    }
    set({ menuCollapsed: next });
  },
  setMobileMenu: (open) => set({ mobileMenuOpen: open }),
  setPalette: (open) => set({ paletteOpen: open }),
  refreshCounts: async () => {
    try {
      set({ counts: await api.get<ShellCounts>('/shell/counts') });
    } catch {
      /* counts are decorative; the menu still works without them */
    }
  },
}));

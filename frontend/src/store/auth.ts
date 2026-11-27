import { create } from 'zustand';
import { api, ApiError, setActingAsProvider, setUnauthorizedHandler, tokenStore } from '@/lib/api';
import type { LoginResult, Persona, User } from '@/lib/types';

/** The persona the app is currently showing. Only the system admin can change it. */
export type WorkContext = Persona;
const CONTEXT_KEY = 'apa.context';
const PERSONAS: Persona[] = ['admin', 'broker', 'underwriter', 'customer'];

function readContext(): WorkContext {
  try {
    const v = localStorage.getItem(CONTEXT_KEY);
    return PERSONAS.includes(v as Persona) ? (v as Persona) : 'admin';
  } catch {
    return 'admin';
  }
}

function writeContext(c: WorkContext): void {
  try {
    localStorage.setItem(CONTEXT_KEY, c);
  } catch {
    /* non-persistent in private mode */
  }
}

/** Broker, underwriter and customer are fixed to their own role; the admin follows the context switch. */
export function personaOf(user: User | null, context: WorkContext): Persona {
  if (!user) return 'customer';
  return user.primaryRole === 'admin' ? context : user.primaryRole;
}

interface AuthState {
  user: User | null;
  status: 'idle' | 'restoring' | 'ready';
  /** Admin only: which persona the admin is acting as. Ignored for everyone else. */
  context: WorkContext;
  /** true only when the server rejected our token mid-session (not on a normal sign-out). */
  sessionExpired: boolean;
  restore: () => Promise<void>;
  login: (username: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  setContext: (c: WorkContext) => void;
  /** Called by the API layer when a request comes back 401. */
  expire: () => void;
}

export const useAuth = create<AuthState>((set, get) => ({
  user: null,
  status: 'idle',
  context: readContext(),
  sessionExpired: false,

  restore: async () => {
    if (get().status === 'restoring') return;
    if (!tokenStore.get()) {
      set({ status: 'ready', user: null });
      return;
    }
    set({ status: 'restoring' });
    try {
      const user = await api.get<User>('/auth/me');
      set({ user, status: 'ready' });
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) tokenStore.set(null);
      set({ user: null, status: 'ready' });
    }
  },

  login: async (username, password) => {
    const res = await api.post<LoginResult>('/auth/login', { username, password });
    tokenStore.set(res.token);
    // The admin always starts on the Admin console; everyone else is fixed to their own role.
    const context: WorkContext = res.user.primaryRole === 'admin' ? 'admin' : res.user.primaryRole;
    writeContext(context);
    set({ user: res.user, status: 'ready', context, sessionExpired: false });
    return res.user;
  },

  logout: async () => {
    try {
      await api.post('/auth/logout');
    } catch {
      /* already signed out server-side — clear locally regardless */
    }
    tokenStore.set(null);
    set({ user: null });
  },

  setContext: (c) => {
    writeContext(c);
    set({ context: c });
  },

  expire: () => {
    if (!get().user) return;
    tokenStore.set(null);
    set({ user: null, sessionExpired: true });
  },
}));

setUnauthorizedHandler(() => useAuth.getState().expire());
setActingAsProvider(() => {
  const { user, context } = useAuth.getState();
  return user?.primaryRole === 'admin' ? context : null;
});

/** The persona of the current session (for components). */
export const usePersona = (): Persona => useAuth((s) => personaOf(s.user, s.context));

export const HOME: Record<Persona, string> = {
  admin: '/admin',
  broker: '/broker',
  underwriter: '/underwriter',
  customer: '/customer',
};

export const homePathFor = (u: User | null, ctx?: WorkContext): string =>
  HOME[personaOf(u, ctx ?? useAuth.getState().context)];

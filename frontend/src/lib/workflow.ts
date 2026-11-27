/** `useWorkflowRun(requestId)` — the UI renders from server events, never from a timer (docs/01 §3).
 *
 *  Subscribes to `GET /api/stream/workflow/{id}` (SSE). The server replays everything already recorded
 *  first, so a late subscriber still sees the whole run; every event carries a `seq` and duplicates are
 *  ignored. On a dropped connection it reconnects once, then falls back to polling the run record. */
import { useEffect, useReducer, useRef } from 'react';
import { api, tokenStore } from './api';
import type { StepDef } from './caseTypes';

export type StepStatus = 'pending' | 'running' | 'done' | 'failed';
export type SystemState = 'calling' | 'done' | 'error';

export interface RunStep extends StepDef {
  status: StepStatus;
  progress: number;
  detail?: string | null;
  durationMs?: number | null;
  warning?: string | null;
}

export interface RunItem {
  id: string;
  status: string;
  data: Record<string, unknown>;
}

export interface RunLog {
  at: string;
  level: string;
  message: string;
}

export interface RunError {
  code: string;
  message: string;
  recoverable: boolean;
  stepId: string | null;
}

export interface RunState {
  requestId: string | null;
  steps: RunStep[];
  items: Record<string, RunItem>;
  itemOrder: string[];
  logs: RunLog[];
  systems: Record<string, SystemState>;
  status: 'idle' | 'connecting' | 'running' | 'completed' | 'failed';
  result: Record<string, unknown> | null;
  error: RunError | null;
  transport: 'sse' | 'polling' | 'none';
  startedAt: number | null;
  finishedAt: number | null;
}

interface RunEvent {
  seq?: number;
  type: 'step' | 'system' | 'log' | 'item' | 'complete' | 'error';
  stepId?: string;
  status?: string;
  progress?: number;
  label?: string;
  detail?: string | null;
  durationMs?: number | null;
  warning?: string | null;
  system?: string;
  state?: SystemState;
  level?: string;
  message?: string;
  at?: string;
  itemId?: string;
  data?: Record<string, unknown>;
  result?: Record<string, unknown>;
  code?: string;
  recoverable?: boolean;
}

type Action =
  | { type: 'reset'; requestId: string | null; steps: StepDef[] }
  | { type: 'event'; event: RunEvent }
  | { type: 'record'; record: RunRecord }
  | { type: 'transport'; transport: RunState['transport'] };

interface RunRecord {
  status: string;
  steps: (StepDef & { status: StepStatus; detail?: string | null; durationMs?: number | null; warning?: string | null })[];
  logs: RunLog[];
  systemsTouched: string[];
  result: Record<string, unknown> | null;
  error: RunError | null;
}

const empty = (requestId: string | null, steps: StepDef[]): RunState => ({
  requestId,
  steps: steps.map((s) => ({ ...s, status: 'pending', progress: 0 })),
  items: {},
  itemOrder: [],
  logs: [],
  systems: {},
  status: requestId ? 'connecting' : 'idle',
  result: null,
  error: null,
  transport: 'none',
  startedAt: requestId ? Date.now() : null,
  finishedAt: null,
});

function reduce(state: RunState, a: Action): RunState {
  if (a.type === 'reset') return empty(a.requestId, a.steps);
  if (a.type === 'transport') return { ...state, transport: a.transport };
  if (a.type === 'record') {
    const r = a.record;
    const terminal = r.status === 'completed' || r.status === 'failed' || r.status === 'cancelled';
    return {
      ...state,
      steps: r.steps.map((s) => ({ ...s, progress: s.status === 'done' ? 1 : 0 })),
      logs: r.logs,
      systems: Object.fromEntries(r.systemsTouched.map((s) => [s, state.systems[s] ?? 'done'])),
      status: r.status === 'completed' ? 'completed' : terminal ? 'failed' : 'running',
      result: r.result,
      error: r.error,
      finishedAt: terminal ? (state.finishedAt ?? Date.now()) : null,
    };
  }
  const e = a.event;
  switch (e.type) {
    case 'step': {
      const steps = state.steps.map((s) =>
        s.id !== e.stepId
          ? s
          : { ...s, status: (e.status as StepStatus) ?? s.status, progress: e.progress ?? s.progress,
              label: e.label ?? s.label, detail: e.detail ?? s.detail, durationMs: e.durationMs ?? s.durationMs,
              warning: e.warning ?? s.warning });
      return { ...state, steps, status: state.status === 'connecting' ? 'running' : state.status };
    }
    case 'system':
      return { ...state, systems: { ...state.systems, [e.system as string]: e.state as SystemState } };
    case 'log':
      return { ...state, logs: [...state.logs, { at: e.at ?? '', level: e.level ?? 'info', message: e.message ?? '' }] };
    case 'item': {
      const id = e.itemId as string;
      const prev = state.items[id];
      return {
        ...state,
        items: { ...state.items, [id]: { id, status: e.status as string, data: { ...(prev?.data ?? {}), ...(e.data ?? {}) } } },
        itemOrder: prev ? state.itemOrder : [...state.itemOrder, id],
      };
    }
    case 'complete':
      return { ...state, status: 'completed', result: e.result ?? {}, finishedAt: Date.now(),
               steps: state.steps.map((s) => (s.status === 'running' ? { ...s, status: 'done', progress: 1 } : s)) };
    case 'error':
      return { ...state, status: 'failed', finishedAt: Date.now(),
               error: { code: e.code ?? 'FAILED', message: e.message ?? 'The run failed.', recoverable: e.recoverable ?? true, stepId: e.stepId ?? null },
               steps: state.steps.map((s) => (s.id === e.stepId && s.status !== 'done' ? { ...s, status: 'failed' } : s)) };
    default:
      return state;
  }
}

const POLL_MS = 1500;

export function useWorkflowRun(requestId: string | null, steps: StepDef[]): RunState {
  const [state, dispatch] = useReducer(reduce, undefined, () => empty(requestId, steps));
  const stepsRef = useRef(steps);
  stepsRef.current = steps;

  useEffect(() => {
    dispatch({ type: 'reset', requestId, steps: stepsRef.current });
    if (!requestId) return;

    let closed = false;
    let es: EventSource | null = null;
    let lastSeq = -1;
    let reconnects = 0;
    let terminal = false;
    let pollTimer: number | undefined;

    const poll = async () => {
      if (closed || terminal) return;
      try {
        const rec = await api.get<RunRecord>(`/workflows/runs/${requestId}`);
        dispatch({ type: 'record', record: rec });
        if (['completed', 'failed', 'cancelled'].includes(rec.status)) {
          terminal = true;
          return;
        }
      } catch {
        /* keep trying: the server may be restarting */
      }
      pollTimer = window.setTimeout(() => void poll(), POLL_MS);
    };

    const connect = () => {
      const token = tokenStore.get() ?? '';
      // EventSource cannot set headers, so the stream route alone accepts the token as a query parameter.
      es = new EventSource(`/api/stream/workflow/${requestId}?token=${encodeURIComponent(token)}`);
      dispatch({ type: 'transport', transport: 'sse' });
      es.onmessage = (m: MessageEvent<string>) => {
        let ev: RunEvent;
        try {
          ev = JSON.parse(m.data) as RunEvent;
        } catch {
          return;
        }
        if (typeof ev.seq === 'number') {
          if (ev.seq <= lastSeq) return;            // a replay after reconnecting: already applied
          lastSeq = ev.seq;
        }
        dispatch({ type: 'event', event: ev });
        if (ev.type === 'complete' || ev.type === 'error') {
          terminal = true;
          es?.close();
        }
      };
      es.onerror = () => {
        es?.close();
        if (closed || terminal) return;
        if (reconnects < 1) {
          reconnects += 1;
          window.setTimeout(() => !closed && !terminal && connect(), 800);
        } else {
          dispatch({ type: 'transport', transport: 'polling' });
          void poll();
        }
      };
    };

    connect();
    return () => {
      closed = true;
      es?.close();
      window.clearTimeout(pollTimer);
    };
  }, [requestId]);

  return state;
}

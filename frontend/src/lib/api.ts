/** The API client — the only place in the app that calls `fetch` (docs/01 §3).
 *  Unwraps `{ ok, data }`, throws a typed ApiError on `{ ok: false }`, attaches the
 *  bearer token and an X-Correlation-Id to every request. */

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly correlationId: string;

  constructor(code: string, message: string, status: number, correlationId: string) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.correlationId = correlationId;
  }
}

type Envelope<T> = { ok: true; data: T } | { ok: false; error: { code: string; message: string } };

const TOKEN_KEY = 'apa.token';

export const tokenStore = {
  get(): string | null {
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set(token: string | null): void {
    try {
      if (token) localStorage.setItem(TOKEN_KEY, token);
      else localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* storage unavailable (private mode) — the session simply won't persist */
    }
  },
};

export function newCorrelationId(): string {
  const hex = crypto.randomUUID().replace(/-/g, '');
  return `${hex.slice(0, 4)}-${hex.slice(4, 8)}-${hex.slice(8, 12)}`;
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

let actingAs: (() => string | null) | null = null;
/** Registered by the auth store: the system admin sends the persona it is acting as (X-Acting-As).
 *  The server ignores the header for everyone else. */
export function setActingAsProvider(fn: () => string | null): void {
  actingAs = fn;
}

let onUnauthorized: (() => void) | null = null;
/** Registered by the auth store, so a 401 anywhere signs the user out cleanly. */
export function setUnauthorizedHandler(fn: () => void): void {
  onUnauthorized = fn;
}

async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const correlationId = newCorrelationId();
  const headers: Record<string, string> = { 'X-Correlation-Id': correlationId };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  const persona = actingAs?.();
  if (persona) headers['X-Acting-As'] = persona;
  let payload: BodyInit | undefined;
  if (body instanceof FormData) payload = body;
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }

  let res: Response;
  try {
    res = await fetch(`/api${path}`, { method, headers, body: payload });
  } catch {
    throw new ApiError('NETWORK_ERROR', 'Cannot reach the ACMA One Hub server. Check that the backend is running, then retry.', 0, correlationId);
  }

  let json: Envelope<T> | null = null;
  try {
    json = (await res.json()) as Envelope<T>;
  } catch {
    throw new ApiError('BAD_RESPONSE', `The server returned an unexpected response (HTTP ${res.status}).`, res.status, correlationId);
  }
  if (!json.ok) {
    if (res.status === 401 && token && !path.startsWith('/auth/login')) onUnauthorized?.();
    throw new ApiError(json.error.code, json.error.message, res.status, correlationId);
  }
  return json.data;
}

/** Multipart upload with real progress (fetch cannot report upload progress, so this one call uses XHR).
 *  Still goes through this module, so the token, correlation id and 401 handling are identical. */
function upload<T>(path: string, form: FormData, onProgress?: (fraction: number) => void): Promise<T> {
  const correlationId = newCorrelationId();
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `/api${path}`);
    xhr.setRequestHeader('X-Correlation-Id', correlationId);
    const token = tokenStore.get();
    if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    const persona = actingAs?.();
    if (persona) xhr.setRequestHeader('X-Acting-As', persona);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total);
    };
    xhr.onerror = () =>
      reject(new ApiError('NETWORK_ERROR', 'The upload did not reach the server. Check your connection and try again.', 0, correlationId));
    xhr.onload = () => {
      let json: Envelope<T>;
      try {
        json = JSON.parse(xhr.responseText) as Envelope<T>;
      } catch {
        reject(new ApiError('BAD_RESPONSE', `The server returned an unexpected response (HTTP ${xhr.status}).`, xhr.status, correlationId));
        return;
      }
      if (!json.ok) {
        if (xhr.status === 401 && token) onUnauthorized?.();
        reject(new ApiError(json.error.code, json.error.message, xhr.status, correlationId));
        return;
      }
      onProgress?.(1);
      resolve(json.data);
    };
    xhr.send(form);
  });
}

/** Fetch a protected binary (document, thumbnail) with the bearer header, for use as an object URL.
 *  No token ever goes in a URL. */
async function blob(path: string): Promise<Blob> {
  const correlationId = newCorrelationId();
  const headers: Record<string, string> = { 'X-Correlation-Id': correlationId };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { headers });
  } catch {
    throw new ApiError('NETWORK_ERROR', 'Cannot reach the ACMA One Hub server.', 0, correlationId);
  }
  if (!res.ok) {
    let message = `Could not load the file (HTTP ${res.status}).`;
    try {
      const j = (await res.json()) as Envelope<unknown>;
      if (!j.ok) message = j.error.message;
    } catch {
      /* keep the generic message */
    }
    throw new ApiError('FILE_ERROR', message, res.status, correlationId);
  }
  return res.blob();
}

export const api = {
  upload,
  blob,
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  del: <T>(path: string) => request<T>('DELETE', path),
};

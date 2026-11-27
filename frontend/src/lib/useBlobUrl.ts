import { useEffect, useState } from 'react';
import { api } from './api';

const cache = new Map<string, Promise<string>>();

/** An object URL for a protected file (thumbnail, document). Cached per path for the page's lifetime;
 *  the auth header is sent by api.blob, so the token never appears in a URL. */
export function useBlobUrl(path: string | null): { url: string | null; error: boolean } {
  const [state, setState] = useState<{ url: string | null; error: boolean }>({ url: null, error: false });
  useEffect(() => {
    if (!path) {
      setState({ url: null, error: false });
      return;
    }
    let live = true;
    let p = cache.get(path);
    if (!p) {
      p = api.blob(path).then((b) => URL.createObjectURL(b));
      cache.set(path, p);
      p.catch(() => cache.delete(path));
    }
    p.then((url) => live && setState({ url, error: false })).catch(() => live && setState({ url: null, error: true }));
    return () => {
      live = false;
    };
  }, [path]);
  return state;
}

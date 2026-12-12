import { useCallback, useEffect, useRef, useState } from 'react';

import { HOSTED } from '../api.js';
import { contextShown, LIVE_REFRESH_MS, loadContext } from './client.js';

// Live mode is opt-in: the dev server is started with VITE_ATC_CONTEXT_API set.
export const liveContextEnabled = Boolean(import.meta.env.VITE_ATC_CONTEXT_API);
const panelShown = contextShown({ hosted: HOSTED, live: liveContextEnabled });

/**
 * The aviation context as a panel: { state: 'loading' | 'failed' | 'ready', ... }.
 * With live mode on it polls every 60 s; a failed poll keeps what is on screen.
 */
export function useContextFeed() {
  // 'off': this build shows no notices or weather (a hosted build without a context service).
  const [panel, setPanel] = useState(panelShown ? { state: 'loading' } : { state: 'off' });
  const shown = useRef(false);

  const load = useCallback(async () => {
    try {
      const data = await loadContext({ live: liveContextEnabled, base: import.meta.env.BASE_URL });
      shown.current = true;
      setPanel({ state: 'ready', data });
    } catch (error) {
      if (!shown.current) setPanel({ state: 'failed', message: error.message });
    }
  }, []);

  useEffect(() => {
    if (!panelShown) return undefined;
    load();
    if (!liveContextEnabled) return undefined;
    const timer = setInterval(load, LIVE_REFRESH_MS);
    return () => clearInterval(timer);
  }, [load]);

  return { context: panel, retry: load };
}

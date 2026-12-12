import { useCallback, useEffect, useRef, useState } from 'react';

import { HOSTED } from '../api.js';
import { hostedContextPath, LIVE_CONTEXT_PATH, LIVE_REFRESH_MS, loadContext } from './client.js';

// Locally, live mode is opt-in: the dev server is started with VITE_ATC_CONTEXT_API set.
// The hosted site is always live: its Worker (web/worker) serves /api/context.
export const liveContextEnabled = HOSTED || Boolean(import.meta.env.VITE_ATC_CONTEXT_API);

/**
 * The aviation context for the open tower as a panel: { state: 'loading' | 'failed' | 'ready', ... }.
 * station is the tower's ICAO code (the hosted Worker answers per station; the local service
 * covers its region whatever is open). With live mode on it polls every 60 s; a failed poll
 * keeps what is on screen. Hosted, nothing is fetched while active is false (no tower open);
 * locally the one regional document loads once, as before.
 */
export function useContextFeed({ station = null, active = true } = {}) {
  const path = HOSTED ? hostedContextPath(station) : LIVE_CONTEXT_PATH;
  const enabled = HOSTED ? active : true;
  const [panel, setPanel] = useState({ state: 'loading', path });
  const shown = useRef(false);
  const current = useRef(path);

  const load = useCallback(async () => {
    try {
      const data = await loadContext({
        live: liveContextEnabled, saved: !HOSTED, path, base: import.meta.env.BASE_URL,
      });
      // A reply for a tower that is no longer open is dropped.
      if (current.current !== path) return;
      shown.current = true;
      setPanel({ state: 'ready', data, path });
    } catch (error) {
      if (current.current === path && !shown.current) setPanel({ state: 'failed', message: error.message, path });
    }
  }, [path]);

  useEffect(() => {
    if (!enabled) return undefined;
    if (current.current !== path) {
      current.current = path;
      shown.current = false;
      setPanel({ state: 'loading', path });
    }
    load();
    if (!liveContextEnabled) return undefined;
    const timer = setInterval(load, LIVE_REFRESH_MS);
    return () => clearInterval(timer);
  }, [load, enabled, path]);

  // Until the effect catches up with a newly opened tower, show it as loading, not the last one's data.
  return { context: panel.path === path ? panel : { state: 'loading', path }, retry: load };
}

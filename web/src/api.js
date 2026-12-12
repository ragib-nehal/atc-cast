// Where the app finds its services.
// Local: relative /api paths, forwarded by the Vite dev server to the Python demo on loopback.
// Hosted: VITE_ATC_API_BASE (for example https://api.atccast.app) is the team's server, which
// runs Live and the recordings; built with `VITE_ATC_API_BASE=… npm run build`. ChatGPT reading
// needs the local app (its sign-in returns to this computer), so a hosted build leaves it out.
const env = import.meta.env ?? {};

/** A configured base without trailing slashes, or '' for the local app. */
export function apiBase(value = env.VITE_ATC_API_BASE) {
  return String(value ?? '').trim().replace(/\/+$/, '');
}

export const API_BASE = apiBase();
export const HOSTED = Boolean(API_BASE);

/** '/api/live/feeds' → 'https://api.example.org/api/live/feeds' when hosted (also '/audio/…'); unchanged locally. */
export function apiUrl(path, base = API_BASE) {
  return base && (path.startsWith('/api/') || path.startsWith('/audio/')) ? `${base}${path}` : path;
}

/** Fetch JSON from the services. A failure carries the service's own message, else the fallback. */
export async function requestJson(url, options = {}, fallback = 'The service is unavailable right now.') {
  const response = await fetch(apiUrl(url), options);
  const body = await response.json().catch(() => undefined);
  if (!response.ok) throw new Error(body?.error || fallback);
  return body;
}

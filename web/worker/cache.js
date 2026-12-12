// One cached context layer for the hosted Worker: the rules of src/atc_api/cache.py on the
// Cloudflare cache. At most one upstream call per layer per interval (in each Cloudflare data
// center), however many visitors ask; Retry-After is honored; a failed refresh keeps the last
// good items and marks the layer stale; with nothing good yet the layer is unavailable.
// Malformed provider data fails the refresh; it never becomes items.

import { utc } from './providers.js';

export const USER_AGENT = 'atc-plain-english-context/0.1';
export const MAX_BYTES = 8 * 1024 * 1024;
export const TIMEOUT_MS = 10_000;
// How long the last good copy is kept to serve as stale when refreshes fail.
export const LAST_GOOD_S = 24 * 60 * 60;

export class UpstreamError extends Error {
  constructor(message, retryAfter = null) {
    super(message);
    this.retryAfter = retryAfter;
  }
}

/** Retry-After is either seconds or an HTTP date; returns seconds to wait, or null. */
export function retryAfterSeconds(value, nowMs) {
  if (!value) return null;
  const trimmed = value.trim();
  if (/^\d+$/.test(trimmed)) return Number(trimmed);
  const date = Date.parse(trimmed);
  return Number.isNaN(date) ? null : Math.max(0, (date - nowMs) / 1000);
}

/**
 * GET a provider URL with the generic User-Agent. Resolves to the body text, or '' for
 * HTTP 204 (the provider listed nothing); any failure throws UpstreamError.
 */
export async function upstreamText(url, { fetchImpl = fetch, now = Date.now } = {}) {
  const host = new URL(url).hostname;
  let response;
  try {
    response = await fetchImpl(url, {
      headers: { 'User-Agent': USER_AGENT, Accept: '*/*' },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch (error) {
    throw new UpstreamError(`${host} could not be reached: ${error.message}`);
  }
  if (!response.ok) {
    const retry = [429, 503].includes(response.status)
      ? retryAfterSeconds(response.headers.get('Retry-After'), now()) : null;
    throw new UpstreamError(`${host} returned HTTP ${response.status}`, retry);
  }
  if (response.status === 204) return '';
  const body = await response.arrayBuffer();
  if (body.byteLength > MAX_BYTES) throw new UpstreamError(`${host} sent more than ${MAX_BYTES} bytes`);
  return new TextDecoder('utf-8', { fatal: true }).decode(body);
}

function cacheResponse(value, seconds) {
  return new Response(JSON.stringify(value), {
    headers: { 'Content-Type': 'application/json', 'Cache-Control': `max-age=${Math.max(1, Math.ceil(seconds))}` },
  });
}

// Refreshes already running in this isolate, so simultaneous visitors share one upstream call.
const running = new Map();

/**
 * A layer as the contract shapes it. spec: { name, key, source, sourceUrl, coverage,
 * intervalS, fetch: () => Promise<text>, parse: (text) => Promise<{ items, rejected }>,
 * dataAsOf?: (items) => string | null }. cache is a Cloudflare Cache; origin names the keys.
 */
export async function cachedLayer(spec, { cache, origin, now = Date.now, log = console.warn }) {
  const key = (kind) => new Request(new URL(`/__context-cache/${kind}/${spec.key}`, origin));
  // The cache only saves upstream calls: if it fails, the layer is still served.
  const read = async (kind) => {
    try {
      const hit = await cache.match(key(kind));
      return hit ? await hit.json() : null;
    } catch (error) {
      log(`${spec.name} cache read failed (${error.message})`);
      return null;
    }
  };
  const write = async (kind, value, seconds) => {
    try {
      await cache.put(key(kind), cacheResponse(value, seconds));
    } catch (error) {
      log(`${spec.name} cache write failed (${error.message})`);
    }
  };
  const fresh = await read('fresh');
  if (fresh) return { ...fresh, state: 'available' };

  const fallback = async () => {
    const good = await read('good');
    if (good) return { ...good, state: 'stale' };
    return {
      source: spec.source, source_url: spec.sourceUrl, retrieved_at: null, data_as_of: null,
      coverage: spec.coverage, is_illustrative: false, state: 'unavailable', rejected_count: 0, items: [],
    };
  };
  // A recent attempt (which failed, or is still running elsewhere) or a Retry-After wait.
  if (await read('attempt') || await read('retry')) return fallback();

  const id = `${origin}|${spec.key}`;
  if (!running.has(id)) {
    running.set(id, refresh(spec, { write, now, log }).finally(() => running.delete(id)));
  }
  return (await running.get(id)) ?? fallback();
}

async function refresh(spec, { write, now, log }) {
  const started = now();
  await write('attempt', true, spec.intervalS);
  try {
    const { items, rejected } = await spec.parse(await spec.fetch());
    const good = {
      source: spec.source, source_url: spec.sourceUrl, retrieved_at: utc(new Date(started)),
      data_as_of: spec.dataAsOf ? spec.dataAsOf(items) : null, coverage: spec.coverage,
      is_illustrative: false, state: 'available', rejected_count: rejected, items,
    };
    await write('fresh', good, spec.intervalS);
    await write('good', good, LAST_GOOD_S);
    return good;
  } catch (error) {
    if (error instanceof UpstreamError && error.retryAfter) {
      await write('retry', true, error.retryAfter);
    }
    const message = error instanceof UpstreamError ? error.message : `unreadable response: ${error.message}`;
    log(`${spec.name} refresh failed (${message})`);
    return null;
  }
}

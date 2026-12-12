// GET /api/context?station=KJFK for the hosted site's Worker (worker/index.js): FAA airport
// notices nationwide and the station's METAR and TAF, in the AviationContext contract
// (data/schemas/aviation_context.schema.json). See docs/guides/LIVE_DATA_INTEGRATION.md.

import { cachedLayer, upstreamText } from './cache.js';
import { latestWeatherTime, parseFaa, parseWeather, utc } from './providers.js';

export const FAA_URL = 'https://nasstatus.faa.gov/api/airport-status-information';
const AWC_URL = (kind, station) => `https://aviationweather.gov/api/data/${kind}?ids=${station}&format=json`;
// Refresh floors, as in src/atc_api/main.py.
export const INTERVALS_S = { advisories: 120, weather: 300 };
const STATION = /^[A-Z0-9]{3,4}$/;

const HEADERS = {
  'Content-Type': 'application/json',
  'Cache-Control': 'no-store',
  'X-Content-Type-Options': 'nosniff',
  'X-Robots-Tag': 'noindex, nofollow',
};

function json(status, value, extra = {}) {
  return new Response(JSON.stringify(value), { status, headers: { ...HEADERS, ...extra } });
}

/** A JSON array, or [] for an empty reply (HTTP 204: the provider has no report). */
function rows(text) {
  if (text === '') return [];
  const value = JSON.parse(text);
  if (!Array.isArray(value)) throw new TypeError('weather reply is not a list');
  return value;
}

function advisoriesSpec(fetchText) {
  return {
    name: 'advisories', key: 'advisories', source: 'FAA NAS Status', sourceUrl: FAA_URL,
    coverage: 'All airports in the FAA NAS Status feed', intervalS: INTERVALS_S.advisories,
    fetch: () => fetchText(FAA_URL), parse: parseFaa,
  };
}

function weatherSpec(station, fetchText) {
  const metar = AWC_URL('metar', station);
  const taf = AWC_URL('taf', station);
  return {
    name: `weather ${station}`, key: `weather-${station}`, source: 'Aviation Weather Center Data API',
    sourceUrl: metar, coverage: station, intervalS: INTERVALS_S.weather,
    // Both halves must succeed; a partial weather layer would hide a missing product.
    fetch: async () => JSON.stringify([...rows(await fetchText(metar)), ...rows(await fetchText(taf))]),
    parse: async (text) => parseWeather(JSON.parse(text)),
    dataAsOf: latestWeatherTime,
  };
}

/** A tower with no ICAO code has no weather station: an empty list, never a guess. */
function noStationLayer(nowMs) {
  return {
    source: 'Aviation Weather Center Data API', source_url: 'https://aviationweather.gov/data/api/',
    retrieved_at: utc(new Date(nowMs)), data_as_of: null, coverage: 'airports with an ICAO weather station',
    is_illustrative: false, state: 'available', rejected_count: 0, items: [],
  };
}

export async function handle(request, { cache, fetchImpl = fetch, now = Date.now, log = console.warn } = {}) {
  const url = new URL(request.url);
  if (url.pathname !== '/api/context') return json(404, { error: 'not found' });
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    return json(405, { error: 'method not allowed' }, { Allow: 'GET, HEAD' });
  }
  const stations = url.searchParams.getAll('station');
  if (stations.length > 1) return json(400, { error: 'pass at most one station, for example station=KJFK' });
  const station = stations.length ? stations[0].toUpperCase() : null;
  if (station !== null && !STATION.test(station)) {
    return json(400, { error: 'station must be 3 or 4 letters or digits, for example KJFK' });
  }
  const options = { cache, origin: url.origin, now, log };
  const fetchText = (target) => upstreamText(target, { fetchImpl, now });
  const [advisories, weather] = await Promise.all([
    cachedLayer(advisoriesSpec(fetchText), options),
    station ? cachedLayer(weatherSpec(station, fetchText), options) : noStationLayer(now()),
  ]);
  return json(200, { schema_version: 2, advisories, weather });
}

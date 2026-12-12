// Reads the aviation context (FAA notices and weather): on the hosted site from its Worker
// (web/worker); locally from the context service (src/atc_api), or from the saved
// data/context.json when the service is off or failing. Contract: data/schemas/aviation_context.schema.json.
// Ported from app-demo's frontend/src/data/client.ts; see docs/guides/LIVE_DATA_INTEGRATION.md.
// Pure module (no DOM, no import.meta), so node --test can exercise it.

export const LIVE_CONTEXT_PATH = 'api/context?region=nyc';
export const SAVED_CONTEXT_PATH = 'data/context.json';

/**
 * The hosted site's Worker (web/worker) answers for one tower: FAA notices nationwide and the
 * station's METAR and TAF. A tower with no ICAO code asks without a station.
 */
export function hostedContextPath(station) {
  return station ? `api/context?station=${encodeURIComponent(station)}` : 'api/context';
}
export const LIVE_REFRESH_MS = 60_000;

const UTC = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?Z$/;

function check(condition, message) {
  if (!condition) throw new Error(message);
}

const isText = (value) => typeof value === 'string' && value.trim() !== '';
const isTextOrNull = (value) => value === null || typeof value === 'string';
const isUtc = (value) => typeof value === 'string' && UTC.test(value) && !Number.isNaN(Date.parse(value));
const isUtcOrNull = (value) => value === null || isUtc(value);
const isHttps = (value) => typeof value === 'string' && /^https:\/\//.test(value);
const isAirportId = (value) => value === null || (typeof value === 'string' && /^[0-9]+$/.test(value));

function fields(row, where, rules) {
  check(row && typeof row === 'object', `${where} is not an object`);
  for (const [name, rule] of Object.entries(rules)) {
    check(rule(row[name]), `${where} has an invalid ${name}`);
  }
  return row;
}

const ITEM_RULES = {
  advisories: {
    event_id: isText, airport_id: isAirportId, airport_code: isText, event_type: isText, reason: isTextOrNull,
    starts_at: isUtcOrNull, ends_at: isUtcOrNull, scope: isTextOrNull, advisory_url: isHttps,
  },
  weather: {
    report_id: isText, airport_id: isAirportId, station_or_area: isText,
    kind: (v) => ['METAR', 'TAF', 'PIREP', 'SIGMET'].includes(v),
    issued_at: isUtcOrNull, observed_at: isUtcOrNull, valid_from: isUtcOrNull, valid_until: isUtcOrNull,
    summary: isText, report_url: isHttps,
  },
};

function readLayer(raw, name) {
  const layer = fields(raw, name, {
    state: (v) => ['available', 'stale', 'unavailable'].includes(v),
    source: isText, source_url: isHttps, retrieved_at: isUtcOrNull, data_as_of: isUtcOrNull, coverage: isText,
    is_illustrative: (v) => typeof v === 'boolean',
    rejected_count: (v) => Number.isInteger(v) && v >= 0,
    items: Array.isArray,
  });
  if (layer.state === 'unavailable') check(layer.items.length === 0, `${name} is unavailable but lists items`);
  else check(layer.retrieved_at !== null, `${name} has no retrieved_at`);
  layer.items.forEach((item, index) => fields(item, `${name} item ${index}`, ITEM_RULES[name]));
  return layer;
}

/**
 * Check a context document. A layer that breaks the contract becomes
 * { state: 'invalid', message } so the other layers still show; a wrong
 * envelope rejects the whole document.
 */
export function readContext(json) {
  check(json && typeof json === 'object', 'context is not an object');
  // Version 2 dropped the aircraft layer; a version 1 file still reads, its aircraft ignored.
  check([1, 2].includes(json.schema_version), `context has unsupported schema_version ${String(json.schema_version)}`);
  const layer = (name) => {
    try {
      return readLayer(json[name], name);
    } catch (error) {
      return { state: 'invalid', message: error.message };
    }
  };
  return {
    advisories: layer('advisories'), weather: layer('weather'),
    origin: 'saved', liveError: null,
  };
}

async function getJson(fetchImpl, url) {
  const response = await fetchImpl(url);
  if (!response.ok) throw new Error(`${url} returned HTTP ${response.status}`);
  try {
    return await response.json();
  } catch {
    throw new Error(`${url} is not valid JSON`);
  }
}

/**
 * Live context when the service is configured and answers with a valid
 * document; otherwise the saved file, carrying the reason live failed. The hosted
 * site has no saved file (saved: false), so a live failure is the error itself.
 */
export async function loadContext({
  live, saved = true, path = LIVE_CONTEXT_PATH, base = '/', fetchImpl = globalThis.fetch,
} = {}) {
  let liveError = null;
  if (live) {
    try {
      return { ...readContext(await getJson(fetchImpl, `${base}${path}`)), origin: 'live' };
    } catch (error) {
      if (!saved) throw error;
      liveError = error.message;
    }
  }
  return { ...readContext(await getJson(fetchImpl, `${base}${SAVED_CONTEXT_PATH}`)), liveError };
}

// ---- Matching to the selected airport --------------------------------------

/**
 * The selected place in the shape the matchers need. A tower has its FAA id and
 * ICAO code; airport_id (OurAirports) is matched too when the service fills it.
 */
export function placeKeys(place) {
  return {
    airportId: place.airportId ?? null,
    faaCode: place.faaCode ?? null,
    icao: place.icao ?? null,
  };
}

/** Notices for this place: by OurAirports id when both sides have one, else by FAA code. */
export function advisoriesFor(layer, place) {
  if (!layer || layer.state === 'invalid' || layer.state === 'unavailable') return [];
  const { airportId, faaCode } = placeKeys(place);
  return layer.items.filter((item) => (airportId && item.airport_id === airportId)
    || (faaCode && item.airport_code === faaCode));
}

/** Weather for this place: by OurAirports id, else by ICAO station. */
export function weatherFor(layer, place) {
  if (!layer || layer.state === 'invalid' || layer.state === 'unavailable') return [];
  const { airportId, icao } = placeKeys(place);
  return layer.items.filter((item) => (airportId && item.airport_id === airportId)
    || (icao && item.station_or_area === icao));
}

/** The honest wording when a source lists nothing for this place. */
export function emptyAdvisoryText(origin) {
  const list = origin === 'live' ? 'current FAA list' : 'saved FAA list';
  return `The ${list} has no notice for this airport. That doesn’t confirm normal operations.`;
}

/**
 * An illustrative sample says so in its tag, so its coverage label isn't repeated here; it stays
 * under "About this source".
 */
export function emptyWeatherText(origin, coverage, illustrative = false, station = null) {
  const list = origin === 'live' ? 'current weather list' : 'saved weather list';
  const empty = `The ${list} has no report for this airport.`;
  // The hosted Worker's list covers just the open tower's station; saying so adds nothing.
  return illustrative || !coverage || coverage === station ? empty : `${empty} It only covers ${coverage}.`;
}

/**
 * The chips that set one layer apart: an illustrative sample, or else an older or last-good
 * copy. A sample's age says nothing about real conditions, so it shows only the sample chip.
 */
export function layerTags(layer, origin) {
  if (layer.is_illustrative) return [{ kind: 'sample', label: 'Illustrative sample' }];
  if (layer.state === 'stale') {
    return [{ kind: 'stale', label: origin === 'live' ? 'Last good update' : 'Older saved snapshot' }];
  }
  return [];
}

// ---- Display ---------------------------------------------------------------

const UTC_FORMAT = new Intl.DateTimeFormat('en-US', {
  timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});

/** Times are shown in UTC, as published, never converted to the viewer's zone. */
export function formatUtc(iso) {
  return `${UTC_FORMAT.format(new Date(iso))} UTC`;
}

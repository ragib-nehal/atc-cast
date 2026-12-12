// Reads the aviation context (FAA notices, weather, aircraft) from the local
// context service (src/atc_api), or from the saved data/context.json when the
// service is off or failing. Contract: data/schemas/aviation_context.schema.json.
// Ported from app-demo's frontend/src/data/client.ts; see docs/guides/LIVE_DATA_INTEGRATION.md.
// Pure module (no DOM, no import.meta), so node --test can exercise it.

export const LIVE_CONTEXT_PATH = 'api/context?region=nyc';
export const SAVED_CONTEXT_PATH = 'data/context.json';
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
const isNumberOrNull = (value) => value === null || (typeof value === 'number' && Number.isFinite(value));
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
  aircraft: {
    aircraft_id: isText, callsign: isTextOrNull,
    latitude: (v) => typeof v === 'number' && Math.abs(v) <= 90,
    longitude: (v) => typeof v === 'number' && Math.abs(v) <= 180,
    altitude_ft: isNumberOrNull,
    ground_speed_kt: (v) => isNumberOrNull(v) && (v === null || v >= 0),
    observed_at: isUtc,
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
  check(json.schema_version === 1, `context has unsupported schema_version ${String(json.schema_version)}`);
  const layer = (name) => {
    try {
      return readLayer(json[name], name);
    } catch (error) {
      return { state: 'invalid', message: error.message };
    }
  };
  return {
    advisories: layer('advisories'), weather: layer('weather'), aircraft: layer('aircraft'),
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
 * document; otherwise the saved file, carrying the reason live failed.
 */
export async function loadContext({ live, base = '/', fetchImpl = globalThis.fetch } = {}) {
  let liveError = null;
  if (live) {
    try {
      return { ...readContext(await getJson(fetchImpl, `${base}${LIVE_CONTEXT_PATH}`)), origin: 'live' };
    } catch (error) {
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

/**
 * The area the context service asks adsb.lol about: the "nyc" region's point and radius in
 * src/atc_api/main.py (a test keeps the two equal). Aircraft are shown only for a tower
 * inside it; anywhere else the source was never asked, so "no aircraft" would be untrue.
 */
export const AIRCRAFT_AREA = { latitude: 40.7, longitude: -73.9, radiusNm: 25 };

/** Great-circle distance in nautical miles. */
export function distanceNm(from, to) {
  const rad = Math.PI / 180;
  const dLat = (to.latitude - from.latitude) * rad;
  const dLon = (to.longitude - from.longitude) * rad;
  const h = Math.sin(dLat / 2) ** 2
    + Math.cos(from.latitude * rad) * Math.cos(to.latitude * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * 3440.065 * Math.asin(Math.min(1, Math.sqrt(h)));
}

/**
 * Aircraft for a place, nearest first, each with its distance from the place; null when the
 * place is outside the area the source covers (the section is then left out).
 */
export function aircraftFor(layer, place, area = AIRCRAFT_AREA) {
  if (typeof place.latitude !== 'number' || typeof place.longitude !== 'number') return null;
  if (distanceNm(area, place) > area.radiusNm) return null;
  if (!layer || layer.state === 'invalid' || layer.state === 'unavailable') return [];
  return layer.items
    .map((item) => ({ ...item, distance_nm: distanceNm(place, item) }))
    .sort((a, b) => a.distance_nm - b.distance_nm);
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
export function emptyWeatherText(origin, coverage, illustrative = false) {
  const list = origin === 'live' ? 'current weather list' : 'saved weather list';
  const empty = `The ${list} has no report for this airport.`;
  return illustrative || !coverage ? empty : `${empty} It only covers ${coverage}.`;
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

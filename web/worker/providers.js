// Parse one provider payload into contract items (data/schemas/aviation_context.schema.json).
// A port of src/atc_context/providers.py for the hosted Worker; web/tests/worker.test.js checks
// that both give the same items for the same feed. Each parser returns { items, rejected }.
// Unknown values stay null; an item whose required time cannot be read is rejected and
// counted, never shown with a guessed value. The Worker has no airport catalog, so airport_id
// is always null and the page matches on the FAA code or ICAO station.

import { find, findAll, parseXml } from './xml.js';

const NAS_PAGE = 'https://nasstatus.faa.gov/';
// A NOTAM's effective range: YYMMDDhhmm-YYMMDDhhmm, PERM, or an estimated end.
const NOTAM_RANGE = /(\d{10})-(\d{10}|PERM)(EST)?\s*$/;
const PUBLISHED_UTC = /^([A-Z][a-z]{2}) (\d{1,2}) at (\d{2}):(\d{2}) UTC\.?$/;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const ISO = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d+))?)?(Z|[+-]\d{2}:?\d{2})$/;

/** UTC ISO 8601 with a Z suffix; milliseconds only when present (Python's utc()). */
export function utc(date) {
  const text = date.toISOString();
  return date.getUTCMilliseconds() ? text : text.replace('.000Z', 'Z');
}

function epoch(value) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) return null;
  return utc(new Date(Math.floor(value * 1000)));
}

/** An ISO time with an explicit zone, as UTC; anything else is null. */
function iso(value) {
  if (typeof value !== 'string') return null;
  const match = ISO.exec(value);
  if (!match) return null;
  const [, y, mo, d, h, mi, s = '0', fraction = '', zone] = match;
  const ms = Number(fraction.slice(0, 3).padEnd(3, '0'));
  let time = Date.UTC(+y, +mo - 1, +d, +h, +mi, +s, ms);
  const check = new Date(time);
  if (check.getUTCFullYear() !== +y || check.getUTCMonth() !== +mo - 1 || check.getUTCDate() !== +d
      || +h > 23 || +mi > 59 || +s > 59) return null;
  if (zone !== 'Z') {
    const digits = zone.replace(':', '');
    const offset = (Number(digits.slice(1, 3)) * 60 + Number(digits.slice(3, 5))) * 60_000;
    time -= digits[0] === '-' ? -offset : offset;
  }
  return utc(new Date(time));
}

function text(value) {
  return typeof value === 'string' && value.trim() ? value.trim() : null;
}

function child(node, tag) {
  const found = find(node, tag);
  return found ? text(found.text) : null;
}

/** Python's json.dumps for strings and null: ASCII only, ", " between items. */
function pythonJson(parts) {
  const one = (value) => (value === null ? 'null' : JSON.stringify(value).replace(
    /[\u007f-￿]/g, (char) => `\\u${char.charCodeAt(0).toString(16).padStart(4, '0')}`,
  ));
  return `[${parts.map(one).join(', ')}]`;
}

async function eventId(parts) {
  const bytes = new TextEncoder().encode(pythonJson(parts));
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  return `nas-${Array.from(digest, (byte) => byte.toString(16).padStart(2, '0')).join('').slice(0, 16)}`;
}

/** strptime(value, "%y%m%d%H%M") in UTC: a two-digit year 69–99 is 19xx, else 20xx. */
function notamTime(value) {
  const [yy, mo, d, h, mi] = value.match(/\d{2}/g).map(Number);
  const year = yy >= 69 ? 1900 + yy : 2000 + yy;
  const date = new Date(Date.UTC(year, mo - 1, d, h, mi));
  if (date.getUTCMonth() !== mo - 1 || date.getUTCDate() !== d || h > 23 || mi > 59) {
    // Python raises here, which fails the whole refresh; so does this.
    throw new Error(`time data '${value}' does not match format '%y%m%d%H%M'`);
  }
  return date;
}

/** Times from the NOTAM range, checked against the published text. null means reject. */
function closureTimes(reason, startText, reopenText) {
  const match = NOTAM_RANGE.exec(reason);
  if (!match) return [null, null];
  const start = notamTime(match[1]);
  const end = match[2] === 'PERM' ? null : notamTime(match[2]);
  for (const [moment, published] of [[start, startText], [end, reopenText]]) {
    if (moment === null || published === null) continue;
    const parts = PUBLISHED_UTC.exec(published);
    if (!parts || parts[1] !== MONTHS[moment.getUTCMonth()] || Number(parts[2]) !== moment.getUTCDate()
        || Number(parts[3]) !== moment.getUTCHours() || Number(parts[4]) !== moment.getUTCMinutes()) {
      return null;
    }
  }
  return [utc(start), end ? utc(end) : null];
}

/** Parse the FAA NAS Status airport-status XML. */
export async function parseFaa(xml) {
  if (xml.includes('<!ENTITY') || xml.includes('<!entity')) {
    throw new Error('Refusing XML with entity declarations');
  }
  const root = parseXml(xml);
  const pending = [];
  let rejected = 0;

  const add = (eventType, code, reason, startsAt, endsAt, scope) => {
    pending.push(eventId([eventType, code, reason, startsAt, scope]).then((id) => ({
      event_id: id, airport_id: null, airport_code: code, event_type: eventType,
      reason, starts_at: startsAt, ends_at: endsAt, scope, advisory_url: NAS_PAGE,
    })));
  };

  for (const delay of findAll(root, 'Delay_type')) {
    const stops = findAll(delay, 'Ground_Stop_List/Program');
    const delays = findAll(delay, 'Ground_Delay_List/Ground_Delay');
    const closures = findAll(delay, 'Airport_Closure_List/Airport');
    const general = findAll(delay, 'Arrival_Departure_Delay_List/Delay');
    const known = stops.length + delays.length + closures.length + general.length;
    // Count entries of any list this parser does not know, so a shape change is visible.
    rejected += delay.children.filter((entries) => entries.tag !== 'Name')
      .reduce((sum, entries) => sum + entries.children.length, 0) - known;
    for (const program of stops) {
      const code = child(program, 'ARPT');
      if (!code) { rejected += 1; continue; }
      // The feed gives no start and only a local end time without a date: keep both unknown.
      add('ground_stop', code, child(program, 'Reason'), null, null, null);
    }
    for (const program of delays) {
      const code = child(program, 'ARPT');
      if (!code) { rejected += 1; continue; }
      const parts = [['Average delay', child(program, 'Avg')], ['maximum', child(program, 'Max')]]
        .filter(([, value]) => value).map(([label, value]) => `${label} ${value}`);
      add('ground_delay_program', code, child(program, 'Reason'), null, null, parts.join('; ') || null);
    }
    for (const closure of closures) {
      const code = child(closure, 'ARPT');
      const reason = child(closure, 'Reason');
      const times = closureTimes(reason ?? '', child(closure, 'Start'), child(closure, 'Reopen'));
      if (!code || !reason || times === null) { rejected += 1; continue; }
      // The closure text states what is closed (its scope); the feed gives no cause.
      add('airport_closure', code, null, times[0], times[1], reason);
    }
    for (const entry of general) {
      const code = child(entry, 'ARPT');
      const timing = find(entry, 'Arrival_Departure');
      const direction = timing ? (timing.attrs.Type ?? null) : null;
      const low = timing ? child(timing, 'Min') : null;
      const high = timing ? child(timing, 'Max') : null;
      if (!code || !['Arrival', 'Departure'].includes(direction) || !low || !high) { rejected += 1; continue; }
      const trend = child(timing, 'Trend');
      const scope = `${direction} delays of ${low} to ${high}${trend ? `, trend ${trend.toLowerCase()}` : ''}`;
      // The feed's reason is a short code such as VOL:Multi-taxi; it is kept as published.
      add(`${direction.toLowerCase()}_delay`, code, child(entry, 'Reason'), null, null, scope);
    }
  }
  return { items: await Promise.all(pending), rejected };
}

/** Parse Aviation Weather Center METAR and TAF JSON. */
export function parseWeather(payload) {
  const items = [];
  let rejected = 0;
  for (const report of Array.isArray(payload) ? payload : []) {
    const isObject = report !== null && typeof report === 'object' && !Array.isArray(report);
    const station = isObject ? text(report.icaoId) : null;
    if (!station) { rejected += 1; continue; }
    let kind; let summary; let issued; let observed; let validFrom; let validUntil; let when;
    if ('rawTAF' in report) {
      kind = 'TAF';
      summary = text(report.rawTAF);
      issued = iso(report.issueTime);
      observed = null;
      validFrom = epoch(report.validTimeFrom);
      validUntil = epoch(report.validTimeTo);
      when = issued;
    } else if (['METAR', 'SPECI'].includes(report.metarType)) {
      kind = 'METAR';
      summary = text(report.rawOb);
      [issued, observed, validFrom, validUntil] = [null, epoch(report.obsTime), null, null];
      when = observed;
    } else {
      rejected += 1;
      continue;
    }
    if (!summary || !when) { rejected += 1; continue; }
    items.push({
      report_id: `${station}-${kind}-${when}`, airport_id: null,
      station_or_area: station, kind, issued_at: issued, observed_at: observed,
      valid_from: validFrom, valid_until: validUntil, summary,
      report_url: `https://aviationweather.gov/api/data/${kind.toLowerCase()}?ids=${station}`,
    });
  }
  if (!Array.isArray(payload)) rejected += 1;
  return { items, rejected };
}

/** The newest observation or issue time, for a weather layer's data_as_of. */
export function latestWeatherTime(items) {
  const times = items.flatMap((item) => [item.observed_at, item.issued_at]).filter(Boolean);
  return times.length ? times.reduce((a, b) => (b > a ? b : a)) : null;
}

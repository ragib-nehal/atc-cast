// Pure helpers for the Live tab. No DOM, so they are unit-tested in tests/live.test.js.

export const MAX_ESTIMATE_S = 45;
export const STALE_S = 60;
const EARTH_KM = 6371;
const toRad = (degrees) => (degrees * Math.PI) / 180;
const toDeg = (radians) => (radians * 180) / Math.PI;

/**
 * Where an aircraft probably is now, from its last reported position, ground speed, and track.
 * Capped at MAX_ESTIMATE_S so a stale report is never extended indefinitely.
 */
export function estimatePosition(aircraft, nowSeconds, still = false) {
  const base = [aircraft.latitude, aircraft.longitude];
  if (still || aircraft.on_ground || aircraft.velocity_ms == null || aircraft.true_track_deg == null) return base;
  const elapsed = Math.min(MAX_ESTIMATE_S, Math.max(0, nowSeconds - aircraft.time_position));
  const distance = aircraft.velocity_ms * elapsed;
  const track = toRad(aircraft.true_track_deg);
  const latitude = aircraft.latitude + (distance * Math.cos(track)) / 111320;
  const longitude = aircraft.longitude + (distance * Math.sin(track)) / (111320 * Math.cos(toRad(aircraft.latitude)));
  return [latitude, longitude];
}

export function distanceKm([lat1, lon1], [lat2, lon2]) {
  const a = Math.sin(toRad(lat2 - lat1) / 2) ** 2
    + Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(toRad(lon2 - lon1) / 2) ** 2;
  return 2 * EARTH_KM * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** Points along the great circle from one [lat, lon] to another, for the planned remainder of a route. */
export function greatCircle(from, to, steps = 48) {
  const [lat1, lon1] = from.map(toRad);
  const [lat2, lon2] = to.map(toRad);
  const d = distanceKm(from, to) / EARTH_KM;
  if (d < 1e-6) return [from];
  return Array.from({ length: steps + 1 }, (_, i) => {
    const f = i / steps;
    const a = Math.sin((1 - f) * d) / Math.sin(d);
    const b = Math.sin(f * d) / Math.sin(d);
    const x = a * Math.cos(lat1) * Math.cos(lon1) + b * Math.cos(lat2) * Math.cos(lon2);
    const y = a * Math.cos(lat1) * Math.sin(lon1) + b * Math.cos(lat2) * Math.sin(lon2);
    const z = a * Math.sin(lat1) + b * Math.sin(lat2);
    return [toDeg(Math.atan2(z, Math.hypot(x, y))), toDeg(Math.atan2(y, x))];
  });
}

/** Spoken "Delta 412" and broadcast "DAL412  " compare equal only through the backend designator. */
export function normalizeCallsign(value) {
  return value ? value.replace(/\s+/g, '').toUpperCase() || null : null;
}

/**
 * Transmissions that may be shown under an aircraft: heard on a real live feed, with an
 * identified callsign whose designator exactly equals the broadcast callsign.
 * Simulated replays and stand-in feeds never qualify.
 */
export function linkedTransmissions(log, aircraft) {
  const key = normalizeCallsign(aircraft?.callsign);
  if (!key) return [];
  return log.filter((entry) => entry.origin === 'live' && transmissionAircraftList(entry.result).includes(key));
}

/** Aircraft on the map whose broadcast callsign exactly equals a heard designator. Never a near miss. */
export function heardAircraft(designators, aircraft) {
  const heard = new Set(designators.map(normalizeCallsign).filter(Boolean));
  return aircraft.filter((a) => heard.has(normalizeCallsign(a.callsign))).map((a) => a.icao24);
}

/** Heard aircraft whose route is still shown ({icao24: until}), newest first, at most `limit`. */
export function activeHeard(heard, now, limit = 6) {
  return Object.entries(heard).filter(([, until]) => until > now).sort((a, b) => b[1] - a[1])
    .slice(0, limit).map(([icao]) => icao);
}

/** Every aircraft identified in a result's speaker turns (or its single reading). */
export function transmissionAircraftList(result) {
  const fromTurns = (result?.turns || []).map((t) => normalizeCallsign(t.direction?.aircraft)).filter(Boolean);
  if (fromTurns.length) return [...new Set(fromTurns)];
  const one = transmissionAircraft(result);
  return one ? [one] : [];
}

/** The aircraft a transmission names: the identified callsign's designator, never a guess. */
export function transmissionAircraft(result) {
  return normalizeCallsign(result?.direction?.aircraft || result?.callsign?.designator);
}

/**
 * Display only: fold a recognizer loop ("32 right, 32 right, ...") into one copy and a count.
 * The saved transcript is never changed. Pieces are split on commas and full stops.
 */
export function foldRepeats(text, min = 4) {
  const pieces = (text || '').split(/(?<=[,.])\s+/);
  const out = [];
  let folded = false;
  for (let i = 0; i < pieces.length;) {
    const key = pieces[i].replace(/[,.]$/, '').trim().toLowerCase();
    let j = i + 1;
    while (j < pieces.length && pieces[j].replace(/[,.]$/, '').trim().toLowerCase() === key) j += 1;
    if (j - i >= min && key) {
      out.push(`${pieces[i].replace(/[,.]$/, '')} [repeated ${j - i} times]${/[.,]$/.test(pieces[j - 1]) ? pieces[j - 1].slice(-1) : ''}`);
      folded = true;
    } else {
      out.push(...pieces.slice(i, j));
    }
    i = j;
  }
  return { text: out.join(' '), folded };
}

/** Compare the planned origin with where the flown track starts. */
export function routeCheck(track, origin) {
  const first = track?.status === 'ok' ? track.path[0] : null;
  if (!first || origin?.latitude == null) return null;
  const km = Math.round(distanceKm([first.latitude, first.longitude], [origin.latitude, origin.longitude]));
  return { km, matches: km <= 25 };
}

export const feet = (metres) => `${(Math.round(metres / 0.3048 / 100) * 100).toLocaleString('en-US')} ft`;
export const knots = (ms) => `${Math.round(ms * 1.94384)} kt`;
export const trackLabel = (degrees) => `${String(Math.round(degrees) % 360).padStart(3, '0')}°`;
export const clock = (unix) => new Date(unix * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });

export function verticalLabel(ms) {
  if (ms == null) return 'Not reported';
  if (Math.abs(ms) < 1) return 'Level';
  return `${ms > 0 ? 'Climbing' : 'Descending'} ${Math.round((Math.abs(ms) * 196.85) / 100) * 100} ft/min`;
}

// Plain-English readings of METAR observations and TAF forecasts, decoded from the raw
// report on the page. Deterministic and table-driven: every number and unit is carried over
// as reported, and a part the decoder doesn't know is returned in `unknown`, never guessed.
// Remarks (after RMK) are not decoded. The raw report stays the record.

const COMPASS = [
  'north', 'north-northeast', 'northeast', 'east-northeast', 'east', 'east-southeast', 'southeast', 'south-southeast',
  'south', 'south-southwest', 'southwest', 'west-southwest', 'west', 'west-northwest', 'northwest', 'north-northwest',
];

/** The 16-point compass name for a direction in degrees: 290 → "west-northwest". */
export function windDirectionName(degrees) {
  return COMPASS[Math.round((((degrees % 360) + 360) % 360) / 22.5) % 16];
}

const thousands = (n) => n.toLocaleString('en-US');
const capitalize = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const minus = (n) => (n < 0 ? `−${Math.abs(n)}` : `${n}`);

// ---- Groups ------------------------------------------------------------------

const WIND = /^(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?(KT|MPS)$/;
const WIND_RANGE = /^(\d{3})V(\d{3})$/;

function wind(token) {
  const match = WIND.exec(token);
  if (!match) return null;
  const [, dir, speedText, gustText, unitCode] = match;
  const speed = Number(speedText);
  const unit = unitCode === 'KT' ? 'knots' : 'metres per second';
  if (dir === '000' && speed === 0 && !gustText) return 'Calm';
  const from = dir === 'VRB' ? 'Variable direction' : `From the ${windDirectionName(Number(dir))} (${Number(dir)}°)`;
  const gust = gustText ? `, gusts to ${Number(gustText)} ${unit}` : '';
  return `${from} at ${speed} ${unit}${gust}`;
}

const VIS_SM = /^([PM])?(\d+)?(?:(\d)\/(\d{1,2}))?SM$/;

function visibilitySm(token, whole = null) {
  const match = VIS_SM.exec(token);
  if (!match || (!match[2] && !match[3])) return null;
  const [, bound, number, num, den] = match;
  const value = [whole ?? number, num && `${num}/${den}`].filter(Boolean).join(' ');
  const single = value === '1' || (!whole && !number && num);
  const prefix = bound === 'P' ? 'More than ' : bound === 'M' ? 'Less than ' : '';
  return `${prefix}${value} statute ${single ? 'mile' : 'miles'}`;
}

function visibilityMetric(token) {
  if (!/^\d{4}$/.test(token)) return null;
  return token === '9999' ? '10 kilometres or more' : `${thousands(Number(token))} metres`;
}

const RVR = /^R(\d{2}[LRC]?)\/([PM])?(\d{4})(?:V([PM])?(\d{4}))?(FT)?(?:\/[UDN])?$/;

function runwayVisibility(token) {
  const match = RVR.exec(token);
  if (!match) return null;
  const [, runway, lowBound, low, highBound, high, ft] = match;
  const unit = ft ? 'ft' : 'metres';
  const bound = (b) => (b === 'P' ? 'more than ' : b === 'M' ? 'less than ' : '');
  const range = high
    ? `${bound(lowBound)}${thousands(Number(low))} to ${bound(highBound)}${thousands(Number(high))} ${unit}`
    : `${bound(lowBound)}${thousands(Number(low))} ${unit}`;
  return `Runway ${runway}: ${range}`;
}

const DESCRIPTORS = {
  MI: 'shallow', PR: 'partial', BC: 'patches of', DR: 'low drifting', BL: 'blowing', SH: 'showers', TS: 'thunderstorm', FZ: 'freezing',
};
const PHENOMENA = {
  DZ: 'drizzle', RA: 'rain', SN: 'snow', SG: 'snow grains', IC: 'ice crystals', PL: 'ice pellets', GR: 'hail',
  GS: 'small hail', UP: 'unknown precipitation', BR: 'mist', FG: 'fog', FU: 'smoke', VA: 'volcanic ash', DU: 'dust',
  SA: 'sand', HZ: 'haze', PY: 'spray', PO: 'dust or sand whirls', SQ: 'squalls', FC: 'funnel cloud', SS: 'sandstorm',
  DS: 'duststorm',
};
const PHENOMENON = Object.keys(PHENOMENA).join('|');
const WEATHER = new RegExp(`^(-|\\+|VC)?(${Object.keys(DESCRIPTORS).join('|')})?((?:${PHENOMENON})*)$`);

function weather(token) {
  const match = WEATHER.exec(token);
  if (!match || (!match[2] && !match[3])) return null;
  const [, intensity, descriptor, codes] = match;
  const things = (codes.match(/../g) ?? []).map((code) => PHENOMENA[code]).join(' and ');
  if (intensity === '+' && codes === 'FC') return 'tornado or waterspout';
  // Intensity describes the precipitation: -TSRA is a thunderstorm with light rain.
  const strength = intensity === '-' ? 'light' : intensity === '+' ? 'heavy' : '';
  const amount = (text) => [strength, text].filter(Boolean).join(' ');
  let text;
  if (descriptor === 'SH') text = things ? `${amount(things)} showers` : amount('showers');
  else if (descriptor === 'TS') text = things ? `thunderstorm with ${amount(things)}` : amount('thunderstorm');
  else text = amount([descriptor && DESCRIPTORS[descriptor], things].filter(Boolean).join(' '));
  if (intensity === 'VC') text = `${text} nearby`;
  return text;
}

const CLOUD_AMOUNTS = { FEW: 'a few clouds', SCT: 'scattered clouds', BKN: 'mostly cloudy (broken)', OVC: 'overcast' };
const CLOUD = /^(FEW|SCT|BKN|OVC)(\d{3})(CB|TCU)?$/;
const CLEAR = { SKC: 'clear sky', CLR: 'no clouds below 12,000 ft', NSC: 'no significant cloud', NCD: 'no cloud detected' };

function cloud(token) {
  if (CLEAR[token]) return { text: CLEAR[token], height: false };
  const vv = /^VV(\d{3})$/.exec(token);
  if (vv) return { text: `sky hidden, vertical visibility ${thousands(Number(vv[1]) * 100)} ft`, height: true };
  const match = CLOUD.exec(token);
  if (!match) return null;
  const [, amount, height, type] = match;
  const kind = type === 'CB' ? ' (thunderstorm clouds)' : type === 'TCU' ? ' (towering clouds)' : '';
  return { text: `${CLOUD_AMOUNTS[amount]} at ${thousands(Number(height) * 100)} ft${kind}`, height: true };
}

const TEMPERATURE = /^(M?\d{2})\/(M?\d{2})?$/;
const celsius = (text) => (text.startsWith('M') ? -Number(text.slice(1)) : Number(text));
const fahrenheit = (c) => Math.round((c * 9) / 5 + 32);
const degrees = (c) => `${minus(c)} °C (${minus(fahrenheit(c))} °F)`;

function temperature(token) {
  const match = TEMPERATURE.exec(token);
  if (!match) return null;
  const air = celsius(match[1]);
  return match[2] ? `${degrees(air)}, dew point ${degrees(celsius(match[2]))}` : degrees(air);
}

function pressure(token) {
  const inches = /^A(\d{2})(\d{2})$/.exec(token);
  if (inches) return `${inches[1]}.${inches[2]} inHg`;
  const hpa = /^Q(\d{4})$/.exec(token);
  return hpa ? `${Number(hpa[1])} hPa` : null;
}

const SHEAR = /^WS(\d{3})\/(\d{3})(\d{2,3})KT$/;

function windShear(token) {
  const match = SHEAR.exec(token);
  if (!match) return null;
  const [, height, dir, speed] = match;
  return `At ${thousands(Number(height) * 100)} ft: wind from the ${windDirectionName(Number(dir))} (${Number(dir)}°) at ${Number(speed)} knots`;
}

const REPORT_FLAGS = {
  AUTO: 'Automated station, no observer',
  COR: 'Corrected report',
  AMD: 'Amended forecast',
  NOSIG: 'No significant change expected',
};

// ---- Conditions ----------------------------------------------------------------

/**
 * Decode one run of condition groups (a METAR body, or one TAF period).
 * Returns { facts: [{ label, text, code }], unknown: [token] }.
 */
function conditions(tokens) {
  const found = { Report: [], Wind: [], Visibility: [], 'Runway visibility': [], Weather: [], Clouds: [], Temperature: [], Pressure: [], 'Wind shear': [] };
  const codes = Object.fromEntries(Object.keys(found).map((label) => [label, []]));
  const unknown = [];
  let cloudHeights = false;
  const add = (label, text, code) => {
    found[label].push(text);
    codes[label].push(code);
  };
  for (let i = 0; i < tokens.length; i += 1) {
    const token = tokens[i];
    const next = tokens[i + 1];
    let text;
    if (REPORT_FLAGS[token]) add('Report', REPORT_FLAGS[token], token);
    else if ((text = wind(token))) {
      const range = next && WIND_RANGE.exec(next);
      if (range) {
        add('Wind', `${text}, varying between ${Number(range[1])}° and ${Number(range[2])}°`, `${token} ${next}`);
        i += 1;
      } else add('Wind', text, token);
    } else if (/^\d$/.test(token) && next && /^\d\/\d{1,2}SM$/.test(next)) {
      add('Visibility', visibilitySm(next, token), `${token} ${next}`);
      i += 1;
    } else if ((text = visibilitySm(token))) add('Visibility', text, token);
    else if (token === 'CAVOK') add('Visibility', 'Visibility 10 kilometres or more, no significant cloud or weather', token);
    else if (found.Wind.length && !found.Visibility.length && (text = visibilityMetric(token))) add('Visibility', text, token);
    else if ((text = runwayVisibility(token))) add('Runway visibility', text, token);
    else if (token === 'NSW') add('Weather', 'no significant weather', token);
    else if ((text = weather(token))) add('Weather', text, token);
    else if ((text = cloud(token))) {
      add('Clouds', text.text, token);
      cloudHeights ||= text.height;
    } else if ((text = temperature(token))) add('Temperature', text, token);
    else if ((text = pressure(token))) add('Pressure', text, token);
    else if ((text = windShear(token))) add('Wind shear', text, token);
    else unknown.push(token);
  }
  const facts = Object.entries(found).filter(([, texts]) => texts.length).map(([label, texts]) => {
    let joined = label === 'Weather' || label === 'Clouds' ? capitalize(texts.join(', ')) : texts.join('; ');
    if (label === 'Clouds' && cloudHeights) joined += '. Heights are above the airport';
    return { label, text: joined, code: codes[label].join(' ') };
  });
  return { facts, unknown };
}

const splitRemarks = (tokens) => {
  const at = tokens.indexOf('RMK');
  return at === -1 ? { body: tokens, remarks: false } : { body: tokens.slice(0, at), remarks: true };
};

// ---- METAR -----------------------------------------------------------------------

const STATION = /^[A-Z][A-Z0-9]{3}$/;
const ISSUE_TIME = /^\d{6}Z$/;

/**
 * A METAR or SPECI observation in plain English:
 * { special, facts, unknown, remarks }, or null when the text isn't a coded report.
 */
export function decodeMetar(raw) {
  const tokens = String(raw ?? '').trim().split(/\s+/);
  let special = false;
  if (tokens[0] === 'METAR' || tokens[0] === 'SPECI') special = tokens.shift() === 'SPECI';
  if (tokens[0] === 'COR' && STATION.test(tokens[1] ?? '')) tokens.splice(0, 2, tokens[1], 'COR');
  if (!STATION.test(tokens[0] ?? '') || !ISSUE_TIME.test(tokens[1] ?? '')) return null;
  const { body, remarks } = splitRemarks(tokens.slice(2));
  return { special, ...conditions(body), remarks };
}

// ---- TAF -------------------------------------------------------------------------

const MONTH_DAY = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric' });

/** A TAF day/hour/minute as "Dec 12, 10:00 UTC", in the month of `reference` (an ISO time). */
function forecastTime(day, hour, minute, reference, withZone = true) {
  const zone = withZone ? ' UTC' : '';
  const clock = `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`;
  const ref = reference && new Date(reference);
  if (!ref || Number.isNaN(ref.getTime())) return `day ${day}, ${clock}${zone}`;
  let month = ref.getUTCMonth();
  const year = ref.getUTCFullYear();
  if (day < ref.getUTCDate() - 15) month += 1;
  else if (day > ref.getUTCDate() + 15) month -= 1;
  const date = new Date(Date.UTC(year, month, day));
  return `${MONTH_DAY.format(date)}, ${clock}${zone}`;
}

const PERIOD = /^(\d{2})(\d{2})\/(\d{2})(\d{2})$/;

function span(token, reference) {
  const [, d1, h1, d2, h2] = PERIOD.exec(token);
  const start = forecastTime(Number(d1), Number(h1), 0, reference, false);
  const end = d1 === d2
    ? `${h2.padStart(2, '0')}:00 UTC`
    : forecastTime(Number(d2), Number(h2), 0, reference);
  return `between ${start} and ${end}`;
}

/**
 * A TAF forecast as a list of periods in plain English:
 * { periods: [{ when, facts, unknown }], remarks }, or null when the text isn't a coded TAF.
 * `reference` (the report's issue or valid-from time) supplies the month for the TAF's day numbers.
 */
export function decodeTaf(raw, reference = null) {
  const tokens = String(raw ?? '').trim().split(/\s+/);
  if (tokens[0] !== 'TAF') return null;
  tokens.shift();
  const flags = [];
  while (tokens[0] === 'AMD' || tokens[0] === 'COR') flags.push(tokens.shift());
  if (!STATION.test(tokens[0] ?? '') || !ISSUE_TIME.test(tokens[1] ?? '') || !PERIOD.test(tokens[2] ?? '')) return null;
  const valid = PERIOD.exec(tokens[2]);
  const { body, remarks } = splitRemarks(tokens.slice(3));

  const periods = [];
  let current = {
    when: `From ${forecastTime(Number(valid[1]), Number(valid[2]), 0, reference)}`,
    tokens: [...flags],
  };
  const close = () => periods.push(current);
  for (let i = 0; i < body.length; i += 1) {
    const token = body[i];
    const from = /^FM(\d{2})(\d{2})(\d{2})$/.exec(token);
    const prob = /^PROB(\d{2})$/.exec(token);
    if (from) {
      close();
      current = { when: `From ${forecastTime(Number(from[1]), Number(from[2]), Number(from[3]), reference)}`, tokens: [] };
    } else if ((token === 'TEMPO' || token === 'BECMG') && PERIOD.test(body[i + 1] ?? '')) {
      close();
      const lead = token === 'TEMPO' ? 'Temporarily' : 'Gradually changing';
      current = { when: `${lead}, ${span(body[i + 1], reference)}`, tokens: [] };
      i += 1;
    } else if (prob) {
      const tempo = body[i + 1] === 'TEMPO';
      const period = body[i + (tempo ? 2 : 1)];
      if (!PERIOD.test(period ?? '')) {
        current.tokens.push(token);
        continue;
      }
      close();
      const lead = `${Number(prob[1])}% chance${tempo ? ', temporarily' : ''}`;
      current = { when: `${lead}, ${span(period, reference)}`, tokens: [] };
      i += tempo ? 2 : 1;
    } else current.tokens.push(token);
  }
  close();
  return {
    periods: periods.map(({ when, tokens: groups }) => ({ when, ...conditions(groups) })),
    remarks,
  };
}

// ---- Display helpers ----------------------------------------------------------------

/** "41 min ago" for a past ISO time, or null when it can't be said. */
export function ageText(iso, now = Date.now()) {
  const then = new Date(iso).getTime();
  if (!iso || Number.isNaN(then) || then > now + 60_000) return null;
  const minutes = Math.max(0, Math.round((now - then) / 60_000));
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours} hr ${minutes % 60} min ago`.replace(' 0 min', '');
  return `${Math.floor(hours / 24)} days ago`;
}

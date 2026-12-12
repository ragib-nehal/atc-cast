export function towerName(tower) {
  const abbreviations = { INTL: 'International', RGNL: 'Regional', MUNI: 'Municipal', AFB: 'AFB', NAS: 'NAS', MCAS: 'MCAS', AAF: 'AAF', ARPT: 'Airport' };
  return tower.name.replace(/[A-Z]+/g, (word) => abbreviations[word] ?? word[0] + word.slice(1).toLowerCase());
}

/** FAA city names arrive in capitals; show them in title case and keep the state code. */
export function towerPlace(tower) {
  const city = tower.city ? tower.city.toLowerCase().replace(/(^|[\s'-])([a-z])/g, (_, gap, letter) => gap + letter.toUpperCase()) : '';
  return [city, tower.state].filter(Boolean).join(', ');
}

export function findTowers(towers, query) {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const matches = towers.filter((tower) => {
    const searchable = [tower.id, tower.icao, tower.name, towerName(tower), tower.city, tower.state, tower.stateName]
      .join(' ').toLowerCase();
    return terms.every((term) => searchable.includes(term));
  });
  if (terms.length === 1) {
    const exact = matches.findIndex((tower) => [tower.id, tower.icao].some((code) => code?.toLowerCase() === terms[0]));
    if (exact > 0) matches.unshift(...matches.splice(exact, 1));
  }
  return matches;
}

/** The code the demo server tunes a live feed to: the ICAO code, or the FAA id for the few towers without one. */
export function towerCode(tower) {
  return tower.icao || tower.id;
}

// Busy towers with LiveATC coverage, offered before anything is typed.
const MAJOR = ['KATL', 'KORD', 'KLAX', 'KDFW', 'KDEN', 'KJFK', 'KSFO', 'KBOS', 'KSEA', 'KMIA', 'KLAS', 'KPHX'];

/** Tower picker choices: matches for a query, or major towers (the current one first) for an empty one. */
export function towerChoices(towers, query, current, limit = 8) {
  if (query.trim()) return findTowers(towers, query).slice(0, limit);
  const codes = [current, ...MAJOR.filter((code) => code !== current)].filter(Boolean);
  return codes.map((code) => towers.find((tower) => towerCode(tower) === code)).filter(Boolean).slice(0, limit);
}

// FAA NASR data is published on a 28-day cycle.
const CYCLE_DAYS = 28;
const SHORT_DATE = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric' });

/**
 * Whether the tower list's FAA cycle is still the one in effect:
 * { current, value, note }, from the cycle's effective date (YYYY-MM-DD) and today.
 */
export function cycleStatus(effectiveDate, now = Date.now()) {
  const start = Date.parse(`${effectiveDate}T00:00:00Z`);
  const next = start + CYCLE_DAYS * 86_400_000;
  const from = SHORT_DATE.format(start);
  const nextText = SHORT_DATE.format(next);
  return now < next
    ? { current: true, value: 'Up to date', note: `${from} cycle, next on ${nextText}` }
    : { current: false, value: 'Update due', note: `${from} cycle, replaced on ${nextText}` };
}

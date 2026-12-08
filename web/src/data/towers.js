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

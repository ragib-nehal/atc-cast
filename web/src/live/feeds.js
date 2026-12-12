/** A feed for this airport: its own airport, or one of the airports it lists. */
export function feedFor(feeds, icao) {
  const matching = feeds.filter((f) => f.kind === 'live' && f.capture !== 'device'
    && (f.airport === icao || (f.airports || []).some((airport) => (airport.code ?? airport) === icao)));
  return matching.find((f) => f.relay) || matching[0] || null;
}

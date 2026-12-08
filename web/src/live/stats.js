// The Live tab's stat cards, from state the page already holds. Pure, for node --test.
import { transmissionAircraftList } from './flight.js';

export const OUTCOMES = ['explained', 'uncertain', 'unsupported'];

/**
 * log: newest first, as Live keeps it. Counts each transmission by its result status;
 * the last one names its first callsign only when the result identified one.
 */
export function logStats(log) {
  const counts = Object.fromEntries(OUTCOMES.map((kind) => [kind, 0]));
  for (const entry of log) {
    const status = entry.result?.status;
    if (status in counts) counts[status] += 1;
  }
  const latest = log[0];
  return {
    heard: log.length,
    counts,
    last: latest ? { at: latest.at, callsign: transmissionAircraftList(latest.result)[0] ?? null } : null,
  };
}

/** Bar widths in percent, summing to 100 when anything was counted. */
export function outcomeShares(counts) {
  const total = OUTCOMES.reduce((sum, kind) => sum + counts[kind], 0);
  return OUTCOMES.map((kind) => ({ kind, count: counts[kind], percent: total ? (counts[kind] / total) * 100 : 0 }));
}

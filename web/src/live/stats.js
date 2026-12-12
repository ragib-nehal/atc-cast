// The Live tab's stat cards, from state the page already holds. Pure, for node --test.
import { transmissionAircraftList } from './flight.js';

export const OUTCOMES = ['explained', 'uncertain', 'unsupported'];

/** How many transmissions the Conversation card keeps; older ones drop off. */
export const LOG_LIMIT = 30;

const zeroCounts = () => Object.fromEntries(OUTCOMES.map((kind) => [kind, 0]));

/** Session totals, kept apart from the capped log so the stat card counts every transmission. */
export function emptyTally() {
  return { heard: 0, counts: zeroCounts() };
}

/** A new tally with one more transmission; an unknown status counts as heard but not as an outcome. */
export function tallyAdd(tally, result) {
  const status = result?.status;
  const counts = status in tally.counts ? { ...tally.counts, [status]: tally.counts[status] + 1 } : tally.counts;
  return { heard: tally.heard + 1, counts };
}

/**
 * log: newest first, as Live keeps it. With a tally, heard and counts are the session's;
 * without one they come from the log. The last one names its first callsign only when
 * the result identified one.
 */
export function logStats(log, tally) {
  let heard = tally?.heard;
  let counts = tally?.counts;
  if (!tally) {
    counts = zeroCounts();
    for (const entry of log) {
      const status = entry.result?.status;
      if (status in counts) counts[status] += 1;
    }
    heard = log.length;
  }
  const latest = log[0];
  return {
    heard,
    counts,
    last: latest ? { at: latest.at, callsign: transmissionAircraftList(latest.result)[0] ?? null } : null,
  };
}

/** Bar widths in percent, summing to 100 when anything was counted. */
export function outcomeShares(counts) {
  const total = OUTCOMES.reduce((sum, kind) => sum + counts[kind], 0);
  return OUTCOMES.map((kind) => ({ kind, count: counts[kind], percent: total ? (counts[kind] / total) * 100 : 0 }));
}

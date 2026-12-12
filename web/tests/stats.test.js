import assert from 'node:assert/strict';
import test from 'node:test';

import { emptyTally, logStats, outcomeShares, tallyAdd } from '../src/live/stats.js';

test('the stat cards count outcomes and name the latest callsign only when identified', () => {
  const at = new Date('2026-12-07T12:00:00Z');
  const log = [
    { at, origin: 'live', result: { status: 'uncertain', callsign: null } },
    { at, origin: 'live', result: { status: 'explained', callsign: { designator: 'JBU58' } } },
    { at, origin: 'live', result: { status: 'unsupported' } },
    { at, origin: 'live', result: { status: 'something_new' } },
  ];
  const stats = logStats(log);
  assert.equal(stats.heard, 4);
  assert.deepEqual(stats.counts, { explained: 1, uncertain: 1, unsupported: 1 });
  assert.deepEqual(stats.last, { at, callsign: null });
  assert.equal(logStats(log.slice(1)).last.callsign, 'JBU58');
  assert.equal(logStats([]).last, null);
});

test('outcome shares sum to 100 and stay at 0 with nothing heard', () => {
  const shares = outcomeShares({ explained: 3, uncertain: 1, unsupported: 0 });
  assert.equal(shares.reduce((sum, s) => sum + s.percent, 0), 100);
  assert.deepEqual(outcomeShares({ explained: 0, uncertain: 0, unsupported: 0 }).map((s) => s.percent), [0, 0, 0]);
});

test('the session tally keeps counting past the 30-entry list and ignores unknown statuses', () => {
  let tally = emptyTally();
  for (let i = 0; i < 40; i += 1) tally = tallyAdd(tally, { status: 'uncertain' });
  tally = tallyAdd(tally, { status: 'explained' });
  tally = tallyAdd(tally, { status: 'something_new' });
  tally = tallyAdd(tally, null);
  assert.equal(tally.heard, 43);
  assert.deepEqual(tally.counts, { explained: 1, uncertain: 40, unsupported: 0 });
  assert.equal(emptyTally().heard, 0);

  const at = new Date('2026-12-07T12:00:00Z');
  const log = [{ at, origin: 'live', result: { status: 'explained', callsign: { designator: 'JBU58' } } }];
  const stats = logStats(log, tally);
  assert.equal(stats.heard, 43);
  assert.deepEqual(stats.counts, tally.counts);
  assert.deepEqual(stats.last, { at, callsign: 'JBU58' });
});

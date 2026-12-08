import assert from 'node:assert/strict';
import test from 'node:test';

import { landingStats } from '../src/home/stats.js';

const towers = [{ id: 'JFK' }, { id: 'LGA' }];

test('with no API, only the bundled tower count is shown', () => {
  const stats = landingStats({ towers, clips: null, feeds: null });
  assert.deepEqual(stats.map((s) => s.id), ['towers']);
  assert.equal(stats[0].value, 2);
});

test('an empty or failed clip list is hidden, never shown as zero', () => {
  for (const clips of [[], null, undefined, { error: 'x' }]) {
    assert.ok(!landingStats({ towers, clips, feeds: null }).some((s) => s.id === 'clips'));
  }
});

test('clips and live feeds appear with their real counts', () => {
  const stats = landingStats({
    towers,
    clips: [{ clip_id: 'a' }, { clip_id: 'b' }, { clip_id: 'c' }],
    feeds: [{ kind: 'live', region: 'New York', name: 'NY' }, { kind: 'simulated', name: 'Sim' }],
  });
  assert.deepEqual(stats.map((s) => [s.id, s.value]), [['towers', 2], ['clips', 3], ['feeds', 1]]);
  assert.match(stats[2].label, /New York/);
});

test('simulated and stand-in feeds are not counted as live', () => {
  const stats = landingStats({ towers, clips: null, feeds: [{ kind: 'simulated' }, { kind: 'standin' }] });
  assert.ok(!stats.some((s) => s.id === 'feeds'));
});

test('a live feed that follows the chosen tower is not labelled with one region', () => {
  const device = { kind: 'live', capture: 'device', region: 'Around KDEN', name: 'Denver KDEN (LiveATC)' };
  const [, feeds] = landingStats({ towers, clips: null, feeds: [device] });
  assert.equal(feeds.label, 'live channel, tuned to any U.S. tower');
  const relay = { kind: 'live', region: 'New York area', name: 'NY' };
  assert.equal(landingStats({ towers, clips: null, feeds: [relay] })[1].label, 'live channel: New York area');
});

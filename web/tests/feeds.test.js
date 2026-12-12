import { test } from 'node:test';
import assert from 'node:assert/strict';
import { feedFor } from '../src/live/feeds.js';

test('feedFor matches a hosted feed by its airport and a local feed by its airport list', () => {
  const feeds = [
    { id: 'device', kind: 'live', capture: 'device' },
    { id: 'kjfk-twr', kind: 'live', airport: 'KJFK' },
    { id: 'pi', kind: 'live', airports: [{ code: 'KLGA' }], relay: true },
    { id: 'sim', kind: 'simulated', airport: 'KBOS' },
  ];
  assert.equal(feedFor(feeds, 'KJFK').id, 'kjfk-twr');
  assert.equal(feedFor(feeds, 'KLGA').id, 'pi');
  assert.equal(feedFor(feeds, 'KBOS'), null);
  assert.equal(feedFor(feeds, 'KEWR'), null);
});

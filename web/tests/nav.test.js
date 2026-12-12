import assert from 'node:assert/strict';
import test from 'node:test';

import { DEFAULT_VIEW, START_VIEW, towerFromHash, usesShell, viewFromHash, VIEWS } from '../src/shell/nav.js';

test('every view is reachable from its hash', () => {
  for (const view of VIEWS) assert.equal(viewFromHash(`#${view.id}`), view.id);
});

test('an unknown or empty hash opens the landing page', () => {
  assert.equal(DEFAULT_VIEW, 'home');
  for (const hash of ['', '#', '#nope', undefined, null]) assert.equal(viewFromHash(hash), 'home');
});

test('only the landing page renders outside the sidebar shell', () => {
  assert.equal(usesShell('home'), false);
  for (const view of VIEWS.filter((v) => v.id !== 'home')) assert.equal(usesShell(view.id), true);
});

test('view labels are sentence case', () => {
  for (const { label } of VIEWS) assert.notEqual(label, label.toUpperCase());
});

test('a tower in the hash still opens its view', () => {
  assert.equal(viewFromHash('#live?tower=KDEN'), 'live');
  assert.equal(viewFromHash('#towers?tower=KDEN'), 'towers');
});

test('the tower to tune is read from the hash, uppercased', () => {
  assert.equal(towerFromHash('#live?tower=kden'), 'KDEN');
  assert.equal(towerFromHash('#live?tower=KJFK&x=1'), 'KJFK');
});

test('no tower, or a malformed one, gives null', () => {
  for (const hash of ['', '#live', '#live?tower=', '#live?tower=K<script>', '#live?tower=TOOLONGCODE', undefined, null]) {
    assert.equal(towerFromHash(hash), null);
  }
});

test('every build offers Recordings, and the app opens on it', () => {
  assert.deepEqual(VIEWS.map((v) => v.id), ['home', 'recordings', 'live', 'towers']);
  assert.equal(viewFromHash('#recordings'), 'recordings');
  assert.equal(START_VIEW, 'recordings');
});

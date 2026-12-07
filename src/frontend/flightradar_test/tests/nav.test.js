import assert from 'node:assert/strict';
import test from 'node:test';

import { DEFAULT_VIEW, usesShell, viewFromHash, VIEWS } from '../src/shell/nav.js';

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

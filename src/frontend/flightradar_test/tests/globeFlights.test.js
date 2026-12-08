import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import { easeInOut, facesCamera, legAt, resolveRoutes, ROUTES } from '../src/home/globeFlights.js';

const snapshot = JSON.parse(await readFile(new URL('../src/data/towers.json', import.meta.url), 'utf8'));
const routes = resolveRoutes(snapshot.towers);
const close = (a, b) => Math.abs(a[0] - b[0]) < 1e-6 && Math.abs(a[1] - b[1]) < 1e-6;

test('every example route runs between two towered airports in the snapshot', () => {
  assert.equal(routes.length, ROUTES.length);
  for (const route of routes) assert.ok(route.path.length > 2, `${route.from}→${route.to}`);
});

test('a leg starts at its origin and ends at its destination', () => {
  const { path } = routes[0];
  assert.ok(close(legAt(path, 0).point, path[0]));
  assert.ok(close(legAt(path, 1).point, path.at(-1)));
});

test('flown and ahead meet at the plane and cover the whole route', () => {
  const { path } = routes[1];
  const { point, flown, ahead } = legAt(path, 0.37);
  assert.ok(close(flown[0], path[0]) && close(ahead.at(-1), path.at(-1)));
  assert.ok(close(flown.at(-1), point) && close(ahead[0], point));
});

test('easing stays in 0–1 and never goes backwards', () => {
  let last = -1;
  for (let i = 0; i <= 20; i += 1) {
    const v = easeInOut(i / 20);
    assert.ok(v >= last && v >= 0 && v <= 1);
    last = v;
  }
});

test('a point faces the camera at the centre, not on the far side', () => {
  assert.equal(facesCamera([34, -96], [34, -96]), true);
  assert.equal(facesCamera([-34, 84], [34, -96]), false);
});

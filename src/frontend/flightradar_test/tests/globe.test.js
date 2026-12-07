import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import {
  boxBounds, DETAIL_FROM, globeStyle, pointCollection, spinStep, withDetail,
} from '../src/map/globe.js';

const land = JSON.parse(await readFile(new URL('../src/data/landDots.json', import.meta.url), 'utf8'));

test('the land dots are a pinned, compact Natural Earth sample', () => {
  assert.match(land.sourceSha256, /^[0-9a-f]{64}$/);
  assert.ok(land.dots.length > 5000 && land.dots.length < 12000);
  for (const [lng, lat] of land.dots) assert.ok(Math.abs(lng) <= 180 && Math.abs(lat) <= 90);
  // New York is on land; the middle of the Atlantic is not.
  const near = (lng, lat) => land.dots.some(([x, y]) => Math.abs(x - lng) < 1.3 && Math.abs(y - lat) < 1.3);
  assert.ok(near(-74, 40.7));
  assert.ok(!near(-40, 30));
});

test('points skip items without coordinates and keep their ids', () => {
  const collection = pointCollection([{ id: 'JFK', lng: -73.8, lat: 40.6 }, { id: 'X', lng: null, lat: 1 }]);
  assert.equal(collection.features.length, 1);
  assert.equal(collection.features[0].properties.id, 'JFK');
  assert.deepEqual(collection.features[0].geometry.coordinates, [-73.8, 40.6]);
});

test('the globe style is self-contained: no tiles, a globe projection', () => {
  const style = globeStyle({ dots: [[0, 0]], points: [] });
  assert.equal(style.projection.type, 'globe');
  assert.ok(Object.values(style.sources).every((source) => source.type === 'geojson'));
  assert.deepEqual(style.layers.map((layer) => layer.id), ['sphere', 'land-dots', 'points-halo', 'points']);
});

test('the detail style puts the basemap under the dots and only when zoomed in', () => {
  const detail = {
    version: 8, glyphs: 'g', sources: { openmaptiles: { type: 'vector' } },
    layers: [
      { id: 'background', type: 'background' },
      { id: 'water', type: 'fill', source: 'openmaptiles' },
      { id: 'label_city', type: 'symbol', source: 'openmaptiles', minzoom: 8 },
    ],
  };
  const style = withDetail(globeStyle({ dots: [] }), detail);
  assert.equal(style.projection.type, 'globe');
  assert.equal(style.glyphs, 'g');
  assert.ok(style.sources.openmaptiles && style.sources['land-dots']);
  const ids = style.layers.map((layer) => layer.id);
  assert.deepEqual(ids, ['sphere', 'water', 'label_city', 'land-dots', 'points-halo', 'points']);
  assert.equal(style.layers[1].minzoom, DETAIL_FROM);
  assert.equal(style.layers[2].minzoom, 8);
});

test('feed boxes become MapLibre bounds and the spin wraps the dateline', () => {
  assert.deepEqual(boxBounds([40, -75, 41.5, -72.5]), [[-75, 40], [-72.5, 41.5]]);
  const [lng, lat] = spinStep([-179.5, 20], 1);
  assert.ok(lng > 170 && lng < 180);
  assert.equal(lat, 20);
});

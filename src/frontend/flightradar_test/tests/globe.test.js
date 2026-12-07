import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import {
  boxBounds, DETAIL_FROM, fitZoom, globeRadius, globeStyle, HEX_ICON, HEX_PX, hexIconSize, pointCollection, spinStep, withDetail,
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

test('land is drawn as hexagon icons over a clear sphere, so the CSS sphere shows through', () => {
  const style = globeStyle({ dots: [], points: [] });
  const land = style.layers.find((layer) => layer.id === 'land-dots');
  assert.equal(land.type, 'symbol');
  assert.equal(land.layout['icon-image'], HEX_ICON);
  assert.equal(land.layout['icon-allow-overlap'], true);
  assert.match(style.layers[0].paint['background-color'], /rgba\(.*,\s*0\)$/);
});

test('the honeycomb hexagons nearly touch at every zoom', () => {
  // At zoom 0 the gap between dots 1.2 degrees apart is the globe radius times the angle.
  const gap = globeRadius(0) * (1.2 * Math.PI / 180);
  const hex = hexIconSize(1.2) * HEX_PX;
  assert.ok(hex / gap > 0.85 && hex / gap < 1.1, (hex / gap).toFixed(2));
  const size = globeStyle({ dots: [] }).layers[1].layout['icon-size'];
  assert.deepEqual(size.slice(0, 2), ['interpolate', ['exponential', 2]]);
});

test('the sphere disc and the fitted globe agree on size', () => {
  // fitZoom sizes the globe to 92% of the box; the disc's diameter must match.
  const zoom = fitZoom(600);
  assert.ok(Math.abs(globeRadius(zoom) * 2 - 600 * 0.92) < 2);
});

test('the land dots form a honeycomb: neighbouring rows are offset by half a column', () => {
  const rows = new Map();
  for (const [lng, lat] of land.dots) rows.set(lat, [...(rows.get(lat) ?? []), lng]);
  const lats = [...rows.keys()].sort((a, b) => a - b);
  const near0 = lats.filter((lat) => Math.abs(lat) < 3);
  assert.ok(near0.length >= 2);
  const gaps = near0.map((lat) => { const l = rows.get(lat).sort((a, b) => a - b); return ((l[0] % 1.2) + 1.2) % 1.2; });
  assert.ok(Math.abs(Math.abs(gaps[0] - gaps[1]) - 0.6) < 0.05, gaps.join(' '));
});

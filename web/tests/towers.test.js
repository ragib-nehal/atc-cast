import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import { cycleStatus, findTowers, towerChoices, towerCode } from '../src/data/towers.js';
import { regionBounds } from '../src/map/mapStyle.js';
import { REGIONS } from '../src/map/regions.js';

const { towers } = JSON.parse(await readFile(new URL('../src/data/towers.json', import.meta.url), 'utf8'));

test('the FAA snapshot has unique tower IDs and valid coordinates in every region', () => {
  assert.ok(towers.length >= 500);
  assert.equal(new Set(towers.map((tower) => tower.id)).size, towers.length);
  for (const { id, name, position: [lat, lon] } of towers) {
    assert.ok(id && name);
    assert.ok(Number.isFinite(lat) && Math.abs(lat) <= 90);
    assert.ok(Number.isFinite(lon) && Math.abs(lon) <= 180);
  }
  for (const { label, bounds: [[south, west], [north, east]] } of REGIONS) {
    assert.ok(towers.some(({ position: [lat, lon] }) =>
      lat >= south && lat <= north && lon >= west && lon <= east,
    ), `No markers in the ${label} map view`);
  }
});

test('the directory searches identifiers, names, cities and state names', () => {
  assert.equal(findTowers(towers, '  kjfk ')[0].id, 'JFK');
  assert.equal(findTowers(towers, 'JFK')[0].id, 'JFK');
  assert.ok(findTowers(towers, 'kennedy international').some(({ id }) => id === 'JFK'));
  assert.ok(findTowers(towers, 'new york').some(({ id }) => id === 'LGA'));
  assert.ok(findTowers(towers, 'california').some(({ id }) => id === 'SFO'));
  assert.deepEqual(findTowers(towers, 'no matching airport xyz'), []);
});

test('tower places read in title case and keep the state code', async () => {
  const { towerPlace } = await import('../src/data/towers.js');
  assert.equal(towerPlace({ city: 'NEW YORK', state: 'NY' }), 'New York, NY');
  assert.equal(towerPlace({ city: "COEUR D'ALENE", state: 'ID' }), "Coeur D'Alene, ID");
  assert.equal(towerPlace({ city: 'WINSTON-SALEM', state: 'NC' }), 'Winston-Salem, NC');
  assert.equal(towerPlace({ state: 'GU' }), 'GU');
});

test('military-only fields are left out and joint-use airports stay', () => {
  const ids = new Set(towers.map((tower) => tower.id));
  for (const military of ['BAB', 'NZY', 'LSV']) assert.ok(!ids.has(military), `${military} should be dropped`);
  for (const civil of ['JFK', 'LGA', 'EWR', 'CHS']) assert.ok(ids.has(civil), `${civil} should stay`);
});

test('MapLibre region bounds put longitude first', () => {
  const [[west, south], [east, north]] = regionBounds(REGIONS[0]);
  assert.ok(west < east && south < north && west < -100);
});

test('a tower is tuned by its ICAO code, or its FAA id when it has none', () => {
  assert.equal(towerCode({ id: 'BOS', icao: 'KBOS' }), 'KBOS');
  assert.equal(towerCode({ id: 'X12', icao: '' }), 'X12');
});

test('an empty tower search offers major towers, the current one first', async () => {
  const { towers } = JSON.parse(await readFile(new URL('../src/data/towers.json', import.meta.url), 'utf8'));
  const empty = towerChoices(towers, '', 'KBOS').map(towerCode);
  assert.equal(empty.length, 8);
  assert.equal(empty[0], 'KBOS');
  assert.ok(empty.includes('KATL') && empty.includes('KORD'));
  assert.deepEqual(towerChoices(towers, 'boston logan', 'KJFK').map(towerCode), ['KBOS']);
});

test('the FAA cycle reads as up to date until the next 28-day cycle starts', () => {
  const at = (iso) => cycleStatus('2026-11-26', Date.parse(iso));
  assert.deepEqual(at('2026-12-12T08:00:00Z'), { current: true, value: 'Up to date', note: 'Nov 26 cycle, next on Dec 24' });
  assert.equal(at('2026-12-23T23:59:59Z').current, true);
  assert.deepEqual(at('2026-12-24T00:00:00Z'), { current: false, value: 'Update due', note: 'Nov 26 cycle, replaced on Dec 24' });
});

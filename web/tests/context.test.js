import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import {
  advisoriesFor, AIRCRAFT_AREA, aircraftFor, distanceNm, emptyAdvisoryText, emptyWeatherText, layerTags, LIVE_CONTEXT_PATH,
  loadContext, readContext, SAVED_CONTEXT_PATH, weatherFor,
} from '../src/airport-context/client.js';

// The synthetic fixture shared with the Python schema tests.
const saved = JSON.parse(await readFile(new URL('../../data/samples/app/context.json', import.meta.url), 'utf8'));
const copy = () => structuredClone(saved);

function fakeFetch(routes) {
  const calls = [];
  const impl = async (url) => {
    calls.push(url);
    const route = routes[url];
    if (route instanceof Error) throw route;
    if (!route) return { ok: false, status: 404, json: async () => ({}) };
    return { ok: route.status === undefined || route.status < 400, status: route.status ?? 200, json: async () => route.body };
  };
  return { impl, calls };
}

test('a valid context document reads with every layer intact', () => {
  const context = readContext(copy());
  for (const name of ['advisories', 'weather', 'aircraft']) {
    assert.equal(context[name].state, saved[name].state);
    assert.equal(context[name].items.length, saved[name].items.length);
  }
  assert.equal(context.origin, 'saved');
});

test('a contract violation in one layer marks only that layer invalid', () => {
  const doc = copy();
  doc.weather.items[0].report_url = 'http://insecure.example/report';
  const context = readContext(doc);
  assert.equal(context.weather.state, 'invalid');
  assert.match(context.weather.message, /report_url/);
  assert.equal(context.advisories.state, saved.advisories.state);
  assert.equal(context.aircraft.state, saved.aircraft.state);
});

test('an unavailable layer that still lists items is rejected, and a wrong envelope fails the document', () => {
  const doc = copy();
  doc.advisories.state = 'unavailable';
  assert.equal(readContext(doc).advisories.state, 'invalid');
  assert.throws(() => readContext({ ...copy(), schema_version: 2 }), /schema_version/);
});

test('local times and missing retrieval times are contract violations', () => {
  const doc = copy();
  doc.advisories.retrieved_at = '2026-11-27T09:00:00-05:00';
  doc.aircraft.retrieved_at = null;
  const context = readContext(doc);
  assert.equal(context.advisories.state, 'invalid');
  assert.equal(context.aircraft.state, 'invalid');
});

test('with live mode off the saved file is read and the service is never asked', async () => {
  const { impl, calls } = fakeFetch({ [`/${SAVED_CONTEXT_PATH}`]: { body: copy() } });
  const context = await loadContext({ live: false, fetchImpl: impl });
  assert.deepEqual(calls, [`/${SAVED_CONTEXT_PATH}`]);
  assert.equal(context.origin, 'saved');
  assert.equal(context.liveError, null);
});

test('service down: the saved snapshot is shown with the reason, and the next good poll recovers', async () => {
  const down = fakeFetch({ [`/${LIVE_CONTEXT_PATH}`]: new Error('connection refused'), [`/${SAVED_CONTEXT_PATH}`]: { body: copy() } });
  const fallback = await loadContext({ live: true, fetchImpl: down.impl });
  assert.equal(fallback.origin, 'saved');
  assert.equal(fallback.liveError, 'connection refused');

  const failing = fakeFetch({ [`/${LIVE_CONTEXT_PATH}`]: { status: 503, body: {} }, [`/${SAVED_CONTEXT_PATH}`]: { body: copy() } });
  assert.match((await loadContext({ live: true, fetchImpl: failing.impl })).liveError, /HTTP 503/);

  const broken = fakeFetch({ [`/${LIVE_CONTEXT_PATH}`]: { body: { schema_version: 9 } }, [`/${SAVED_CONTEXT_PATH}`]: { body: copy() } });
  assert.match((await loadContext({ live: true, fetchImpl: broken.impl })).liveError, /schema_version/);

  const up = fakeFetch({ [`/${LIVE_CONTEXT_PATH}`]: { body: copy() } });
  const live = await loadContext({ live: true, fetchImpl: up.impl });
  assert.equal(live.origin, 'live');
  assert.equal(live.liveError, null);
  assert.deepEqual(up.calls, [`/${LIVE_CONTEXT_PATH}`]);
});

test('notices match a tower by FAA code and weather by ICAO station', () => {
  const layer = (items) => ({ state: 'available', items });
  const advisories = layer([
    { event_id: 'a', airport_id: null, airport_code: 'JFK' },
    { event_id: 'b', airport_id: '3622', airport_code: 'LGA' },
  ]);
  const weather = layer([
    { report_id: 'm', airport_id: null, station_or_area: 'KJFK' },
    { report_id: 'n', airport_id: null, station_or_area: 'KEWR' },
  ]);
  const jfk = { faaCode: 'JFK', icao: 'KJFK' };
  assert.deepEqual(advisoriesFor(advisories, jfk).map((a) => a.event_id), ['a']);
  assert.deepEqual(weatherFor(weather, jfk).map((w) => w.report_id), ['m']);
  // The service's OurAirports airport_id matches as well.
  assert.deepEqual(advisoriesFor(advisories, { airportId: '3622' }).map((a) => a.event_id), ['b']);
  // Unreadable or unavailable layers contribute nothing.
  assert.deepEqual(advisoriesFor({ state: 'invalid', message: 'x' }, jfk), []);
});

test('an empty notice list never reads as normal operations', () => {
  for (const origin of ['live', 'saved']) {
    assert.match(emptyAdvisoryText(origin), /doesn’t confirm normal operations/);
  }
});

test('an empty weather list names its coverage, except on an illustrative sample', () => {
  const coverage = 'NYC area: KJFK, KLGA';
  for (const origin of ['live', 'saved']) {
    const text = emptyWeatherText(origin, coverage, false);
    assert.match(text, /has no report for this airport\. It only covers NYC area: KJFK, KLGA\.$/);
  }
  const sample = emptyWeatherText('saved', 'Illustrative fixture; not real weather', true);
  assert.equal(sample, 'The saved weather list has no report for this airport.');
  assert.doesNotMatch(sample, /covers|fixture/i);
});

test('a layer shows one sample tag, or its age, never both', () => {
  const layer = (state, isIllustrative) => ({ state, is_illustrative: isIllustrative });
  assert.deepEqual(layerTags(layer('stale', true), 'saved'), [{ kind: 'sample', label: 'Illustrative sample' }]);
  assert.deepEqual(layerTags(layer('available', true), 'live'), [{ kind: 'sample', label: 'Illustrative sample' }]);
  assert.deepEqual(layerTags(layer('stale', false), 'live'), [{ kind: 'stale', label: 'Last good update' }]);
  assert.deepEqual(layerTags(layer('stale', false), 'saved'), [{ kind: 'stale', label: 'Older saved snapshot' }]);
  assert.deepEqual(layerTags(layer('available', false), 'saved'), []);
});

// JFK, LAX and Teterboro airport reference points.
const JFK = { faaCode: 'JFK', icao: 'KJFK', latitude: 40.6399, longitude: -73.7787 };
const LAX = { faaCode: 'LAX', icao: 'KLAX', latitude: 33.9425, longitude: -118.4081 };

test('the aircraft area matches the point and radius the context service asks adsb.lol about', async () => {
  const service = await readFile(new URL('../../src/atc_api/main.py', import.meta.url), 'utf8');
  const [, lat, lon, radius] = service.match(/"nyc":\s*\{[^}]*"point":\s*\(([-\d.]+),\s*([-\d.]+),\s*(\d+)\)/);
  assert.deepEqual(AIRCRAFT_AREA, { latitude: Number(lat), longitude: Number(lon), radiusNm: Number(radius) });
});

test('aircraft show only for towers inside the area the source covers, nearest first', () => {
  const layer = readContext(copy()).aircraft;
  // Outside the area the section is left out, never shown as "no aircraft".
  assert.equal(aircraftFor(layer, LAX), null);
  assert.equal(aircraftFor(layer, { faaCode: 'JFK' }), null);
  const near = aircraftFor({ ...layer, items: [
    { ...layer.items[0], aircraft_id: 'far', latitude: 40.9, longitude: -74.1 },
    { ...layer.items[0], aircraft_id: 'near', latitude: 40.64, longitude: -73.78 },
  ] }, JFK);
  assert.deepEqual(near.map((a) => a.aircraft_id), ['near', 'far']);
  assert.ok(near[0].distance_nm < 1);
  // In the area, an unavailable or invalid layer lists nothing rather than guessing.
  assert.deepEqual(aircraftFor({ state: 'unavailable', items: [] }, JFK), []);
  assert.deepEqual(aircraftFor({ state: 'invalid', message: 'x' }, JFK), []);
});

test('distances are great-circle nautical miles', () => {
  // JFK to LAX is about 2,145 NM.
  assert.ok(Math.abs(distanceNm(JFK, LAX) - 2145) < 10);
});

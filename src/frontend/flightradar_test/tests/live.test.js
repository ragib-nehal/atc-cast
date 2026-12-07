import assert from 'node:assert/strict';
import test from 'node:test';

import {
  MAX_ESTIMATE_S, activeHeard, distanceKm, estimatePosition, foldRepeats, greatCircle, heardAircraft, linkedTransmissions, routeCheck, verticalLabel,
} from '../src/live/flight.js';
import { pcmToFloat } from '../src/live/pcmPlayer.js';

const eastbound = { latitude: 50, longitude: 14, time_position: 1000, velocity_ms: 200, true_track_deg: 90, on_ground: false };

test('positions move along the reported track and stop at the estimate cap', () => {
  const [lat, lon] = estimatePosition(eastbound, 1010);
  assert.ok(Math.abs(lat - 50) < 1e-9);
  assert.ok(lon > 14);
  assert.ok(Math.abs(distanceKm([50, 14], [lat, lon]) - 2) < 0.05);
  assert.deepEqual(estimatePosition(eastbound, 1000 + MAX_ESTIMATE_S + 600), estimatePosition(eastbound, 1000 + MAX_ESTIMATE_S));
  assert.deepEqual(estimatePosition({ ...eastbound, on_ground: true }, 1010), [50, 14]);
  assert.deepEqual(estimatePosition({ ...eastbound, velocity_ms: null }, 1010), [50, 14]);
  assert.deepEqual(estimatePosition(eastbound, 1010, true), [50, 14]);
});

test('great circles start and end at the given airports', () => {
  const path = greatCircle([51.47, -0.45], [26.27, 50.63]);
  assert.deepEqual(path[0].map((v) => v.toFixed(4)), ['51.4700', '-0.4500']);
  assert.deepEqual(path.at(-1).map((v) => v.toFixed(4)), ['26.2700', '50.6300']);
});

test('only live transmissions whose identified callsign exactly matches are linked', () => {
  const explained = (designator, origin = 'live') => ({ origin, result: { status: 'explained', callsign: { designator } } });
  const named = { origin: 'live', result: { status: 'uncertain', callsign: null, direction: { aircraft: 'DAL412' } } };
  const log = [explained('DAL412'), explained('DAL412', 'standin'), explained('DAL412', 'simulated_live'),
    explained('DAL4120'), { origin: 'live', result: { status: 'uncertain', callsign: null } }, named];
  assert.equal(linkedTransmissions(log, { callsign: 'DAL412  ' }).length, 2);
  assert.equal(linkedTransmissions(log, { callsign: null }).length, 0);
});

test('the planned origin is checked against the first flown position', () => {
  const track = { status: 'ok', path: [{ latitude: 51.47, longitude: -0.46 }] };
  assert.deepEqual(routeCheck(track, { latitude: 51.4706, longitude: -0.4619 }), { km: 0, matches: true });
  assert.equal(routeCheck(track, { latitude: 40.64, longitude: -73.78 }).matches, false);
  assert.equal(routeCheck({ status: 'not_found' }, { latitude: 1, longitude: 1 }), null);
});

test('vertical rate reads as words', () => {
  assert.equal(verticalLabel(null), 'Not reported');
  assert.equal(verticalLabel(0.4), 'Level');
  assert.equal(verticalLabel(-5.1), 'Descending 1000 ft/min');
});

test('recognizer loops are folded for display only', () => {
  const loop = `Kennedy Tower, runway 22 left, ${'32 right, '.repeat(40)}32`;
  const { text, folded } = foldRepeats(loop);
  assert.ok(folded);
  assert.equal(text, 'Kennedy Tower, runway 22 left, 32 right [repeated 40 times], 32');
  assert.deepEqual(foldRepeats('Delta 231, cross 22 right, cross 22 right.'), { text: 'Delta 231, cross 22 right, cross 22 right.', folded: false });
});

test('live PCM bytes become float samples, little-endian', () => {
  const samples = pcmToFloat(new Uint8Array([0x00, 0x40, 0x00, 0xc0, 0xff, 0x7f, 0x01]));
  assert.deepEqual(Array.from(samples), [0.5, -0.5, 32767 / 32768]);
});

test('heard callsigns pick out only aircraft whose broadcast callsign matches exactly', () => {
  const aircraft = [
    { icao24: 'a1', callsign: 'DAL412  ' }, { icao24: 'a2', callsign: 'dal 412' }, { icao24: 'a3', callsign: 'DAL4120' },
    { icao24: 'a4', callsign: null }, { icao24: 'a5', callsign: 'JBU615' },
  ];
  assert.deepEqual(heardAircraft(['DAL412'], aircraft), ['a1', 'a2']);
  assert.deepEqual(heardAircraft(['DAL41'], aircraft), []);
  assert.deepEqual(heardAircraft([], aircraft), []);
  assert.deepEqual(heardAircraft(['JBU615', 'DAL412'], aircraft).sort(), ['a1', 'a2', 'a5']);
});

test('heard routes expire, come newest first, and are capped', () => {
  const heard = { old: 900, a: 1100, b: 1300, c: 1200 };
  assert.deepEqual(activeHeard(heard, 1000), ['b', 'c', 'a']);
  assert.deepEqual(activeHeard(heard, 1000, 2), ['b', 'c']);
  assert.deepEqual(activeHeard(heard, 1400), []);
});

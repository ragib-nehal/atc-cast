import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import { ageText, decodeMetar, decodeTaf, windDirectionName } from '../src/airport-context/weather.js';

// Real reports from the Aviation Weather Center, Dec 12, 2026.
const JFK_METAR = 'METAR KJFK 120651Z 29012G19KT 10SM FEW035 SCT080 SCT250 06/M01 A2998 RMK AO2 SLP151 T00611006 $';
const JFK_TAF = 'TAF KJFK 120533Z 1206/1312 30015KT P6SM FEW060 FEW100 SCT250 FM121000 30013KT P6SM FEW250 '
  + 'FM121800 28011KT P6SM FEW250 FM130100 25007KT P6SM FEW250 FM130600 VRB05KT P6SM SCT250';

const fact = (facts, label) => facts.find((f) => f.label === label)?.text;

test('a real METAR reads in plain English with every number kept', () => {
  const metar = decodeMetar(JFK_METAR);
  assert.equal(metar.special, false);
  assert.equal(metar.remarks, true);
  assert.deepEqual(metar.unknown, []);
  assert.equal(fact(metar.facts, 'Wind'), 'From the west-northwest (290°) at 12 knots, gusts to 19 knots');
  assert.equal(fact(metar.facts, 'Visibility'), '10 statute miles');
  assert.equal(fact(metar.facts, 'Clouds'),
    'A few clouds at 3,500 ft, scattered clouds at 8,000 ft, scattered clouds at 25,000 ft. Heights are above the airport');
  assert.equal(fact(metar.facts, 'Temperature'), '6 °C (43 °F), dew point −1 °C (30 °F)');
  assert.equal(fact(metar.facts, 'Pressure'), '29.98 inHg');
  // Each fact keeps the code it came from.
  assert.equal(metar.facts.find((f) => f.label === 'Wind').code, '29012G19KT');
});

test('a real TAF becomes dated periods', () => {
  const taf = decodeTaf(JFK_TAF, '2026-12-12T05:33:00Z');
  assert.deepEqual(taf.periods.map((p) => p.when), [
    'From Dec 12, 06:00 UTC', 'From Dec 12, 10:00 UTC', 'From Dec 12, 18:00 UTC', 'From Dec 13, 01:00 UTC', 'From Dec 13, 06:00 UTC',
  ]);
  assert.equal(fact(taf.periods[0].facts, 'Wind'), 'From the west-northwest (300°) at 15 knots');
  assert.equal(fact(taf.periods[0].facts, 'Visibility'), 'More than 6 statute miles');
  assert.equal(fact(taf.periods[4].facts, 'Wind'), 'Variable direction at 5 knots');
  assert.ok(taf.periods.every((p) => p.unknown.length === 0));
});

test('TEMPO, BECMG, PROB and AMD periods say what kind of change they are', () => {
  const taf = decodeTaf('TAF AMD KATL 121720Z 1218/1324 18010KT P6SM BKN040 TEMPO 1220/1223 3SM -SHRA '
    + 'PROB30 1302/1306 1SM +TSRA OVC010CB BECMG 1310/1312 VRB03KT NSW PROB40 TEMPO 1314/1316 BR', '2026-12-12T17:20:00Z');
  assert.deepEqual(taf.periods.map((p) => p.when), [
    'From Dec 12, 18:00 UTC',
    'Temporarily, between Dec 12, 20:00 and 23:00 UTC',
    '30% chance, between Dec 13, 02:00 and 06:00 UTC',
    'Gradually changing, between Dec 13, 10:00 and 12:00 UTC',
    '40% chance, temporarily, between Dec 13, 14:00 and 16:00 UTC',
  ]);
  assert.equal(fact(taf.periods[0].facts, 'Report'), 'Amended forecast');
  assert.equal(fact(taf.periods[1].facts, 'Weather'), 'Light rain showers');
  assert.equal(fact(taf.periods[2].facts, 'Weather'), 'Thunderstorm with heavy rain');
  assert.equal(fact(taf.periods[2].facts, 'Clouds'), 'Overcast at 1,000 ft (thunderstorm clouds). Heights are above the airport');
  assert.equal(fact(taf.periods[3].facts, 'Weather'), 'No significant weather');
  assert.equal(fact(taf.periods[4].facts, 'Weather'), 'Mist');
});

test('a TAF day number before the reference day rolls into the next month', () => {
  const taf = decodeTaf('TAF KSFO 311740Z 3118/0124 27012KT P6SM SKC FM010600 VRB03KT P6SM SKC', '2026-12-31T17:40:00Z');
  assert.equal(taf.periods[1].when, 'From Jan 1, 06:00 UTC');
});

test('wind: calm, variable, a varying range and metres per second', () => {
  const winds = (body) => fact(decodeMetar(`KORD 121856Z ${body}`).facts, 'Wind');
  assert.equal(winds('00000KT'), 'Calm');
  assert.equal(winds('VRB04KT'), 'Variable direction at 4 knots');
  assert.equal(winds('28015G25KT 250V310'), 'From the west (280°) at 15 knots, gusts to 25 knots, varying between 250° and 310°');
  assert.equal(winds('36005MPS'), 'From the north (360°) at 5 metres per second');
  assert.equal(windDirectionName(0), 'north');
  assert.equal(windDirectionName(349), 'north');
  assert.equal(windDirectionName(135), 'southeast');
});

test('visibility: whole, fractional, mixed, more than, less than and metric', () => {
  const vis = (body) => fact(decodeMetar(`EGLL 121850Z 27010KT ${body}`).facts, 'Visibility');
  assert.equal(vis('P6SM'), 'More than 6 statute miles');
  assert.equal(vis('1SM'), '1 statute mile');
  assert.equal(vis('1/2SM'), '1/2 statute mile');
  assert.equal(vis('1 1/2SM'), '1 1/2 statute miles');
  assert.equal(vis('M1/4SM'), 'Less than 1/4 statute mile');
  assert.equal(vis('9999'), '10 kilometres or more');
  assert.equal(vis('0800'), '800 metres');
});

test('weather: intensity, descriptors and nearby', () => {
  const wx = (body) => fact(decodeMetar(`KBOS 121854Z 01010KT 2SM ${body}`).facts, 'Weather');
  assert.equal(wx('-TSRA'), 'Thunderstorm with light rain');
  assert.equal(wx('+SN'), 'Heavy snow');
  assert.equal(wx('VCSH'), 'Showers nearby');
  assert.equal(wx('FZFG'), 'Freezing fog');
  assert.equal(wx('-FZRA BR'), 'Light freezing rain, mist');
  assert.equal(wx('+FC'), 'Tornado or waterspout');
});

test('clouds: layers, thunderstorm clouds, vertical visibility and clear sky', () => {
  const sky = (body) => fact(decodeMetar(`KSEA 121853Z 18008KT 1SM ${body}`).facts, 'Clouds');
  assert.equal(sky('OVC008CB'), 'Overcast at 800 ft (thunderstorm clouds). Heights are above the airport');
  assert.equal(sky('BKN020TCU'), 'Mostly cloudy (broken) at 2,000 ft (towering clouds). Heights are above the airport');
  assert.equal(sky('VV002'), 'Sky hidden, vertical visibility 200 ft. Heights are above the airport');
  assert.equal(sky('CLR'), 'No clouds below 12,000 ft');
  assert.equal(sky('SKC'), 'Clear sky');
});

test('temperature below zero, hPa pressure, runway visibility and report flags', () => {
  const metar = decodeMetar('SPECI KDEN 121853Z AUTO COR 33012KT 1/4SM R35L/1200V2000FT +SN VV004 M12/M15 Q1009 RMK AO2');
  assert.equal(metar.special, true);
  assert.equal(fact(metar.facts, 'Report'), 'Automated station, no observer; Corrected report');
  assert.equal(fact(metar.facts, 'Temperature'), '−12 °C (10 °F), dew point −15 °C (5 °F)');
  assert.equal(fact(metar.facts, 'Pressure'), '1009 hPa');
  assert.equal(fact(metar.facts, 'Runway visibility'), 'Runway 35L: 1,200 to 2,000 ft');
  assert.deepEqual(metar.unknown, []);
});

test('unknown parts are listed, not guessed, and remarks are left alone', () => {
  const metar = decodeMetar('KJFK 121851Z 29012KT 10SM FEW/// XYZZY 06/M01 A2998 RMK AO2 PK WND 29028/1820');
  assert.deepEqual(metar.unknown, ['FEW///', 'XYZZY']);
  assert.equal(metar.remarks, true);
  assert.equal(metar.facts.some((f) => /PK|1820/.test(f.code)), false);
});

test('text that is not a coded report is not decoded', () => {
  assert.equal(decodeMetar('Synthetic observation: wind 270 at 10 knots, visibility 10 miles.'), null);
  assert.equal(decodeTaf('Synthetic forecast: wind 280 at 12 knots.'), null);
  assert.equal(decodeMetar(''), null);
  assert.equal(decodeTaf(null), null);
});

test('the saved sample reports go through the decoder without errors', async () => {
  const saved = JSON.parse(await readFile(new URL('../../data/samples/app/context.json', import.meta.url), 'utf8'));
  for (const report of saved.weather.items) {
    assert.doesNotThrow(() => (report.kind === 'TAF' ? decodeTaf(report.summary, report.issued_at) : decodeMetar(report.summary)));
  }
});

test('age of an observation', () => {
  const now = Date.parse('2026-12-12T07:32:00Z');
  assert.equal(ageText('2026-12-12T06:51:00Z', now), '41 min ago');
  assert.equal(ageText('2026-12-12T07:31:50Z', now), 'just now');
  assert.equal(ageText('2026-12-12T05:32:00Z', now), '2 hr ago');
  assert.equal(ageText('2026-12-12T05:00:00Z', now), '2 hr 32 min ago');
  assert.equal(ageText('2026-12-12T09:00:00Z', now), null);
  assert.equal(ageText(null, now), null);
});

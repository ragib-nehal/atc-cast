import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

import { cachedLayer, retryAfterSeconds, UpstreamError, upstreamText, USER_AGENT } from '../worker/cache.js';
import { FAA_URL, handle } from '../worker/context.js';
import { parseFaa, parseWeather } from '../worker/providers.js';
import { parseXml } from '../worker/xml.js';
import { readContext } from '../src/airport-context/client.js';

const samples = new URL('../../data/samples/app/providers/', import.meta.url);
const sample = (name) => readFile(new URL(name, samples), 'utf8');
// The Python parsers' output for the same samples. After changing src/atc_context/providers.py,
// regenerate it with `PYTHONPATH=src python3 web/tools/provider_parity.py` and port the change.
const expected = JSON.parse(await readFile(new URL('./fixtures/providers.expected.json', import.meta.url), 'utf8'));

// ---- Parsers: the same items as the Python service ---------------------------

test('the FAA parser matches the Python parser on the saved feeds, event ids included', async () => {
  for (const name of ['nas_status.xml', 'nas_status.empty.xml']) {
    assert.deepEqual(await parseFaa(await sample(name)), expected[name], name);
  }
});

test('the weather parser matches the Python parser on the saved METAR and TAF', async () => {
  assert.deepEqual(parseWeather(JSON.parse(await sample('awc_weather.json'))), expected['awc_weather.json']);
});

test('a closure keeps its NOTAM times only when the published text agrees', async () => {
  const { items } = await parseFaa(await sample('nas_status.xml'));
  const closure = items.find((item) => item.event_type === 'airport_closure' && item.airport_code === 'HZC');
  assert.equal(closure.starts_at, '2026-11-26T12:48:00Z');
  assert.equal(closure.ends_at, '2027-12-29T18:00:00Z');
  assert.equal(items.some((item) => item.event_type === 'airport_closure' && item.airport_code === 'ZZ02'), false);
});

test('entity declarations and malformed XML fail the refresh instead of becoming items', async () => {
  await assert.rejects(parseFaa('<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>'), /entity declarations/);
  await assert.rejects(parseFaa('<AIRPORT_STATUS_INFORMATION><Delay_type></AIRPORT_STATUS_INFORMATION>'), /mismatched/);
  await assert.rejects(parseFaa('not xml'), /XML/);
  await assert.rejects(parseFaa('<a>&bogus;</a>'), /unknown XML entity/);
});

test('the XML reader follows ElementTree: text before the first child, attributes, escapes', () => {
  const root = parseXml('<?xml version="1.0"?><a>lead<b k="x &amp; y">one &lt;two&gt;</b>tail</a>');
  assert.equal(root.text, 'lead');
  assert.equal(root.children[0].attrs.k, 'x & y');
  assert.equal(root.children[0].text, 'one <two>');
});

test('weather that is not a list, or rows without a station, are counted as rejected', () => {
  assert.deepEqual(parseWeather({}), { items: [], rejected: 1 });
  assert.deepEqual(parseWeather([{ metarType: 'METAR', rawOb: 'X', obsTime: 1 }, null]), { items: [], rejected: 2 });
});

// ---- Upstream requests ---------------------------------------------------------

test('upstream requests send only the generic User-Agent and read 204 as an empty list', async () => {
  let headers;
  const text = await upstreamText('https://aviationweather.gov/x', {
    fetchImpl: async (url, init) => { headers = init.headers; return new Response(null, { status: 204 }); },
  });
  assert.equal(text, '');
  assert.deepEqual(headers, { 'User-Agent': USER_AGENT, Accept: '*/*' });
});

test('Retry-After is read as seconds or an HTTP date', async () => {
  assert.equal(retryAfterSeconds('120', 0), 120);
  assert.equal(retryAfterSeconds('Thu, 01 Jan 1970 00:01:00 GMT', 0), 60);
  assert.equal(retryAfterSeconds('soon', 0), null);
  await assert.rejects(
    upstreamText('https://nasstatus.faa.gov/x', {
      fetchImpl: async () => new Response('', { status: 429, headers: { 'Retry-After': '30' } }),
    }),
    (error) => error instanceof UpstreamError && error.retryAfter === 30,
  );
});

// ---- The cache ------------------------------------------------------------------

/** A Cloudflare Cache stand-in that honors max-age against a fake clock. */
function fakeCache(clock) {
  const entries = new Map();
  return {
    entries,
    async match(request) {
      const entry = entries.get(request.url);
      if (!entry || clock.now >= entry.expires) return undefined;
      return new Response(entry.body);
    },
    async put(request, response) {
      const age = Number(/max-age=(\d+)/.exec(response.headers.get('Cache-Control'))[1]);
      entries.set(request.url, { body: await response.text(), expires: clock.now + age * 1000 });
    },
  };
}

function setup() {
  const clock = { now: Date.UTC(2026, 11, 12, 15, 0, 0) };
  const cache = fakeCache(clock);
  const calls = [];
  let outcome = () => 'body';
  const spec = {
    name: 'advisories', key: 'advisories', source: 'FAA NAS Status', sourceUrl: FAA_URL,
    coverage: 'All airports', intervalS: 120,
    fetch: async () => { calls.push(clock.now); return outcome(); },
    parse: async (text) => ({ items: text === 'body' ? [{ id: 1 }] : [], rejected: 0 }),
  };
  const layer = () => cachedLayer(spec, { cache, origin: 'https://atccast.app', now: () => clock.now, log: () => {} });
  return { clock, calls, layer, fail: (error) => { outcome = () => { throw error; }; }, ok: () => { outcome = () => 'body'; } };
}

test('a layer is fetched at most once per interval however many visitors ask', async () => {
  const { clock, calls, layer } = setup();
  const [a, b] = await Promise.all([layer(), layer()]);
  assert.equal(calls.length, 1);
  assert.equal(a.state, 'available');
  assert.equal(a.retrieved_at, '2026-12-12T15:00:00Z');
  assert.deepEqual(b.items, [{ id: 1 }]);
  clock.now += 119_000;
  await layer();
  assert.equal(calls.length, 1);
  clock.now += 1_000;
  await layer();
  assert.equal(calls.length, 2);
});

test('a failed refresh keeps the last good items as stale, and waits out the interval', async () => {
  const { clock, calls, layer, fail } = setup();
  await layer();
  clock.now += 120_000;
  fail(new UpstreamError('nasstatus.faa.gov returned HTTP 500'));
  const stale = await layer();
  assert.equal(stale.state, 'stale');
  assert.deepEqual(stale.items, [{ id: 1 }]);
  assert.equal(stale.retrieved_at, '2026-12-12T15:00:00Z');
  clock.now += 60_000;
  assert.equal((await layer()).state, 'stale');
  assert.equal(calls.length, 2);
});

test('with nothing good yet a failed layer is unavailable with no items', async () => {
  const { layer, fail } = setup();
  fail(new SyntaxError('Unexpected token'));
  const layerValue = await layer();
  assert.equal(layerValue.state, 'unavailable');
  assert.deepEqual(layerValue.items, []);
  assert.equal(layerValue.retrieved_at, null);
});

test('Retry-After holds back refreshes past the interval until it ends', async () => {
  const { clock, calls, layer, fail, ok } = setup();
  fail(new UpstreamError('HTTP 429', 600));
  await layer();
  ok();
  clock.now += 300_000;
  assert.equal((await layer()).state, 'unavailable');
  assert.equal(calls.length, 1);
  clock.now += 300_000;
  assert.equal((await layer()).state, 'available');
  assert.equal(calls.length, 2);
});

test('a failing cache never fails the layer', async () => {
  const broken = { match: async () => { throw new Error('disk I/O error'); }, put: async () => { throw new Error('disk I/O error'); } };
  const spec = {
    name: 'advisories', key: 'advisories', source: 'FAA NAS Status', sourceUrl: FAA_URL, coverage: 'All airports',
    intervalS: 120, fetch: async () => 'body', parse: async () => ({ items: [{ id: 1 }], rejected: 0 }),
  };
  const layer = await cachedLayer(spec, { cache: broken, origin: 'https://atccast.app', log: () => {} });
  assert.equal(layer.state, 'available');
  assert.deepEqual(layer.items, [{ id: 1 }]);
});

// ---- The endpoint -------------------------------------------------------------------

function upstream(routes) {
  const calls = [];
  return {
    calls,
    fetchImpl: async (url) => {
      calls.push(url);
      const body = routes[url];
      if (body === undefined) return new Response('', { status: 500 });
      return body === null ? new Response(null, { status: 204 }) : new Response(body);
    },
  };
}

const metarUrl = (id) => `https://aviationweather.gov/api/data/metar?ids=${id}&format=json`;
const tafUrl = (id) => `https://aviationweather.gov/api/data/taf?ids=${id}&format=json`;

test('GET /api/context returns FAA notices and the station weather in the page contract', async () => {
  const weather = JSON.parse(await sample('awc_weather.json'));
  const { fetchImpl } = upstream({
    [FAA_URL]: await sample('nas_status.xml'),
    [metarUrl('KJFK')]: JSON.stringify(weather.filter((row) => row.metarType)),
    [tafUrl('KJFK')]: JSON.stringify(weather.filter((row) => row.rawTAF)),
  });
  const clock = { now: Date.UTC(2026, 11, 12, 15) };
  const response = await handle(new Request('https://atccast.app/api/context?station=kjfk'),
    { cache: fakeCache(clock), fetchImpl, now: () => clock.now, log: () => {} });
  assert.equal(response.status, 200);
  assert.equal(response.headers.get('Cache-Control'), 'no-store');
  assert.equal(response.headers.get('X-Robots-Tag'), 'noindex, nofollow');
  const body = await response.json();
  const context = readContext(body);
  assert.equal(context.advisories.state, 'available');
  assert.equal(context.advisories.items.length, expected['nas_status.xml'].items.length);
  assert.equal(context.weather.state, 'available');
  assert.equal(context.weather.coverage, 'KJFK');
  assert.ok(context.weather.data_as_of);
});

test('a station without a TAF still gets its METAR; an unknown station gets an empty list', async () => {
  const { fetchImpl } = upstream({
    [FAA_URL]: await sample('nas_status.empty.xml'),
    [metarUrl('ZZZZ')]: null,
    [tafUrl('ZZZZ')]: '[]',
  });
  const clock = { now: Date.UTC(2026, 11, 12, 15) };
  const response = await handle(new Request('https://atccast.app/api/context?station=ZZZZ'),
    { cache: fakeCache(clock), fetchImpl, now: () => clock.now, log: () => {} });
  const context = readContext(await response.json());
  assert.equal(context.weather.state, 'available');
  assert.deepEqual(context.weather.items, []);
});

test('no station gives an empty weather list the page accepts, without asking the weather source', async () => {
  const { fetchImpl, calls } = upstream({ [FAA_URL]: await sample('nas_status.empty.xml') });
  const clock = { now: Date.UTC(2026, 11, 12, 15) };
  const response = await handle(new Request('https://atccast.app/api/context'),
    { cache: fakeCache(clock), fetchImpl, now: () => clock.now, log: () => {} });
  const context = readContext(await response.json());
  assert.equal(context.weather.state, 'available');
  assert.deepEqual(context.weather.items, []);
  assert.deepEqual(calls, [FAA_URL]);
});

test('bad stations, other paths and other methods are refused', async () => {
  const options = { cache: fakeCache({ now: 0 }), fetchImpl: async () => { throw new Error('no upstream'); } };
  const status = async (url, init) => (await handle(new Request(url, init), options)).status;
  assert.equal(await status('https://atccast.app/api/context?station=bad!'), 400);
  assert.equal(await status('https://atccast.app/api/context?station=KJFK&station=KLGA'), 400);
  assert.equal(await status('https://atccast.app/api/other'), 404);
  assert.equal(await status('https://atccast.app/api/context', { method: 'POST' }), 405);
});

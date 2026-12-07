import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { loadRecordings, readReplayCatalog } from '../src/recordings/replayCatalog.js';

// The synthetic replay sample, checked against replay_catalog.schema.json by the Python tests.
const sample = JSON.parse(readFileSync(new URL('../../../../data/samples/app/clips.json', import.meta.url), 'utf8'));
const copy = () => structuredClone(sample);

const answer = (body, ok = true) => Promise.resolve({ ok, status: ok ? 200 : 503, json: () => Promise.resolve(body) });
const fetchFrom = (routes) => (url) => (url in routes ? routes[url]() : answer(null, false));

test('a replay catalog becomes clip rows and saved results the page renders', () => {
  const { clips, results } = readReplayCatalog(copy(), '/');
  assert.deepEqual(clips.map((c) => c.clip_id), sample.clips.map((c) => c.clip_id));
  const [first] = clips;
  assert.equal(first.audio_url, `/audio/${first.clip_id}.wav`);
  assert.equal(first.context, sample.clips[0].context);
  const result = results[first.clip_id];
  assert.equal(result.output_origin, 'cached');
  assert.equal(result.clip, first);
  assert.equal(result.explanation, sample.clips[0].explanation);
  assert.deepEqual(result.understanding, sample.clips[0].understanding);
  assert.equal(result.attribution, sample.clips[0].attribution);
});

test('uncertain and unsupported saved results keep their reason and no explanation', () => {
  const { results } = readReplayCatalog(copy());
  for (const entry of sample.clips.filter((c) => c.status !== 'explained')) {
    assert.equal(results[entry.clip_id].explanation, null);
    assert.ok(results[entry.clip_id].reason);
  }
});

test('a saved result that breaks the withholding rules is refused, never shown', () => {
  const withheld = copy();
  const uncertain = withheld.clips.find((c) => c.status === 'uncertain');
  uncertain.explanation = 'Descend to 4,000 feet.';
  assert.throws(() => readReplayCatalog(withheld), /withholding/);

  const empty = copy();
  const explained = empty.clips.find((c) => c.status === 'explained');
  explained.commands = [];
  explained.understanding = { ...explained.understanding, complete: false };
  assert.throws(() => readReplayCatalog(empty), /withholding/);
});

test('an audio URL outside the export, or a non-saved result, is refused', () => {
  for (const change of [{ audio_url: '../audio/x.wav' }, { audio_url: 'https://example.org/x.wav' }, { output_origin: 'fresh' }]) {
    const changed = copy();
    Object.assign(changed.clips[0], change);
    assert.throws(() => readReplayCatalog(changed));
  }
  assert.throws(() => readReplayCatalog({ ...copy(), schema_version: 2 }), /replay catalog/);
});

test('the recording service wins when it answers; the saved replay is used when it does not', async () => {
  const live = [{ clip_id: 'a', duration_s: 1, context: 'Czech airspace; UWB-ATCC' }];
  const both = await loadRecordings({ fetchImpl: fetchFrom({ '/api/clips': () => answer(live), '/data/clips.json': () => answer(copy()) }) });
  assert.equal(both.origin, 'live');
  assert.deepEqual(both.clips, live);

  const saved = await loadRecordings({ fetchImpl: fetchFrom({ '/data/clips.json': () => answer(copy()) }) });
  assert.equal(saved.origin, 'saved');
  assert.equal(saved.clips.length, sample.clips.length);

  await assert.rejects(loadRecordings({ fetchImpl: fetchFrom({}) }));
});

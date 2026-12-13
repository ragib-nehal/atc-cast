import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { stripLabel, stripState } from '../src/recordings/reading.js';
import { loadRecordings, readReplayCatalog, shownResult } from '../src/recordings/replayCatalog.js';

// The synthetic replay sample, checked against replay_catalog.schema.json by the Python tests.
const sample = JSON.parse(readFileSync(new URL('../../data/samples/app/clips.json', import.meta.url), 'utf8'));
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

// A saved comparison: the same recording read by the untuned model.
function withComparison() {
  const catalog = copy();
  catalog.clips.forEach((clip, index) => {
    clip.comparison = {
      run_id: `${index + 1}`.padStart(32, 'c'),
      model: 'whisper-large-v3-turbo-ct2-int8',
      model_revision: 'base-41f01f3f-int8',
      pipeline_revision: clip.pipeline_revision,
      output_origin: 'cached',
      transcript_raw: 'untuned words',
      status: 'unsupported',
      reason_code: 'unsupported_phrase',
      reason: 'The phrasing is outside what the app knows.',
      explanation: null,
      callsign: null,
      commands: [],
      glossary: [],
      understanding: structuredClone(clip.understanding),
    };
  });
  return catalog;
}

test('a saved comparison is read beside each clip and keeps its own model', () => {
  const { clips, results, comparisons } = readReplayCatalog(withComparison(), '/');
  const [first] = clips;
  const comparison = comparisons[first.clip_id];
  assert.equal(comparison.model, 'whisper-large-v3-turbo-ct2-int8');
  assert.equal(comparison.output_origin, 'cached');
  assert.equal(comparison.transcript_raw, 'untuned words');
  assert.equal(comparison.clip, first);
  assert.equal(comparison.attribution, sample.clips[0].attribution);
  assert.notEqual(comparison.run_id, results[first.clip_id].run_id);
  assert.deepEqual(readReplayCatalog(copy()).comparisons, {});
});

test('a saved comparison that breaks the withholding rules, or repeats the clip run, is refused', () => {
  const withheld = withComparison();
  withheld.clips[0].comparison.explanation = 'Descend to 4,000 feet.';
  assert.throws(() => readReplayCatalog(withheld), /comparison breaks the withholding rules/);
  const repeated = withComparison();
  repeated.clips[0].comparison.run_id = repeated.clips[0].run_id;
  assert.throws(() => readReplayCatalog(repeated), /repeats its own run/);
  const fresh = withComparison();
  fresh.clips[0].comparison.output_origin = 'fresh';
  assert.throws(() => readReplayCatalog(fresh), /not a saved result/);
});

test('the hosted site reads only the saved replay, never the recording service', async () => {
  const requested = [];
  const fetchImpl = (url) => {
    requested.push(url);
    return url === '/data/clips.json' ? answer(withComparison()) : answer([], true);
  };
  const catalog = await loadRecordings({ fetchImpl, saved: true });
  assert.equal(catalog.origin, 'saved');
  assert.deepEqual(requested, ['/data/clips.json']);
  assert.equal(Object.keys(catalog.comparisons).length, sample.clips.length);
});

test('a saved result stays hidden until its clip is revealed; a live result always shows', () => {
  const results = { a: { run_id: 'ra' }, b: { run_id: 'rb' } };
  assert.equal(shownResult({ origin: 'saved', results, revealed: {} }, 'a'), undefined);
  assert.equal(shownResult({ origin: 'saved', results, revealed: { a: true } }, 'a'), results.a);
  assert.equal(shownResult({ origin: 'saved', results, revealed: { a: true } }, 'b'), undefined);
  assert.equal(shownResult({ origin: 'live', results, revealed: {} }, 'b'), results.b);
  assert.equal(shownResult({ origin: 'live', results: {}, revealed: {} }, 'a'), undefined);
});

test('a recording strip shows no result colour or label until its saved result is revealed', () => {
  const results = { a: { run_id: 'ra', status: 'uncertain' } };
  const clip = { duration_s: 4.4 };
  const hidden = shownResult({ origin: 'saved', results, revealed: {} }, 'a');
  assert.equal(stripState(hidden), null);
  assert.equal(stripLabel(1, 'Czech airspace', clip, hidden), 'Recording 1, Czech airspace, 4.4 s');
  const shown = shownResult({ origin: 'saved', results, revealed: { a: true } }, 'a');
  assert.equal(stripState(shown), 'uncertain');
  assert.equal(stripLabel(1, 'Czech airspace', clip, shown), 'Recording 1, Czech airspace, 4.4 s, uncertain');
});

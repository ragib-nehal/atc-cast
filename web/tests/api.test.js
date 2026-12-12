import assert from 'node:assert/strict';
import test from 'node:test';

import { requestJson } from '../src/api.js';

function respond(status, body) {
  globalThis.fetch = async () => ({ ok: status < 400, status, json: async () => (body === undefined ? Promise.reject(new Error('no body')) : body) });
}

test('returns the parsed body when the service answers', async () => {
  respond(200, { clips: [] });
  assert.deepEqual(await requestJson('/api/clips'), { clips: [] });
});

test("a failed request carries the service's own message", async () => {
  respond(409, { error: 'Transcribe the recording first.' });
  await assert.rejects(requestJson('/api/x', {}, 'Fallback'), { message: 'Transcribe the recording first.' });
});

test('a failed request without a readable body uses the fallback', async () => {
  respond(502);
  await assert.rejects(requestJson('/api/x', {}, 'ChatGPT is unavailable right now.'), { message: 'ChatGPT is unavailable right now.' });
});

test('a hosted build sends service paths to its API host and leaves others alone', async () => {
  const { apiBase, apiUrl } = await import('../src/api.js');
  assert.equal(apiBase(' https://api.example.org/ '), 'https://api.example.org');
  assert.equal(apiBase(undefined), '');
  assert.equal(apiUrl('/api/live/feeds', 'https://api.example.org'), 'https://api.example.org/api/live/feeds');
  assert.equal(apiUrl('/audio/clip_1', 'https://api.example.org'), 'https://api.example.org/audio/clip_1');
  assert.equal(apiUrl('/data/context.json', 'https://api.example.org'), '/data/context.json');
  assert.equal(apiUrl('/api/live/feeds', ''), '/api/live/feeds');
});

// Recordings come from the local recording service (/api/clips), or, when it isn't running,
// from a saved replay export: data/clips.json plus audio/<clip_id>.wav, made by
// python -m atc_release.replay (docs/guides/REPLAY_RELEASE.md). Contract:
// data/schemas/replay_catalog.schema.json. A saved result is an earlier run, shown as it was
// saved; it is never re-transcribed or completed here.
// Pure module (no DOM, no import.meta), so node --test can exercise it.

export const LIVE_CLIPS_PATH = 'api/clips';
export const SAVED_CLIPS_PATH = 'data/clips.json';

const STATUSES = ['explained', 'uncertain', 'unsupported'];
const ROLES = ['controller', 'mixed', 'other', 'pilot', 'unknown'];

function check(condition, message) {
  if (!condition) throw new Error(message);
}

const isText = (value) => typeof value === 'string' && value.trim() !== '';
const isSha = (value) => typeof value === 'string' && /^[0-9a-f]{64}$/.test(value);

function readClip(entry, index) {
  const where = `Saved recording ${index + 1}`;
  check(entry && typeof entry === 'object', `${where} is not an object`);
  check(typeof entry.clip_id === 'string' && /^[A-Za-z0-9_-]+$/.test(entry.clip_id), `${where} has an invalid clip_id`);
  check(entry.audio_url === `audio/${entry.clip_id}.wav`, `${where} has an invalid audio_url`);
  check(typeof entry.duration_s === 'number' && entry.duration_s > 0, `${where} has an invalid duration`);
  for (const name of ['context', 'source_id', 'source_version', 'manifest_version', 'attribution', 'transcript_raw',
    'model', 'model_revision', 'pipeline_revision']) {
    check(name === 'transcript_raw' ? typeof entry[name] === 'string' : isText(entry[name]), `${where} has an invalid ${name}`);
  }
  check(/^https:\/\//.test(entry.license_url ?? ''), `${where} has an invalid license_url`);
  check(isSha(entry.audio_sha256) && isSha(entry.manifest_sha256), `${where} has an invalid checksum`);
  check(/^[0-9a-f]{32}$/.test(entry.run_id ?? ''), `${where} has an invalid run_id`);
  check(entry.output_origin === 'cached', `${where} is not a saved result`);
  check(ROLES.includes(entry.speaker_role), `${where} has an invalid speaker_role`);
  check(STATUSES.includes(entry.status), `${where} has an invalid status`);
  check(Array.isArray(entry.commands) && Array.isArray(entry.glossary), `${where} has invalid commands`);
  check(entry.understanding && typeof entry.understanding === 'object'
    && Array.isArray(entry.understanding.clauses), `${where} has no clause-by-clause reading`);
  // The withholding rules: only an explained result carries an explanation and a callsign.
  if (entry.status === 'explained') {
    check(isText(entry.explanation) && entry.callsign && typeof entry.callsign === 'object'
      && entry.reason === null && entry.reason_code === null, `${where} breaks the withholding rules`);
    check(entry.commands.length > 0 || entry.understanding.complete === true, `${where} breaks the withholding rules`);
  } else {
    check(entry.explanation === null && entry.callsign === null && entry.commands.length === 0
      && isText(entry.reason) && isText(entry.reason_code),
    `${where} breaks the withholding rules`);
  }
  return entry;
}

/**
 * A replay catalog as the Recordings page uses it: clip rows in the shape /api/clips returns,
 * and each clip's saved result in the shape the page renders.
 */
export function readReplayCatalog(json, base = '/') {
  check(json && typeof json === 'object' && json.schema_version === 1 && Array.isArray(json.clips),
    'The saved recordings file is not a replay catalog');
  const clips = [];
  const results = {};
  json.clips.forEach((entry, index) => {
    readClip(entry, index);
    const clip = {
      clip_id: entry.clip_id,
      duration_s: entry.duration_s,
      context: entry.context,
      speaker_role: entry.speaker_role,
      role_source: entry.role_source,
      source_id: entry.source_id,
      source_version: entry.source_version,
      manifest_version: entry.manifest_version,
      audio_url: `${base}${entry.audio_url}`,
    };
    clips.push(clip);
    results[entry.clip_id] = {
      run_id: entry.run_id,
      output_origin: 'cached',
      clip,
      audio_sha256: entry.audio_sha256,
      manifest_sha256: entry.manifest_sha256,
      transcript_raw: entry.transcript_raw,
      model: entry.model,
      model_revision: entry.model_revision,
      pipeline_revision: entry.pipeline_revision,
      status: entry.status,
      reason_code: entry.reason_code,
      reason: entry.reason,
      explanation: entry.explanation,
      callsign: entry.callsign,
      commands: entry.commands,
      glossary: entry.glossary,
      understanding: entry.understanding,
      attribution: entry.attribution,
      license_url: entry.license_url,
    };
  });
  return { clips, results };
}

async function getJson(fetchImpl, url, signal) {
  const response = await fetchImpl(url, { signal });
  if (!response.ok) throw new Error(`${url} answered ${response.status}`);
  return response.json();
}

/**
 * Live clips from the recording service when it answers; otherwise the saved replay, if this
 * build has one. Throws when neither is available.
 * Returns { origin: 'live' | 'saved', clips, results }.
 */
export async function loadRecordings({ base = '/', fetchImpl = globalThis.fetch, signal } = {}) {
  try {
    const rows = await getJson(fetchImpl, `${base}${LIVE_CLIPS_PATH}`, signal);
    if (Array.isArray(rows)) return { origin: 'live', clips: rows, results: {} };
  } catch (error) {
    if (signal?.aborted) throw error;
  }
  return { origin: 'saved', ...readReplayCatalog(await getJson(fetchImpl, `${base}${SAVED_CLIPS_PATH}`, signal), base) };
}

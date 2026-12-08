// Pure helpers for how Recordings presents a result. For node --test.

const STATES = new Set(['explained', 'uncertain', 'unsupported']);

/** A clause's meaning, or the exact words heard when the meaning only repeats its label ("Greeting"). */
export function clauseText(clause, label) {
  const repeats = String(clause.line ?? '').trim().toLowerCase() === String(label ?? '').trim().toLowerCase();
  if (repeats && clause.words?.trim()) return { text: clause.words.trim(), heard: true };
  return { text: clause.line, heard: false };
}

/** The accessible name of a recording strip, with its result once this session has one. */
export function stripLabel(number, region, clip, result) {
  const base = `Recording ${number}, ${region}, ${clip.duration_s.toFixed(1)} s`;
  return result && STATES.has(result.status) ? `${base}, ${result.status}` : base;
}

/** The result state a strip's edge shows, or null before the clip is transcribed. */
export function stripState(result) {
  return result && STATES.has(result.status) ? result.status : null;
}

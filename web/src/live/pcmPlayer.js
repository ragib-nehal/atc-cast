// Low-latency live audio: raw 16 kHz mono 16-bit PCM from /api/live/feeds/<id>/pcm, played through
// Web Audio with a ~0.25 s buffer. A plain <audio> element buffers streamed MP3 for several seconds,
// which made the transcript appear before the audio.

const RATE = 16000;
const LEAD_S = 0.25; // jitter buffer
const MAX_LAG_S = 1.5; // if playback falls further behind than this, skip ahead

/** Convert little-endian 16-bit PCM bytes to float samples. Exported for tests. */
export function pcmToFloat(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength - (bytes.byteLength % 2));
  const out = new Float32Array(view.byteLength / 2);
  for (let i = 0; i < out.length; i += 1) out[i] = view.getInt16(i * 2, true) / 32768;
  return out;
}

/** Start playing a PCM stream. Returns stop(). Must be called from a user gesture (autoplay rules). */
export function playPcm(url, { onError } = {}) {
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  const context = new AudioContextClass({ sampleRate: RATE });
  const abort = new AbortController();
  let next = 0;
  let carry = new Uint8Array(0);

  function schedule(samples) {
    if (!samples.length) return;
    const buffer = context.createBuffer(1, samples.length, RATE);
    buffer.copyToChannel(samples, 0);
    const node = context.createBufferSource();
    node.buffer = buffer;
    node.connect(context.destination);
    const now = context.currentTime;
    if (next < now + 0.02 || next > now + MAX_LAG_S) next = now + LEAD_S;
    node.start(next);
    next += buffer.duration;
  }

  (async () => {
    try {
      const response = await fetch(url, { signal: abort.signal, cache: 'no-store' });
      if (!response.ok || !response.body) throw new Error(`Live audio unavailable (${response.status}).`);
      const reader = response.body.getReader();
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        const joined = new Uint8Array(carry.length + value.length);
        joined.set(carry);
        joined.set(value, carry.length);
        const even = joined.length - (joined.length % 2);
        carry = joined.slice(even);
        schedule(pcmToFloat(joined.subarray(0, even)));
      }
    } catch (error) {
      if (error.name !== 'AbortError') onError?.(error);
    }
  })();

  return function stop() {
    abort.abort();
    context.close().catch(() => {});
  };
}

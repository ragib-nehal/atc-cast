import React, { useEffect, useRef, useState } from 'react';

import { Exchange, isFragment } from './Exchange.jsx';
import { playPcm } from './pcmPlayer.js';

const STATES = { starting: 'Connecting…', on: 'Connected. Waiting for the next transmission.', reconnecting: 'The feed dropped. Reconnecting…',
  error: 'The feed could not be opened.', stopped: 'Stopped.' };

/**
 * Live audio and the transcribed conversation for one tower, inside the tower's details panel.
 * Shown only when a permitted live feed lists this airport (for example KJFK through the Raspberry Pi).
 */
export function TowerLive({ icao }) {
  const [feed, setFeed] = useState(null);
  const [listening, setListening] = useState(false);
  const [status, setStatus] = useState('');
  const [partial, setPartial] = useState('');
  const [log, setLog] = useState([]);
  const replay = useRef(null);
  const events = useRef(null);
  const pcm = useRef(null);

  useEffect(() => {
    let alive = true;
    fetch('/api/live/feeds').then((r) => (r.ok ? r.json() : [])).then((feeds) => {
      if (!alive) return;
      const matching = feeds.filter((f) => f.kind === 'live' && (f.airports || []).some((airport) => (airport.code ?? airport) === icao));
      // Prefer a relayed stream (plays in this page) over a capture of this Mac's own audio.
      setFeed(matching.find((f) => f.relay) || matching.find((f) => f.capture !== 'device') || matching[0] || null);
    }).catch(() => {});
    return () => { alive = false; stop(); };
  }, [icao]);

  function stop() {
    events.current?.close();
    events.current = null;
    pcm.current?.();
    pcm.current = null;
    setListening(false);
    setPartial('');
  }

  function listen() {
    setListening(true);
    setStatus(STATES.starting);
    if (feed.capture !== 'device') {
      pcm.current = playPcm(`/api/live/feeds/${encodeURIComponent(feed.id)}/pcm`,
        { onError: () => setStatus('Live audio could not be played. Press Stop, then Listen again.') });
    }
    const source = new EventSource(`/api/live/events?feed=${encodeURIComponent(feed.id)}`);
    events.current = source;
    source.addEventListener('status', (e) => setStatus(STATES[JSON.parse(e.data).state] || ''));
    source.addEventListener('start', () => setStatus('Someone is talking…'));
    source.addEventListener('partial', (e) => setPartial(JSON.parse(e.data).text.trim()));
    source.addEventListener('dropped', () => { setPartial(''); setStatus(STATES.on); });
    source.addEventListener('final', (e) => {
      const data = JSON.parse(e.data);
      setPartial('');
      setStatus(STATES.on);
      if (!isFragment(data.result)) setLog((all) => [{ ...data, at: new Date(), source: feed.name }, ...all].slice(0, 12));
    });
    source.onerror = () => { if (source.readyState === EventSource.CLOSED) { stop(); setStatus('The live service is not reachable.'); } };
  }

  if (!feed) return null;
  const clipUrl = (r) => `/api/live/clips/${encodeURIComponent(r.feed.id)}/${r.created_at.slice(0, 10)}/${r.run_id}.wav`;
  return (
    <section className="tower-live" aria-labelledby="tower-live-title">
      <h3 id="tower-live-title">Live from this tower</h3>
      <p className="tower-live-note">
        {feed.name}. Audio from {feed.credit}, used with permission, transcribed on this computer.
        Who is speaking comes from where the callsign sits; that rule is not verified.
      </p>
      <button type="button" className="tower-live-button" onClick={() => (listening ? stop() : listen())}>
        <span aria-hidden="true">{listening ? '■' : '▶'}</span> {listening ? 'Stop' : 'Listen live'}
      </button>
      {listening && <p className="tower-live-status" aria-live="polite">{status}</p>}
      {partial && <p className="tower-live-partial">{partial}</p>}
      <audio ref={replay} preload="none" />
      {log.length > 0 && (
        <ul className="exchanges">
          {log.map((entry) => (
            <Exchange key={entry.result.run_id} entry={entry}
              onReplay={() => { replay.current.src = clipUrl(entry.result); replay.current.play().catch(() => {}); }} />
          ))}
        </ul>
      )}
    </section>
  );
}

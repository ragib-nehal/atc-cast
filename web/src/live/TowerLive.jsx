import React, { useEffect, useRef, useState } from 'react';

import { Exchange, isFragment } from './Exchange.jsx';
import { playPcm } from './pcmPlayer.js';
import { Icon } from '../shell/Icon.jsx';

const STATES = { starting: 'Connecting…', on: 'Connected. Waiting for the next transmission.', reconnecting: 'The feed dropped. Reconnecting…',
  error: 'The feed could not be opened.', stopped: 'Stopped.' };

/**
 * Live audio for one tower, inside the tower's details panel.
 * A relayed stream that lists this airport plays here. A feed captured from the device's own audio
 * can follow any tower, so the panel sends the listener to Live, tuned to this one.
 */
export function TowerLive({ icao }) {
  const [feed, setFeed] = useState(null);
  const [device, setDevice] = useState(null);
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
      const live = feeds.filter((f) => f.kind === 'live');
      const matching = live.filter((f) => f.capture !== 'device' && (f.airports || []).some((airport) => (airport.code ?? airport) === icao));
      setFeed(matching.find((f) => f.relay) || matching[0] || null);
      setDevice(live.find((f) => f.capture === 'device') || null);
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

  if (!feed && device) {
    return (
      <section className="tower-live" aria-labelledby="tower-live-title">
        <h3 id="tower-live-title">Live from this tower</h3>
        <p className="tower-live-note">Opens Live for {icao}. Play this tower's LiveATC stream on your device, then press Listen live.</p>
        <button type="button" className="tower-live-button" onClick={() => { location.hash = `#live?tower=${icao}`; }}>
          <span aria-hidden="true">▶</span> Listen live
        </button>
      </section>
    );
  }
  if (!feed) return null;
  const clipUrl = (r) => `/api/live/clips/${encodeURIComponent(r.feed.id)}/${r.created_at.slice(0, 10)}/${r.run_id}.wav`;
  return (
    <section className="tower-live" aria-labelledby="tower-live-title">
      <h3 id="tower-live-title">Live from this tower</h3>
      <p className="tower-live-note">Audio: {feed.credit}.</p>
      <button type="button" className="tower-live-button" onClick={() => (listening ? stop() : listen())}>
        <Icon name={listening ? 'stop' : 'play'} size={18} /> {listening ? 'Stop' : 'Listen live'}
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

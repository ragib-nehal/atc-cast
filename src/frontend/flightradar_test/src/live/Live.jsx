import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import snapshot from '../data/towers.json';
import { explanationParts } from '../recordings/evidence.js';
import { modelName } from '../recordings/RecordingResult.jsx';
import { ChatGPTReading } from '../recordings/ChatGPTReading.jsx';
import { LiveMap } from './LiveMap.jsx';
import {
  clock, distanceKm, feet, foldRepeats, knots, linkedTransmissions, normalizeCallsign, routeCheck, trackLabel, transmissionAircraft, verticalLabel,
} from './flight.js';
import './live.css';

const LABELS = { explained: 'Explained', uncertain: 'Uncertain', unsupported: 'Unsupported' };
const AIR = { off: 'Not listening', quiet: 'Quiet', on: 'On air', checking: 'Transcribing', connecting: 'Connecting' };
const ROLE_RULE = 'Who is speaking comes from where the callsign sits: controllers open with it, pilots end with it or call the station first. This rule is not verified.';

function feedNote(feed) {
  if (feed.kind === 'live' && feed.capture === 'device') return `Live audio from ${feed.credit}, captured from your LiveATC tab through BlackHole${feed.plays_on ? ` and played by the app on ${feed.plays_on}` : ''}. Keep the LiveATC tab playing with the Mac's output set to BlackHole. ${ROLE_RULE}`;
  if (feed.kind === 'live' && feed.relay) return `Live audio from ${feed.credit}, played by a browser on ${feed.relay} and streamed to this app over your local network. It plays here in this page and is transcribed on this computer. ${ROLE_RULE}`;
  if (feed.kind === 'live') return `Live audio from ${feed.credit}, used with permission. Transmissions are detected and transcribed on this computer. ${ROLE_RULE}`;
  if (feed.kind === 'standin') return `Stand-in feed. Approved recordings stream in real time through the live engine. This is not a radio feed. ${ROLE_RULE}`;
  return 'Simulated live. Approved recordings play on a timeline and are transcribed on this computer as they play. This is not a radio feed.';
}

/** Explanation sentence with the callsign and value set in print, without interactive evidence. */
function Statement({ result }) {
  const parts = explanationParts(result);
  if (result.status !== 'explained') return <p className="strip-statement">{result.reason}</p>;
  if (!parts) return <p className="strip-statement">{result.explanation}</p>;
  return (
    <p className="strip-statement">
      {parts[0]}<span className="strip-code">{parts[1]}</span>{parts[2]}{parts[3]}{parts[4]}
    </p>
  );
}

const KIND_SHORT = {
  callsign: null, facility: null, greeting: null, farewell: null, thanks: null,
};

function Direction({ result }) {
  const d = result.direction;
  if (!d || !d.aircraft_written) return null;
  const station = d.station || 'the controller';
  const text = d.speaker === 'controller' ? `Controller to ${d.aircraft_written}`
    : d.speaker === 'pilot' ? `${d.aircraft_written} to ${station}`
    : `Mentions ${d.aircraft_written}; speaker unclear`;
  const possible = d.possible?.length ? ` · Not on the map; possibly ${d.possible.join(' or ')}` : '';
  return <p className="strip-direction">{text}<span className="strip-possible">{possible}</span></p>;
}

/** A transmission as a flight progress strip: time and source on the left, what was said on the right. */
function TransmissionStrip({ entry, onReplay, onLocate, chatgpt }) {
  const { result } = entry;
  const parts = (result.understanding?.clauses || []).filter((c) => KIND_SHORT[c.kind] !== null);
  const unmatched = result.understanding?.unmatched || [];
  const shown = foldRepeats(result.transcript_raw.trim());
  return (
    <li className={`strip ${result.status}`}>
      <div className="strip-meta">
        <time className="strip-time" dateTime={entry.at.toISOString()}>{entry.at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' })}</time>
        <span className={`strip-state ${result.status}`}>{LABELS[result.status]}</span>
        {onReplay && <button type="button" className="strip-replay" onClick={onReplay}>Replay</button>}
        {onLocate && <button type="button" className="strip-replay" onClick={onLocate}>Show on map</button>}
      </div>
      <div className="strip-body">
        <Direction result={result} />
        <Statement result={result} />
        {result.status !== 'explained' && parts.length > 0 && (
          <ul className="strip-parts">
            {parts.map((c) => <li key={c.span.join('-')} className={c.flag ? 'flagged' : undefined}>{c.line}</li>)}
            {unmatched.length > 0 && <li className="unmatched">Not understood: {unmatched.map((u) => `\u201c${foldRepeats(u.words).text}\u201d`).join(', ')}</li>}
          </ul>
        )}
        <p className="strip-transcript">{shown.text || 'No speech was transcribed.'}</p>
        {shown.folded && <p className="strip-source">Repeated words were folded here; they are likely a recognition loop, not speech. The saved transcript is unchanged.</p>}
        <p className="strip-source">{entry.source}{modelName(result) ? `. ${modelName(result)}` : ''}</p>
        {chatgpt && result.transcript_raw.trim() && (
          <ChatGPTReading result={result} compact
            endpoint={`/api/live/feeds/${encodeURIComponent(result.feed.id)}/interpret?day=${result.created_at.slice(0, 10)}&run=${result.run_id}`} />
        )}
      </div>
    </li>
  );
}

function AltitudeProfile({ path }) {
  const points = path.filter((p) => p.baro_altitude_m != null);
  if (points.length < 2) return null;
  const width = 320, height = 80, pad = 3;
  const t0 = points[0].time, t1 = points.at(-1).time;
  const top = Math.max(...points.map((p) => p.baro_altitude_m), 1);
  const x = (t) => pad + ((t - t0) / Math.max(1, t1 - t0)) * (width - pad * 2);
  const y = (m) => height - pad - (m / top) * (height - pad * 2);
  const line = points.map((p) => `${x(p.time).toFixed(1)},${y(p.baro_altitude_m).toFixed(1)}`).join(' ');
  return (
    <figure className="profile">
      <figcaption><span>Altitude this flight</span><span className="mono">{feet(top)}</span></figcaption>
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" role="img" aria-label={`Altitude over the flight, highest ${feet(top)}`}>
        <polygon className="profile-area" points={`${x(t0)},${height - pad} ${line} ${x(t1)},${height - pad}`} />
        <polyline className="profile-line" points={line} />
      </svg>
      <p className="profile-span mono">{clock(t0)} to {clock(t1)}</p>
    </figure>
  );
}

function FlightCard({ aircraft, flight, loading, log, gone, onClose, closeRef }) {
  const reference = flight?.reference;
  const stops = reference?.route?.airports ?? [];
  const airline = reference?.route?.airline?.name || reference?.aircraft?.operator;
  const airframe = reference?.aircraft;
  const check = routeCheck(flight?.track, stops[0]);
  const destination = stops.filter((a) => a.latitude != null).at(-1);
  const linked = linkedTransmissions(log, aircraft);
  const place = (a) => [a.location || a.name, a.code].filter(Boolean).join(' ');
  const facts = [
    ['Altitude', aircraft.on_ground ? 'On the ground' : aircraft.baro_altitude_m == null ? 'Not reported' : `${feet(aircraft.baro_altitude_m)} barometric`],
    ['Ground speed', aircraft.velocity_ms == null ? 'Not reported' : knots(aircraft.velocity_ms)],
    ['Track', aircraft.true_track_deg == null ? 'Not reported' : trackLabel(aircraft.true_track_deg)],
    ['Vertical', verticalLabel(aircraft.vertical_rate_ms)],
    ['Squawk', aircraft.squawk || 'Not reported', true],
    ['Registration', airframe?.registration || (flight ? 'Not in reference data' : '…'), Boolean(airframe?.registration)],
    ['Aircraft type', airframe?.model || (flight ? 'Not in reference data' : '…')],
    ['ICAO address', aircraft.icao24, true],
    ['Last position', gone ? 'Left the covered area' : `${aircraft.position_source || 'Unknown source'}, ${Math.max(0, Math.round(Date.now() / 1000 - aircraft.time_position))} s before this update`],
  ];
  return (
    <section className="flight-card" aria-labelledby="flight-title">
      <div className="flight-head">
        <div>
          <h2 id="flight-title" className="flight-callsign">{aircraft.callsign || 'No callsign broadcast'}</h2>
          <p className="flight-airline">{airline || (flight ? 'Airline not in reference data' : '')}</p>
        </div>
        <button type="button" className="flight-close" ref={closeRef} onClick={onClose} aria-label="Close flight details">Close</button>
      </div>
      {loading && <p className="muted" role="status">Loading the flown track and planned route…</p>}
      {stops.length > 0 && (
        <p className="flight-route">
          {stops.map((stop, index) => (
            <React.Fragment key={stop.code}>
              {index > 0 && <span className="route-to">to</span>}
              <span className="route-stop"><span className="route-code">{stop.code}</span> {stop.location || stop.name}</span>
            </React.Fragment>
          ))}
        </p>
      )}
      {flight && (
        <p className="flight-check">
          {stops.length ? 'Planned route for this callsign from Virtual Radar Server data. It is not confirmed for today\'s flight. ' : 'No planned route is filed for this callsign. '}
          {check && (check.matches
            ? `The flown track starts at ${place(stops[0])}, which matches the planned origin. `
            : `The flown track starts ${check.km.toLocaleString('en-US')} km from ${place(stops[0])}, so the planned route may not apply. `)}
          {flight.track?.status !== 'ok' && 'OpenSky has no track for this flight. '}
          {destination && !aircraft.on_ground && `${Math.round(distanceKm([aircraft.latitude, aircraft.longitude], [destination.latitude, destination.longitude])).toLocaleString('en-US')} km in a straight line to ${place(destination)}.`}
        </p>
      )}
      {flight?.track?.status === 'ok' && <AltitudeProfile path={flight.track.path} />}
      <dl className="flight-facts">
        {facts.map(([term, value, mono]) => <div key={term}><dt>{term}</dt><dd className={mono ? 'mono' : undefined}>{value}</dd></div>)}
      </dl>
      <h3 className="flight-sub">Live ATC for this flight</h3>
      {linked.length ? (
        <ul className="strips">{linked.map((entry) => <TransmissionStrip key={entry.result.run_id} entry={entry} />)}</ul>
      ) : (
        <p className="muted">Nothing linked. A transmission appears here only when it was heard on a live feed and its explained callsign exactly matches this aircraft. Recordings and stand-in feeds are never linked to aircraft flying now.</p>
      )}
    </section>
  );
}

export default function Live() {
  const [feeds, setFeeds] = useState(null);
  const [feedId, setFeedId] = useState(null);
  const [positions, setPositions] = useState({ status: 'waiting', aircraft: [] });
  const [listening, setListening] = useState(false);
  const [air, setAir] = useState('off');
  const [now, setNow] = useState({ label: 'Press Listen live to hear the channel and watch the transcript form.' });
  const [log, setLog] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [flights, setFlights] = useState({});
  const [loadingFlight, setLoadingFlight] = useState(false);
  const [talking, setTalking] = useState({});
  const audio = useRef(null);
  const replay = useRef(null);
  const source = useRef(null);
  const current = useRef(null);
  const closeRef = useRef(null);
  const feed = feeds?.find((item) => item.id === feedId);
  const kept = useRef(new Map());

  useEffect(() => {
    fetch('/api/live/feeds').then((r) => r.json()).then((list) => {
      setFeeds(list);
      setFeedId((list.find((f) => f.kind === 'live') || list.find((f) => f.kind === 'standin') || list[0]).id);
    }).catch(() => setFeeds([]));
  }, []);

  // Aircraft for the channel's region, at the rate the server says its source allows.
  useEffect(() => {
    if (!feed) return undefined;
    let timer = 0;
    let stopped = false;
    const region = feed.region ? `?region=${encodeURIComponent(feed.region)}` : '';
    const poll = async () => {
      try {
        const data = await (await fetch(`/api/aircraft${region}`)).json();
        if (!stopped) setPositions(data);
        if (!stopped && data.status !== 'disabled') timer = setTimeout(poll, Math.max(10, data.poll_s || 30) * 1000);
      } catch {
        if (!stopped) {
          setPositions((p) => ({ ...p, status: 'unavailable' }));
          timer = setTimeout(poll, 30000);
        }
      }
    };
    setPositions({ status: 'waiting', aircraft: [] });
    poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [feed?.id]);

  // An open flight stays on screen after it leaves the covered area, at its last position.
  const aircraft = useMemo(() => {
    const list = positions.aircraft || [];
    for (const item of list) kept.current.set(item.icao24, item);
    const selected = selectedId && !list.some((a) => a.icao24 === selectedId) ? kept.current.get(selectedId) : null;
    return selected ? [...list, selected] : list;
  }, [positions, selectedId]);
  const selected = aircraft.find((a) => a.icao24 === selectedId);
  const gone = selected && !(positions.aircraft || []).some((a) => a.icao24 === selectedId);
  const towers = useMemo(() => {
    if (!feed?.box) return [];
    const [south, west, north, east] = feed.box;
    return snapshot.towers.filter(({ position: [lat, lon] }) => lat >= south && lat <= north && lon >= west && lon <= east);
  }, [feed?.box?.join(',')]);

  const selectAircraft = useCallback(async (icao) => {
    setSelectedId(icao);
    if (!icao || !feed) return;
    if (flights[icao] && Date.now() - flights[icao].at < 120000) return;
    setLoadingFlight(true);
    try {
      const region = feed.region ? `?region=${encodeURIComponent(feed.region)}` : '';
      const response = await fetch(`/api/flight/${icao}${region}`);
      const data = await response.json();
      if (response.ok) setFlights((all) => ({ ...all, [icao]: { at: Date.now(), data } }));
    } finally {
      setLoadingFlight(false);
    }
  }, [feed, flights]);

  useEffect(() => {
    if (selectedId) closeRef.current?.focus({ preventScroll: true });
    const close = (event) => { if (event.key === 'Escape') setSelectedId(null); };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [selectedId]);

  const sourceName = useCallback((event) => (feed?.kind === 'simulated' ? 'Recording replayed on the simulated channel' : feed?.name || 'Live feed'), [feed]);

  function stopListening(message = 'Press Listen live to hear the channel and watch the transcript form.') {
    source.current?.close();
    source.current = null;
    current.current = null;
    audio.current?.pause();
    audio.current?.removeAttribute('src');
    setListening(false);
    setAir('off');
    setNow({ label: message });
  }

  function startListening() {
    if (!feed) return;
    setListening(true);
    setAir(feed.kind === 'simulated' ? 'quiet' : 'connecting');
    setNow({ label: feed.kind === 'simulated' ? 'Waiting for the next transmission.' : 'Connecting to the feed…' });
    const player = audio.current;
    // A device feed captures audio already playing on this Mac (the LiveATC tab via BlackHole);
    // playing it again here would echo back into the capture.
    if (feed.kind !== 'simulated' && feed.capture !== 'device') {
      player.src = `/api/live/feeds/${encodeURIComponent(feed.id)}/audio`;
      player.play().catch(() => setNow({ label: 'Your browser blocked playback. Press Stop listening, then Listen live.' }));
    }
    const events = new EventSource(`/api/live/events?feed=${encodeURIComponent(feed.id)}`);
    source.current = events;
    events.addEventListener('status', (e) => {
      const data = JSON.parse(e.data);
      if (current.current) return;
      const map = { starting: ['connecting', 'Connecting to the feed…'], on: ['quiet', 'Connected. Waiting for the next transmission.'],
        reconnecting: ['connecting', 'The feed dropped. Reconnecting…'], error: ['off', 'The feed could not be opened. Run ./scripts/dev doctor.'] };
      const [state, label] = map[data.state] || ['quiet', 'Waiting for the next transmission.'];
      setAir(state);
      setNow({ label });
    });
    events.addEventListener('start', (e) => {
      const data = JSON.parse(e.data);
      current.current = data;
      setAir('on');
      setNow({ label: 'Listening…' });
      if (feed.kind === 'simulated') {
        player.src = `/audio/${encodeURIComponent(data.clip_id)}`;
        player.onloadedmetadata = () => {
          const offset = Date.now() / 1000 - data.started_at;
          if (offset < player.duration) {
            player.currentTime = Math.max(0, offset);
            player.play().catch(() => {});
          }
        };
        player.onended = () => { if (current.current?.sequence === data.sequence) { setAir('checking'); setNow({ label: 'Transcribing the full transmission…' }); } };
      }
    });
    events.addEventListener('partial', (e) => {
      const data = JSON.parse(e.data);
      if (current.current?.sequence !== data.sequence) return;
      setNow({ label: `Partial machine transcript, ${data.heard_s.toFixed(1)} s heard`, partial: data.text.trim() || '…' });
    });
    events.addEventListener('dropped', (e) => {
      const data = JSON.parse(e.data);
      if (current.current?.sequence !== data.sequence) return;
      current.current = null;
      setAir('quiet');
      setNow({ label: data.detail || 'That was too short to be a transmission. Waiting for the next one.' });
    });
    events.addEventListener('final', (e) => {
      const data = JSON.parse(e.data);
      const entry = { ...data, at: new Date(), source: sourceName(data) };
      setLog((all) => [entry, ...all].slice(0, 30));
      // A live transmission that names an aircraft on the map makes that aircraft pulse.
      const named = data.origin === 'live' ? transmissionAircraft(data.result) : null;
      if (named) setTalking((all) => ({ ...all, [named]: Date.now() + 15000 }));
      if (current.current?.sequence === data.sequence) {
        current.current = null;
        setAir('quiet');
        setNow({ label: 'Added to the log below. Waiting for the next transmission.' });
      }
    });
    events.onerror = () => {
      if (events.readyState === EventSource.CLOSED) stopListening('The channel could not be reached. Check that the demo server is running, then press Listen live.');
    };
  }

  useEffect(() => () => source.current?.close(), []);

  function clipUrl(entry) {
    const result = entry.result;
    if (!['live', 'standin'].includes(entry.origin) || !result.feed) return null;
    return `/api/live/clips/${encodeURIComponent(result.feed.id)}/${result.created_at.slice(0, 10)}/${result.run_id}.wav`;
  }

  const status = {
    disabled: 'Aircraft positions are off. Start the demo with ATC_OPENSKY=1.',
    waiting: 'Loading aircraft positions…',
    unavailable: 'OpenSky did not respond. Showing the last positions received.',
    rate_limited: `OpenSky's request limit was reached. Positions resume in about ${Math.ceil((positions.retry_in_s || 60) / 60)} min.`,
    ok: `${(positions.aircraft || []).length} aircraft in ${positions.region || 'this area'} from OpenSky Network, updated every ${positions.poll_s} s. Movement between updates is estimated from reported speed and track.`,
  }[positions.status] || 'Aircraft positions are unavailable.';

  return (
    <main className="live">
      <div className="live-map-wrap">
        <LiveMap box={feed?.box} aircraft={aircraft} selectedId={selectedId} flight={flights[selectedId]?.data} towers={towers}
          talking={talking} onSelect={selectAircraft} />
        <p className="live-status" role="status">{status}</p>
      </div>
      <div className="live-side">
        {selected && (
          <FlightCard aircraft={selected} flight={flights[selectedId]?.data} loading={loadingFlight && !flights[selectedId]}
            log={log} gone={gone} onClose={() => setSelectedId(null)} closeRef={closeRef} />
        )}
        <section className="channel" aria-labelledby="channel-title">
          <div className="channel-top">
            <h1 id="channel-title">{feed?.region || feed?.name || 'Live'}</h1>
            {feeds?.length > 1 && (
              <label className="feed-pick">
                <span>Feed</span>
                <select value={feedId || ''} onChange={(event) => { if (listening) stopListening(); setSelectedId(null); setFeedId(event.target.value); }}>
                  {feeds.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </label>
            )}
          </div>
          {feed && <p className="channel-note">{feedNote(feed)}</p>}
          <div className="channel-row">
            <button type="button" className="listen-button" onClick={() => (listening ? stopListening() : startListening())} disabled={!feed}>
              <span aria-hidden="true">{listening ? '■' : '▶'}</span> {listening ? 'Stop listening' : 'Listen live'}
            </button>
            <span className={`on-air ${air}`}>{AIR[air]}</span>
          </div>
          <div className="channel-now" aria-live="polite">
            <p className="channel-label">{now.label}</p>
            {now.partial && <p className="channel-partial">{now.partial}</p>}
          </div>
          <audio ref={audio} preload="none" />
          <audio ref={replay} preload="none" />
        </section>
        <section className="log" aria-labelledby="log-title">
          <h2 id="log-title">Transmissions heard</h2>
          {log.length === 0 ? <p className="muted">Nothing heard yet in this session.</p> : (
            <ul className="strips">
              {log.map((entry) => {
                const url = clipUrl(entry);
                const named = entry.origin === 'live' ? transmissionAircraft(entry.result) : null;
                const plane = named && aircraft.find((a) => normalizeCallsign(a.callsign) === named);
                return <TransmissionStrip key={entry.result.run_id} entry={entry}
                  onReplay={url ? () => { replay.current.src = url; replay.current.play().catch(() => {}); } : null}
                  onLocate={plane ? () => selectAircraft(plane.icao24) : null}
                  chatgpt={entry.origin === 'live' && feed?.chatgpt} />;
              })}
            </ul>
          )}
        </section>
      </div>
    </main>
  );
}

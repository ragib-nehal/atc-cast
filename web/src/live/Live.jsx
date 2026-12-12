import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { apiUrl, HOSTED } from '../api.js';
import snapshot from '../data/towers.json';
import { towerCode } from '../data/towers.js';
import { towerFromHash } from '../shell/nav.js';
import { Exchange, isFragment } from './Exchange.jsx';
import { playPcm } from './pcmPlayer.js';
import { LiveMap } from './LiveMap.jsx';
import { TowerTuner } from './TowerTuner.jsx';
import { modelName } from '../recordings/modelName.js';
import {
  activeHeard, clock, distanceKm, feet, heardAircraft, knots, linkedTransmissions, normalizeCallsign, routeCheck, trackLabel, transmissionAircraftList, verticalLabel,
} from './flight.js';
import { emptyTally, LOG_LIMIT, logStats, outcomeShares, tallyAdd } from './stats.js';
import { Icon } from '../shell/Icon.jsx';
import { PageHeader } from '../shell/PageHeader.jsx';
import { DEMO_COMMAND } from '../shell/demoCommand.js';
import { Card, Metric } from '../ui/Card.jsx';
import './live.css';

const AIR = { off: 'Not listening', quiet: 'Quiet', on: 'On air', checking: 'Transcribing', connecting: 'Connecting' };
/** One short line under the feed name. Attribution stays: LiveATC's permission requires credit. */
function feedNote(feed) {
  if (feed.kind === 'live') return `Audio: ${feed.credit}.`;
  if (feed.kind === 'standin') return 'Stand-in: approved recordings, not live radio.';
  return 'Simulated: approved recordings, not live radio.';
}

/** How long a heard aircraft's route stays drawn without a click. */
const HEARD_ROUTE_MS = 5 * 60 * 1000;

const OUTCOME_NAMES = { explained: 'Explained', uncertain: 'Uncertain', unsupported: 'Unsupported' };

/** Four metrics across the top: what is on, what is near, what was heard. */
function StatCards({ feed, air, positions, log, tally }) {
  const { heard, counts, last } = logStats(log, tally);
  const planes = positions.status === 'ok' ? (positions.aircraft || []).length : null;
  return (
    <section className="metrics" aria-label="This session at a glance">
      <Metric label="Channel" figure={false} tone={`word on-air ${air}`} value={AIR[air]} note={feed ? undefined : 'No feed listed'}>
        {feed?.model?.model && <p className="metric-note" title={feed.model.label || undefined}>Transcribed by: <span className="nowrap">{modelName(feed.model)}</span></p>}
        {feed?.capture === 'device' && <p className="metric-note">You hear the stream while listening. Use your device's volume to adjust it.</p>}
        {HOSTED && feed?.listen_url && (
          <p className="metric-note">
            <a href={feed.listen_url} target="_blank" rel="noopener noreferrer">This feed on LiveATC.net</a>
          </p>
        )}
        {feed?.capture === 'device' && feed.airport && (
          <p className="metric-note">
            <a href={`https://www.liveatc.net/search/?icao=${encodeURIComponent(feed.airport)}`} target="_blank" rel="noopener noreferrer">
              Find {feed.airport} on LiveATC
            </a>
          </p>
        )}
      </Metric>
      <Metric label="Aircraft nearby" value={planes ?? '–'}
        note={planes == null ? 'Positions not loaded' : `OpenSky, every ${positions.poll_s} s`} />
      <Metric label="Transmissions heard" value={heard} note={heard > 0 ? null : 'This session'}>
        {heard > 0 && (
          <div className="stat-bar" role="img"
            aria-label={outcomeShares(counts).map((s) => `${s.count} ${OUTCOME_NAMES[s.kind].toLowerCase()}`).join(', ')}>
            {outcomeShares(counts).filter((s) => s.count).map((s) => (
              <span key={s.kind} className={s.kind} style={{ width: `${s.percent}%` }} title={`${OUTCOME_NAMES[s.kind]}: ${s.count}`} />
            ))}
          </div>
        )}
      </Metric>
      <Metric label="Last transmission"
        value={last ? last.at.toLocaleTimeString([], { hourCycle: 'h23' }) : 'Nothing yet'} figure={Boolean(last)} tone={last ? undefined : 'word'}
        note={last ? (last.callsign ? <span className="mono">{last.callsign}</span> : 'No callsign identified') : 'Heard transmissions appear here'} />
    </section>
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
    <section className="card flight-card" aria-labelledby="flight-title">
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
        <ul className="exchanges">{linked.map((entry) => <Exchange key={entry.result.run_id} entry={entry} />)}</ul>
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
  const [now, setNow] = useState({ label: 'Press Listen live to start.' });
  const [log, setLog] = useState([]);
  const [tally, setTally] = useState(emptyTally);
  const [selectedId, setSelectedId] = useState(null);
  const [flights, setFlights] = useState({});
  const [loadingFlight, setLoadingFlight] = useState(false);
  const [talking, setTalking] = useState({});
  // Aircraft heard on a live feed, {icao24: until}: their routes are drawn without a click.
  const [heard, setHeard] = useState({});
  const [clockNow, setClockNow] = useState(Date.now());
  const [showFragments, setShowFragments] = useState(false);
  const [tuneNotice, setTuneNotice] = useState('');
  const fragments = log.filter((entry) => isFragment(entry.result)).length;
  const shownLog = showFragments ? log : log.filter((entry) => !isFragment(entry.result));
  const audio = useRef(null);
  const replay = useRef(null);
  const source = useRef(null);
  const pcm = useRef(null);
  const current = useRef(null);
  const closeRef = useRef(null);
  const feed = feeds?.find((item) => item.id === feedId);
  // The feed list answered with nothing (or did not answer): the button cannot work, so say how to start it.
  const offline = Array.isArray(feeds) && feeds.length === 0;
  const startLine = !offline ? 'Press Listen live to start.'
    : HOSTED ? 'Live is not reachable right now. Try again in a few minutes.'
      : `No live feed is available. Start the local demo with ${DEMO_COMMAND}, then reload this page.`;
  const kept = useRef(new Map());
  const flightsRef = useRef(flights);
  flightsRef.current = flights;
  const loading = useRef(new Set());
  const aircraftRef = useRef([]);

  useEffect(() => {
    // U.S. towers' Listen live opens '#live?tower=KDEN': pick the device feed and tune it, but don't start listening.
    const wanted = towerFromHash(location.hash);
    if (wanted) history.replaceState(null, '', '#live');
    fetch(apiUrl('/api/live/feeds')).then((r) => r.json()).then((list) => {
      setFeeds(list);
      if (!list.length) return;
      // Hosted: each approved tower is its own feed, so the tower's feed is picked rather than tuned.
      const own = HOSTED && wanted && list.find((f) => f.kind === 'live' && f.airport === wanted);
      const device = !own && wanted && list.find((f) => f.kind === 'live' && f.capture === 'device');
      setFeedId((own || device || list.find((f) => f.kind === 'live') || list.find((f) => f.kind === 'standin') || list[0]).id);
      const tower = device && snapshot.towers.find((t) => towerCode(t) === wanted);
      if (tower && device.airport !== wanted) {
        tuneTower(tower, device).catch((problem) => setTuneNotice(`${problem.message} Still on ${device.airport || 'the previous tower'}.`));
      }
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
        const data = await (await fetch(apiUrl(`/api/aircraft${region}`))).json();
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
  }, [feed?.id, feed?.region]);

  // An open flight stays on screen after it leaves the covered area, at its last position.
  const aircraft = useMemo(() => {
    const list = positions.aircraft || [];
    for (const item of list) kept.current.set(item.icao24, item);
    const selected = selectedId && !list.some((a) => a.icao24 === selectedId) ? kept.current.get(selectedId) : null;
    return selected ? [...list, selected] : list;
  }, [positions, selectedId]);
  aircraftRef.current = aircraft;
  const selected = aircraft.find((a) => a.icao24 === selectedId);
  const gone = selected && !(positions.aircraft || []).some((a) => a.icao24 === selectedId);
  const towers = useMemo(() => {
    if (!feed?.box) return [];
    const [south, west, north, east] = feed.box;
    return snapshot.towers.filter(({ position: [lat, lon] }) => lat >= south && lat <= north && lon >= west && lon <= east);
  }, [feed?.box?.join(',')]);

  /** Fetch one aircraft's track and planned route, at most once per 2 min and never twice at a time. */
  const loadFlight = useCallback(async (icao) => {
    const cached = flightsRef.current[icao];
    if (!feed || loading.current.has(icao) || (cached && Date.now() - cached.at < 120000)) return;
    loading.current.add(icao);
    try {
      const region = feed.region ? `?region=${encodeURIComponent(feed.region)}` : '';
      const response = await fetch(apiUrl(`/api/flight/${icao}${region}`));
      const data = await response.json();
      if (response.ok) setFlights((all) => ({ ...all, [icao]: { at: Date.now(), data } }));
    } catch {
      // The route is optional; the plane stays on the map without it.
    } finally {
      loading.current.delete(icao);
    }
  }, [feed]);

  const selectAircraft = useCallback(async (icao) => {
    setSelectedId(icao);
    if (!icao || !feed) return;
    setLoadingFlight(true);
    try {
      await loadFlight(icao);
    } finally {
      setLoadingFlight(false);
    }
  }, [feed, loadFlight]);

  // Heard routes fade out on their own; tick so expired ones leave the map.
  useEffect(() => {
    const timer = setInterval(() => {
      const now = Date.now();
      setClockNow(now);
      setHeard((all) => (Object.values(all).some((until) => until <= now)
        ? Object.fromEntries(Object.entries(all).filter(([, until]) => until > now)) : all));
    }, 15000);
    return () => clearInterval(timer);
  }, []);
  const heardFlights = useMemo(() => activeHeard(heard, clockNow)
    .filter((icao) => icao !== selectedId && flights[icao]?.data)
    .map((icao) => ({ icao24: icao, flight: flights[icao].data })), [heard, clockNow, selectedId, flights]);

  useEffect(() => {
    if (selectedId) closeRef.current?.focus({ preventScroll: true });
    const close = (event) => { if (event.key === 'Escape') setSelectedId(null); };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [selectedId]);

  const sourceName = useCallback((event) => (feed?.kind === 'simulated' ? 'Recording replayed on the simulated channel' : feed?.name || 'Live feed'), [feed]);

  function stopListening(message = 'Press Listen live to start.') {
    source.current?.close();
    source.current = null;
    current.current = null;
    pcm.current?.();
    pcm.current = null;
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
    // Raw PCM through Web Audio: about 0.25 s behind the radio, so the audio comes before the text.
    const playAudio = () => {
      pcm.current = playPcm(apiUrl(`/api/live/feeds/${encodeURIComponent(feed.id)}/pcm`),
        { onError: () => setNow({ label: 'Live audio could not be played. Press Stop listening, then Listen live.' }) });
    };
    if (!HOSTED && feed.kind !== 'simulated' && feed.capture !== 'device') playAudio();
    const events = new EventSource(apiUrl(`/api/live/events?feed=${encodeURIComponent(feed.id)}`));
    source.current = events;
    events.addEventListener('status', (e) => {
      const data = JSON.parse(e.data);
      // Hosted: the server runs only a few towers at once, and only during on-air hours.
      if (data.state === 'busy') {
        const names = (data.live_now || []).map((id) => feeds.find((f) => f.id === id)?.name || id);
        stopListening(`${names.length} ${names.length === 1 ? 'tower is' : 'towers are'} live right now${names.length ? `: ${names.join(', ')}` : ''}. Pick one of them, or try again in a few minutes.`);
        return;
      }
      if (data.state === 'off_air') {
        stopListening(data.detail || 'Live is off the air right now.');
        return;
      }
      // Hosted audio starts once the server has the feed running (it refuses audio before that).
      if (HOSTED && feed.rebroadcast && !pcm.current && ['starting', 'on'].includes(data.state)) playAudio();
      if (current.current) return;
      const map = { starting: ['connecting', 'Connecting to the feed…'], on: ['quiet', 'Connected. Waiting for the next transmission.'],
        reconnecting: ['connecting', 'The feed dropped. Reconnecting…'],
        error: ['off', HOSTED ? 'The feed could not be opened. Try again in a few minutes.' : 'The feed could not be opened. Run ./scripts/dev doctor.'] };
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
        player.src = apiUrl(`/audio/${encodeURIComponent(data.clip_id)}`);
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
      setLog((all) => [entry, ...all].slice(0, LOG_LIMIT));
      setTally((t) => tallyAdd(t, data.result));
      // A live transmission that names an aircraft on the map makes that aircraft pulse.
      const named = data.origin === 'live' ? transmissionAircraftList(data.result) : [];
      if (named.length) setTalking((all) => ({ ...all, ...Object.fromEntries(named.map((n) => [n, Date.now() + 15000])) }));
      // The same exact match also draws that aircraft's route for a few minutes.
      const matched = heardAircraft(named, aircraftRef.current);
      if (matched.length) {
        const until = Date.now() + HEARD_ROUTE_MS;
        setHeard((all) => ({ ...all, ...Object.fromEntries(matched.map((icao) => [icao, until])) }));
        setClockNow(Date.now());
        matched.forEach(loadFlight);
      }
      if (current.current?.sequence === data.sequence) {
        current.current = null;
        setAir('quiet');
        setNow({ label: 'Added to the log below. Waiting for the next transmission.' });
      }
    });
    events.onerror = () => {
      if (events.readyState === EventSource.CLOSED) {
        stopListening(HOSTED ? 'The channel could not be reached. Try again in a few minutes.'
          : 'The channel could not be reached. Check that the demo server is running, then press Listen live.');
      }
    };
  }

  // Leaving the Live tab stops everything this page started: the event stream (the server then
  // stops the feed after its idle timeout), live audio, a simulated clip, and any replay.
  useEffect(() => () => {
    source.current?.close();
    pcm.current?.();
    audio.current?.pause();
    replay.current?.pause();
  }, []);

  function clipUrl(entry) {
    const result = entry.result;
    // The hosted service plays a saved clip back only for a feed approved for audio delivery.
    if ((HOSTED && !feed?.rebroadcast) || !['live', 'standin'].includes(entry.origin) || !result.feed) return null;
    return apiUrl(`/api/live/clips/${encodeURIComponent(result.feed.id)}/${result.created_at.slice(0, 10)}/${result.run_id}.wav`);
  }

  const status = {
    disabled: HOSTED ? 'Aircraft positions are off for this feed.' : 'Aircraft positions are off. Start the demo with ATC_OPENSKY=1.',
    waiting: 'Loading aircraft positions…',
    unavailable: 'OpenSky did not respond. Showing the last positions received.',
    rate_limited: `OpenSky's request limit was reached. Positions resume in about ${Math.ceil((positions.retry_in_s || 60) / 60)} min.`,
    ok: `${(positions.aircraft || []).length} aircraft in ${positions.region || 'this area'} from OpenSky Network, updated every ${positions.poll_s} s. Movement between updates is estimated from reported speed and track.`,
  }[positions.status] || 'Aircraft positions are unavailable.';

  const feedPicker = feeds?.length > 1 && (
    <label className="feed-pick">
      <span className="sr-only">Feed</span>
      <select value={feedId || ''} onChange={(event) => { if (listening) stopListening(); setSelectedId(null); setHeard({}); setFeedId(event.target.value); }}>
        {feeds.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
    </label>
  );

  // A device feed hears whatever LiveATC stream plays on the device: the listener says which tower it is.
  async function tuneTower(tower, target = feed) {
    setTuneNotice('');
    const response = await fetch(`/api/live/feeds/${encodeURIComponent(target.id)}/tower`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ icao: towerCode(tower) }),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error || 'The tower could not be set. Check that the demo server is running.');
    setSelectedId(null);
    setHeard({});
    setFeeds((list) => list.map((item) => (item.id === body.id ? body : item)));
  }

  return (
    <main className="view live">
      <div className="view-inner">
        <PageHeader title="Live" id="live-title"
          subtitle={feed ? `${feed.region || feed.name}. ${feedNote(feed)}` : 'Hear a channel as it happens and read each transmission.'}>
          {feedPicker}
          {!HOSTED && feed?.capture === 'device' && <TowerTuner towers={snapshot.towers} current={feed.airport} onTune={(tower) => tuneTower(tower)} notice={tuneNotice} />}
          <button type="button" className="listen-button" onClick={() => (listening ? stopListening() : startListening())} disabled={!feed}
            aria-describedby={offline ? 'live-offline' : undefined}>
            <Icon name={listening ? 'stop' : 'play'} size={18} /> {listening ? 'Stop listening' : 'Listen live'}
          </button>
        </PageHeader>
        <StatCards feed={feed} air={air} positions={positions} log={log} tally={tally} />
        <div className="live-grid">
          <Card flush className="live-map-card" title="Aircraft and towers" titleId="live-map-title"
            action={<span className={`on-air ${air}`}>{AIR[air]}</span>}>
            <div className="live-map-wrap">
              <LiveMap box={feed?.box} aircraft={aircraft} selectedId={selectedId} flight={flights[selectedId]?.data} towers={towers}
                talking={talking} heardFlights={heardFlights} onSelect={selectAircraft} />
            </div>
            <p className="live-status" role="status">
              {status}
              {heardFlights.length > 0 && ` Routes shown for ${heardFlights.length} ${heardFlights.length === 1 ? 'plane' : 'planes'} heard in the last 5 minutes.`}
            </p>
          </Card>
          <div className="live-side">
            {selected && (
              <FlightCard aircraft={selected} flight={flights[selectedId]?.data} loading={loadingFlight && !flights[selectedId]}
                log={log} gone={gone} onClose={() => setSelectedId(null)} closeRef={closeRef} />
            )}
            <Card className="channel" title="On the channel now" titleId="channel-title">
              <div className="channel-now" aria-live="polite">
                {offline && !listening
                  ? <p className="channel-label" id="live-offline">{startLine}</p>
                  : <p className="channel-label">{now.label}</p>}
                {now.partial && <p className="channel-partial">{now.partial}</p>}
              </div>
              <audio ref={audio} preload="none" />
              <audio ref={replay} preload="none" />
            </Card>
            <Card className="log" title="Conversation" titleId="log-title"
              action={log.length ? <span className="figure">{log.length}</span> : null}>
              {log.length === 0 ? <p className="muted">Nothing heard yet in this session.{offline ? '' : ' Press Listen live to start.'}</p> : (
                <>
                  <ul className="exchanges">
                    {shownLog.map((entry) => {
                      const url = clipUrl(entry);
                      const locate = (designator) => {
                        if (entry.origin !== 'live' || !designator) return null;
                        const plane = aircraft.find((a) => normalizeCallsign(a.callsign) === normalizeCallsign(designator));
                        return plane ? () => selectAircraft(plane.icao24) : null;
                      };
                      return <Exchange key={entry.result.run_id} entry={entry} locate={locate}
                        onReplay={url ? () => { replay.current.src = url; replay.current.play().catch(() => {}); } : null}
                        chatgpt={!HOSTED && entry.origin === 'live' && feed?.chatgpt} />;
                    })}
                  </ul>
                  {fragments > 0 && (
                    <button type="button" className="fragments-toggle" onClick={() => setShowFragments((v) => !v)}>
                      {showFragments ? 'Hide short fragments' : `Show ${fragments} short fragment${fragments > 1 ? 's' : ''} (a word or two)`}
                    </button>
                  )}
                </>
              )}
            </Card>
          </div>
        </div>
      </div>
    </main>
  );
}

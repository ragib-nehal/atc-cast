import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { HOSTED, requestJson } from '../api.js';
import { START_VIEW, VIEWS } from '../shell/nav.js';
import snapshot from '../data/towers.json';
import { DotGlobe } from '../map/DotGlobe.jsx';
import { PLANE } from '../map/routePaint.js';
import { startGlobeFlights } from './globeFlightsLayer.js';
import { loadRecordings } from '../recordings/replayCatalog.js';
import { STATE_ICONS, STATE_LABELS } from '../ui/states.js';
import { landingStats } from './stats.js';
import './home.css';


/** The region part of a clip's manifest context ("Czech airspace; …"). */
const clipRegion = (clip) => clip.context.split(';')[0].trim();

function useOptional(url) {
  const [value, setValue] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    requestJson(url, { signal: controller.signal }).then(setValue).catch(() => {});
    return () => controller.abort();
  }, [url]);
  return value;
}

/** Clips from the recording service, or from the saved replay when it isn't running; null with neither. */
function useRecordings() {
  const [clips, setClips] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    loadRecordings({ base: import.meta.env.BASE_URL, signal: controller.signal, saved: HOSTED })
      .then((catalog) => setClips(catalog.clips)).catch(() => {});
    return () => controller.abort();
  }, []);
  return clips;
}

const STATES = [
  ['explained', 'Every part of the instruction was found in the transcript, and each part points back to the words.'],
  ['uncertain', 'Something needed was missing or unclear, so the app shows the words and holds back.'],
  ['unsupported', 'The phrasing is outside what the app knows. It says so instead of guessing.'],
];

function StateBadge({ kind }) {
  return (
    <span className={`result-label ${kind}`}>
      <svg viewBox="0 0 20 20" aria-hidden="true" focusable="false"><path d={STATE_ICONS[kind]} fill="currentColor" fillRule="evenodd" /></svg>
      {STATE_LABELS[kind]}
    </span>
  );
}

/** Real clips as flight strips when the recording service answers; a plain note when it doesn't. */
function ClipStrips({ clips }) {
  if (!clips) {
    return (
      <div className="home-panel home-panel-empty">
        <p>Recordings appear here when the local recording service is running.</p>
      </div>
    );
  }
  return (
    <div className="home-panel">
      <p className="home-panel-title">Approved recordings</p>
      <ul className="home-strips">
        {clips.slice(0, 4).map((clip, index) => (
          <li key={clip.clip_id} className={index === 0 ? 'current' : undefined}>
            <span><strong>Recording {index + 1}</strong><small>{clipRegion(clip)}</small></span>
            <span className="home-figure">{clip.duration_s.toFixed(1)} s</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** How a result reads: the badge, then the transcript with its evidence marked. Drawn, not quoted. */
function EvidenceSketch() {
  return (
    <div className="home-panel" role="img" aria-label="Sketch of a result: a state badge above a transcript in which the words used as evidence are highlighted">
      <div className="home-sketch-head"><StateBadge kind="explained" /></div>
      <div className="home-sketch-lines" aria-hidden="true">
        <span style={{ width: '22%' }} /><span className="mark" style={{ width: '18%' }} /><span style={{ width: '30%' }} />
        <span style={{ width: '14%' }} /><span className="mark" style={{ width: '26%' }} /><span style={{ width: '20%' }} />
        <span style={{ width: '34%' }} /><span style={{ width: '16%' }} />
      </div>
    </div>
  );
}

export default function Home() {
  const clips = useRecordings();
  const feeds = useOptional('/api/live/feeds');
  const points = useMemo(
    () => snapshot.towers.map((t) => ({ id: t.id, lat: t.position[0], lng: t.position[1] })),
    [],
  );
  const clipList = Array.isArray(clips) && clips.length > 0 ? clips : null;
  const stats = landingStats({ towers: snapshot.towers, clips, feeds });
  const hasRecordings = VIEWS.some((view) => view.id === 'recordings');
  // Example flights on the globe (not live flights): started once its map loads, stopped on leave.
  const stopFlights = useRef(null);
  const onGlobe = useCallback((map, maplibre) => {
    stopFlights.current = startGlobeFlights(map, maplibre, snapshot.towers);
  }, []);
  useEffect(() => () => stopFlights.current?.(), []);

  return (
    <div className="home">
      <header className="home-nav">
        <a className="home-brand" href="#home">ATCCast</a>
        <nav aria-label="Views">
          {VIEWS.filter((view) => view.id !== 'home').map((view) => (
            <a key={view.id} href={`#${view.id}`} style={{ viewTransitionName: `nav-link-${view.id}` }}>{view.label}</a>
          ))}
        </nav>
        <a className="home-cta small" href={`#${START_VIEW}`}>Open the app</a>
      </header>

      <main>
        <section className="home-hero" aria-labelledby="home-title">
          <picture className="home-hero-photo">
            <source media="(max-width: 760px)" srcSet="/img/wing-over-clouds-1200.jpg" />
            <img src="/img/wing-over-clouds-2400.jpg" alt="" width="2400" height="1600" fetchPriority="high" />
          </picture>
          <div className="home-hero-copy">
            <h1 id="home-title" className="home-display">Air traffic control, in plain English.</h1>
            <p className="home-lede">
              {HOSTED
                ? 'Listen to approved recordings, or live to U.S. towers from LiveATC.net.'
                : 'Listen to approved recordings, or to any U.S. tower live from LiveATC on your device.'}{' '}
              Read the machine transcript and see what each instruction means. Anything uncertain is
              marked, never guessed.
            </p>
            <div className="home-actions">
              {hasRecordings && <a className="home-cta primary" href="#recordings">Play a recording</a>}
              <a className={hasRecordings ? 'home-cta' : 'home-cta primary'} href="#live">Listen live</a>
            </div>
            <p className="home-hero-note">For learning and research. Not for flying or controlling aircraft.</p>
          </div>
        </section>

        <section className="home-stats" aria-label="ATCCast in numbers">
          {stats.map((stat) => (
            <div key={stat.id} className="home-stat">
              <p className="home-stat-value">{stat.value.toLocaleString('en-US')}</p>
              <p className="home-stat-label">{stat.label}</p>
            </div>
          ))}
        </section>

        <section className="home-band" aria-labelledby="listen-title">
          <div className="home-band-copy">
            <h2 id="listen-title" className="home-heading">Hear the radio as it happened.</h2>
            <p>
              Recordings come from approved research corpora, each with its source and terms on record.
              Live mode follows the tower you choose and the aircraft near it, with every transmission kept as a strip.
            </p>
            {hasRecordings && <a className="home-link" href="#recordings">Browse recordings</a>}
          </div>
          <ClipStrips clips={clipList} />
        </section>

        <section className="home-band reverse" aria-labelledby="read-title">
          <div className="home-band-copy">
            <h2 id="read-title" className="home-heading">Read every word, then check it.</h2>
            <p>
              {HOSTED ? 'A speech model writes down what it heard.' : 'A speech model on your device writes down what it heard.'} Rules turn standard phrases into
              plain English, and each part of the explanation points back to the exact words it came from.
            </p>
          </div>
          <EvidenceSketch />
        </section>

        <section className="home-band home-states-band" aria-labelledby="states-title">
          <div className="home-band-copy">
            <h2 id="states-title" className="home-heading">It says when it doesn't know.</h2>
            <p>Every result is one of three kinds. The app would rather hold back than complete a missing number.</p>
          </div>
          <ul className="home-states">
            {STATES.map(([kind, text]) => (
              <li key={kind}><StateBadge kind={kind} /><span>{text}</span></li>
            ))}
          </ul>
        </section>

        <section className="home-globe-band" aria-labelledby="globe-title">
          <div className="home-globe-copy">
            <h2 id="globe-title" className="home-heading">Every towered airport in the U.S.</h2>
            <p>
              {points.length} civil airports with an FAA-listed control tower, from the NASR cycle
              of {snapshot.effectiveDate}, with notices and weather where they are available. Open any
              tower to listen to it live.
            </p>
            <ul className="home-globe-key">
              <li><span className="home-globe-dot" aria-hidden="true" />Airport with an FAA control tower</li>
              <li>
                <svg className="home-globe-plane" viewBox="-12 -12 24 24" aria-hidden="true"><path d={PLANE} /></svg>
                Example route, not a live flight
              </li>
            </ul>
            <a className="home-cta" href="#towers">Explore the towers</a>
          </div>
          <div className="home-globe">
            <DotGlobe
              points={points}
              spin
              interactive
              initial={{ center: [-96, 34], zoom: 'fit' }}
              label={`Globe with the ${points.length} U.S. airports that have an FAA control tower, and four example routes, not live flights`}
              onMap={onGlobe}
            />
          </div>
        </section>

        <section className="home-section home-ways-band" aria-labelledby="ways-title">
          <h2 id="ways-title" className="home-heading">{hasRecordings ? 'Three ways in' : 'Two ways in'}</h2>
          <div className="home-ways">
            {hasRecordings && (
              <a className="home-way" href="#recordings">
                <h3>Recordings</h3>
                <p>Transcribe and explain approved clips, and compare the tuned model with the original.</p>
              </a>
            )}
            <a className="home-way" href="#live">
              <h3>Live</h3>
              <p>Pick any U.S. tower, hear its channel as it happens, follow nearby aircraft, and read each transmission as it arrives.</p>
            </a>
            <a className="home-way" href="#towers">
              <h3>U.S. towers</h3>
              <p>Find any towered U.S. airport, with FAA notices and weather where they exist. Listen live where a live feed is available.</p>
            </a>
          </div>
        </section>

        <section className="home-section home-not" aria-labelledby="not-title">
          <h2 id="not-title" className="home-heading">What this is not</h2>
          <ul>
            <li>It is not an operational aid. Never use it to fly, control or plan a flight.</li>
            <li>Machine transcripts can be wrong. The app shows its evidence so you can check it.</li>
            <li>It looks back at what was said. It does not guess why a controller said it.</li>
          </ul>
        </section>

        <section className="home-closing" aria-labelledby="closing-title">
          <h2 id="closing-title" className="home-display">Start with one transmission.</h2>
          <a className="home-cta primary" href={`#${START_VIEW}`}>Open the app</a>
        </section>
      </main>

      <footer className="home-footer">
        <span className="home-brand">ATCCast</span>
        <a href={snapshot.sourceUrl}>FAA NASR cycle {snapshot.effectiveDate}</a>
        <a href="https://www.naturalearthdata.com/">Natural Earth</a>
        <a href="https://www.liveatc.net/">LiveATC.net</a>
        <a href="https://openfreemap.org/">OpenFreeMap</a>
        <a href="https://unsplash.com/photos/Q_Bseq3N5wc">Photo by Eric Karim Cornelis on Unsplash</a>
      </footer>
    </div>
  );
}

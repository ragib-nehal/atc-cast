import React, { useEffect, useMemo, useState } from 'react';

import snapshot from '../data/towers.json';
import { DotGlobe } from '../map/DotGlobe.jsx';
import './home.css';

const json = (url, signal) => fetch(url, { signal }).then((r) => (r.ok ? r.json() : Promise.reject(new Error(r.status))));

/** The region part of a clip's manifest context ("Czech airspace; …"). */
const clipRegion = (clip) => clip.context.split(';')[0].trim();

function useOptional(url) {
  const [value, setValue] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    json(url, controller.signal).then(setValue).catch(() => {});
    return () => controller.abort();
  }, [url]);
  return value;
}

const STATES = [
  ['explained', 'Explained', 'Every part of the instruction was found in the transcript.'],
  ['uncertain', 'Uncertain', 'Something needed was missing or unclear, so the app shows the words and holds back.'],
  ['unsupported', 'Unsupported', 'The phrasing is outside what the app knows. It says so instead of guessing.'],
];

export default function Home() {
  const clips = useOptional('/api/clips');
  const feeds = useOptional('/api/live/feeds');
  const points = useMemo(
    () => snapshot.towers.map((t) => ({ id: t.id, lat: t.position[0], lng: t.position[1] })),
    [],
  );
  const clipList = Array.isArray(clips) && clips.length > 0 ? clips : null;
  const liveFeed = Array.isArray(feeds) ? feeds.find((f) => f.kind === 'live') : null;
  const regions = clipList ? [...new Set(clipList.map(clipRegion))] : [];

  return (
    <main className="home">
      <section className="home-hero" aria-labelledby="home-title">
        <div className="home-hero-copy">
          <h1 id="home-title" className="home-display"><span>Air traffic control,</span> <span>in plain English.</span></h1>
          <p className="home-lede">
            Listen to approved recordings or the live JFK tower, read the machine transcript, and see what
            each instruction means, with anything uncertain marked.
          </p>
          <div className="home-actions">
            <a className="home-cta primary" href="#recordings">Play a recording</a>
            <a className="home-cta" href="#live">Listen live</a>
          </div>
          <p className="home-note">For learning and research. Not for flying or controlling aircraft.</p>
        </div>
        <div className="home-hero-globe">
          <DotGlobe
            points={points}
            spin
            interactive
            initial={{ center: [-90, 32], zoom: 'fit' }}
            label={`Globe with the ${points.length} U.S. airports that have an FAA control tower`}
          />
          {clipList && (
            <a className="home-float" href="#recordings">
              <span className="home-float-label">Approved recordings</span>
              <strong className="home-float-value">{clipList.length}</strong>
              <span className="home-float-detail">
                {regions.join(', ')} · Recording 1 is {clipList[0].duration_s.toFixed(1)} s
              </span>
            </a>
          )}
          <p className="home-globe-caption">
            <span className="home-dot" aria-hidden="true" /> {points.length} U.S. airports with a control tower
          </p>
        </div>
      </section>

      <section className="home-section" aria-labelledby="how-title">
        <h2 id="how-title" className="home-heading">How it works</h2>
        <ol className="home-steps">
          <li>
            <span className="home-step-number" aria-hidden="true">1</span>
            <h3>Listen</h3>
            <p>Play a recording from an approved research corpus, or the live tower at JFK.</p>
          </li>
          <li>
            <span className="home-step-number" aria-hidden="true">2</span>
            <h3>Transcribe</h3>
            <p>A speech model on this computer writes down what it heard. The raw transcript is always there to read.</p>
          </li>
          <li>
            <span className="home-step-number" aria-hidden="true">3</span>
            <h3>Explain</h3>
            <p>Rules turn standard phrases into plain English, and each part points back to the exact words.</p>
          </li>
        </ol>
        <ul className="home-states" aria-label="Every result is one of three kinds">
          {STATES.map(([kind, name, text]) => (
            <li key={kind}>
              <span className={`home-badge ${kind}`}>{name}</span>
              <span>{text}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="home-section" aria-labelledby="ways-title">
        <h2 id="ways-title" className="home-heading">Three ways in</h2>
        <div className="home-ways">
          <a className="home-way" href="#recordings">
            <h3>Recordings</h3>
            <p>Transcribe and explain approved clips, and compare the tuned model with the original.</p>
            <span className="home-way-stat">
              {clipList ? <><span className="home-mono">{clipList.length}</span> approved recordings</> : 'Needs the local recording service'}
            </span>
          </a>
          <a className="home-way" href="#live">
            <h3>Live</h3>
            <p>Hear a channel as it happens, follow nearby aircraft, and read each transmission as a strip.</p>
            <span className="home-way-stat">{liveFeed ? liveFeed.name : 'Live feed, stand-in or simulated replay'}</span>
          </a>
          <a className="home-way" href="#towers">
            <h3>U.S. towers</h3>
            <p>Find any towered U.S. airport, with FAA notices and weather where they are available.</p>
            <span className="home-way-stat"><span className="home-mono">{points.length}</span> towered airports</span>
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

      <footer className="home-footer">
        <a href={snapshot.sourceUrl}>FAA NASR cycle {snapshot.effectiveDate}</a>
        <a href="https://www.naturalearthdata.com/">Natural Earth</a>
        <a href="https://www.liveatc.net/">LiveATC.net</a>
        <a href="https://openfreemap.org/">OpenFreeMap</a>
      </footer>
    </main>
  );
}

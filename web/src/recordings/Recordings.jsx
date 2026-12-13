import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { HOSTED, requestJson } from '../api.js';
import { RecordingMap, recordingRegion } from './RecordingMap.jsx';
import { RecordingPlayer } from './RecordingPlayer.jsx';
import { RecordingResult } from './RecordingResult.jsx';
import { loadRecordings, shownResult } from './replayCatalog.js';
import { stripLabel, stripState } from './reading.js';
import { DEMO_COMMAND } from '../shell/demoCommand.js';
import { PageHeader } from '../shell/PageHeader.jsx';
import { Card } from '../ui/Card.jsx';
import './recordings.css';

const roles = { controller: 'Controller', pilot: 'Pilot', mixed: 'Mixed speakers', other: 'Other speaker', unknown: 'Unknown speaker' };
const mapFirst = import.meta.env.DEV && new URLSearchParams(location.search).get('layout') === 'map-first';

export default function Recordings() {
  const [clips, setClips] = useState(null);
  // 'live': the recording service answered and transcribes on request. 'saved': a replay
  // export, whose results are earlier runs shown as saved.
  const [origin, setOrigin] = useState(null);
  const [catalogError, setCatalogError] = useState(false);
  const [catalogAttempt, setCatalogAttempt] = useState(0);
  const [selectedId, setSelectedId] = useState(null);
  const [mapFocus, setMapFocus] = useState(null);
  const [results, setResults] = useState({});
  const [job, setJob] = useState(null);
  const [failedId, setFailedId] = useState(null);
  const [failure, setFailure] = useState(null);
  const [models, setModels] = useState(null);
  const [comparisons, setComparisons] = useState({});
  // Saved mode: the replay carries each clip's untuned reading; this shows it on request.
  const [shownComparisons, setShownComparisons] = useState({});
  // Saved mode: each clip's saved result appears when Transcribe and explain is pressed.
  const [revealed, setRevealed] = useState({});
  const request = useRef(null);
  const playerSection = useRef(null);
  const browseSection = useRef(null);
  const selected = clips?.find((clip) => clip.clip_id === selectedId) ?? clips?.[0];
  const selectedRegion = selected ? recordingRegion(selected) : null;
  const sourceContext = selected?.context.split(';').slice(1).join(';').trim();
  const selectedNumber = selected ? clips.indexOf(selected) + 1 : null;
  const result = selected && shownResult({ origin, results, revealed }, selected.clip_id);
  const savedComparison = origin === 'saved' && selected ? comparisons[selected.clip_id] : null;
  const comparison = selected && (origin === 'saved' ? shownComparisons[selected.clip_id] && savedComparison
    : comparisons[selected.clip_id]);
  const compareModel = models?.alternates?.[0];

  useEffect(() => {
    const controller = new AbortController();
    setCatalogError(false);
    // The hosted site serves the recordings as a saved replay beside the app; the team's
    // server runs Live only.
    loadRecordings({ base: import.meta.env.BASE_URL, signal: controller.signal, saved: HOSTED })
      .then((catalog) => {
        if (controller.signal.aborted) return;
        setOrigin(catalog.origin);
        setClips(catalog.clips);
        setResults(catalog.results);
        setComparisons(catalog.comparisons);
      })
      .catch(() => {
        if (!controller.signal.aborted) setCatalogError(true);
      });
    return () => controller.abort();
  }, [catalogAttempt]);

  useEffect(() => () => request.current?.abort(), []);

  useEffect(() => {
    if (origin !== 'live') return;
    requestJson('/api/model').then(setModels).catch(() => setModels(null));
  }, [origin]);

  const regionCounts = useMemo(() => {
    const counts = new Map();
    for (const clip of clips ?? []) {
      const region = recordingRegion(clip);
      counts.set(region, (counts.get(region) ?? 0) + 1);
    }
    return counts;
  }, [clips]);

  function selectClip(clip) {
    setSelectedId(clip.clip_id);
    setMapFocus(null);
    playerSection.current?.focus();
  }

  const selectRegion = useCallback((region) => {
    const first = clips?.find((clip) => recordingRegion(clip) === region);
    if (first) setSelectedId((current) => clips.some((clip) =>
      clip.clip_id === current && recordingRegion(clip) === region) ? current : first.clip_id);
    // Keep focus on the activated map region. The adjacent list offers the same recordings.
  }, [clips]);

  async function transcribe(model) {
    if (!selected || request.current) return;
    const clipId = selected.clip_id;
    const store = model ? setComparisons : setResults;
    const controller = new AbortController();
    request.current = controller;
    setJob(model ? `${clipId}:${model}` : clipId);
    setFailedId(null);
    setFailure(null);
    try {
      const query = model ? `?model=${encodeURIComponent(model)}` : '';
      const output = await requestJson(`/api/clips/${encodeURIComponent(clipId)}/process${query}`, {
        method: 'POST',
        signal: controller.signal,
      });
      if (output.clip?.clip_id !== clipId || !['explained', 'uncertain', 'unsupported'].includes(output.status)) {
        throw new Error('Invalid recording result');
      }
      if (!controller.signal.aborted) store((current) => ({ ...current, [clipId]: output }));
    } catch (error) {
      if (!controller.signal.aborted) {
        setFailedId(clipId);
        // The team's server says why, for example that it is busy with another visitor's recording.
        setFailure(HOSTED && error?.message !== 'Invalid recording result' ? error.message : null);
      }
    } finally {
      if (!controller.signal.aborted) setJob(null);
      request.current = null;
    }
  }

  const player = (
    <div className="recordings-main">
      <section className="card listen-panel" ref={playerSection} tabIndex={-1} aria-labelledby="recording-title">
        {!clips && !catalogError && <p role="status" className="muted">Loading approved recordings…</p>}
        {catalogError && (
          <div className="empty-card">
            <h2 id="recording-title">{HOSTED ? "The recordings didn't load" : "The recording service isn't running"}</h2>
            {HOSTED
              ? <p role="alert">The saved recordings couldn't be loaded. Try again in a few minutes.</p>
              : <p role="alert">There are no saved recordings in this build either. Start the local demo with <code className="mono">{DEMO_COMMAND}</code>, then press Try again.</p>}
            <button type="button" className="button secondary" onClick={() => setCatalogAttempt((attempt) => attempt + 1)}>Try again</button>
          </div>
        )}
        {clips?.length === 0 && <p role="status" className="muted">There are no approved recordings in this demo manifest.</p>}
        {selected && (
          <>
            <div className="card-head">
              <h2 className="card-title" id="recording-title">Recording {selectedNumber}</h2>
              <span className="card-action figure">{selected.duration_s.toFixed(1)} s</span>
            </div>
            <p className="recording-context">
              <span className="place">{selectedRegion}</span>.{' '}
              {roles[selected.speaker_role] ?? roles.unknown}{selected.role_source === 'curated' ? ', as labeled in the dataset' : ''}.
              {sourceContext ? ` Source: ${sourceContext}.` : ''}
            </p>
            <RecordingPlayer key={selected.clip_id} clip={selected} onListen={() => setMapFocus({ region: selectedRegion })} />
            <div className="recording-actions">
              {origin === 'live' && (
                <button className={result ? 'button quiet' : 'button primary'} type="button" disabled={job !== null} onClick={() => transcribe()}>
                  {job === selected.clip_id ? 'Transcribing…' : result ? 'Transcribe again' : 'Transcribe and explain'}
                </button>
              )}
              {/* Saved mode shows the earlier run on request; Run details says so (Output: Saved transcription). */}
              {origin === 'saved' && !result && results[selected.clip_id] && (
                <button className="button primary" type="button"
                  onClick={() => setRevealed((current) => ({ ...current, [selected.clip_id]: true }))}>
                  Transcribe and explain
                </button>
              )}
              {origin === 'saved' && !HOSTED && (
                <p className="recording-saved">Saved result. The recording service isn't running, so this shows an earlier run as it was saved.</p>
              )}
              {savedComparison && result && !comparison && (
                <button className="button secondary" type="button"
                  onClick={() => setShownComparisons((current) => ({ ...current, [selected.clip_id]: true }))}>
                  Compare with untuned model
                </button>
              )}
              {origin === 'live' && result && compareModel && (
                <button className="button secondary" type="button" disabled={job !== null}
                  onClick={() => transcribe(compareModel.name)}>
                  {job === `${selected.clip_id}:${compareModel.name}` ? 'Transcribing…' : 'Compare with untuned model'}
                </button>
              )}
              <a className="change-recording" href="#browse-recordings" onClick={(event) => {
                event.preventDefault();
                browseSection.current.focus({ preventScroll: true });
                browseSection.current.scrollIntoView({ block: 'start' });
              }}>Change recording</a>
            </div>
            <p className="sr-only" aria-live="polite">
              {job === selected.clip_id ? 'Transcribing recording.' : result && !job ? `Result: ${result.status}.` : ''}
            </p>
            {HOSTED && job === selected.clip_id && <p className="recording-feedback" role="status">Transcribing on the team's server. This can take a little while.</p>}
            {job && job !== selected.clip_id && <p className="recording-feedback" role="status">Another recording is being transcribed.</p>}
            {failedId === selected.clip_id && <p className="recording-error" role="alert">{failure || 'Transcription failed. Try again or choose another recording.'}</p>}
          </>
        )}
      </section>
      {selected && !result && (
        <div className="card result-placeholder">
          <p className="muted">Press Transcribe and explain to read what was said. The result says whether the instruction is explained, uncertain or unsupported, and shows its evidence.</p>
        </div>
      )}
      {selected && result && (
        <div className="card result-card"><RecordingResult key={result.run_id} result={result} /></div>
      )}
      {selected && result && comparison && (
        <Card className="comparison" title="Same recording, untuned model" titleId="comparison-title">
          <RecordingResult key={comparison.run_id} result={comparison} compact />
        </Card>
      )}
    </div>
  );
  const browser = (
    <aside className="card recordings-browser" id="browse-recordings" ref={browseSection} tabIndex={-1} aria-labelledby="browse-recordings-title">
      <div className="card-head">
        <h2 className="card-title" id="browse-recordings-title">Browse recordings</h2>
        {clips?.length ? <span className="card-action">{clips.length} approved</span> : null}
      </div>
      <RecordingMap regions={regionCounts} selectedRegion={selectedRegion} focus={mapFocus} onRegion={selectRegion} />
      {Boolean(clips?.length) && (
        <ul className="recording-list">
          {clips.map((clip, index) => {
            const region = recordingRegion(clip);
            // Like the result card, a saved result's colour waits for Transcribe and explain.
            const shown = shownResult({ origin, results, revealed }, clip.clip_id);
            const state = stripState(shown);
            return (
              <li key={clip.clip_id}>
                <button type="button" className={state ?? undefined}
                  aria-current={selected?.clip_id === clip.clip_id ? 'true' : undefined}
                  aria-label={stripLabel(index + 1, region, clip, shown)} onClick={() => selectClip(clip)}>
                  <strong>Recording {index + 1}</strong>
                  <small>{region}</small>
                  <span className="recording-duration">{clip.duration_s.toFixed(1)} s</span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </aside>
  );
  return (
    <main className="view recordings">
      <div className="view-inner">
        <PageHeader title="Recordings" subtitle="Approved clips from research corpora. Play one, then read the machine transcript and what it means." />
        <div className={mapFirst ? 'recordings-layout map-first' : 'recordings-layout'}>
          {mapFirst ? <>{browser}{player}</> : <>{player}{browser}</>}
        </div>
      </div>
    </main>
  );
}

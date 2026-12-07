import React, { useEffect, useRef, useState } from 'react';

import './recordings.css';

const KIND = { instruction: 'Instruction', report: 'Report', question: 'Question', readback: 'Readback',
  problem: 'Check this', social: 'Social', other: 'Other talk' };

async function json(url, options) {
  const response = await fetch(url, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || 'ChatGPT is unavailable right now.');
  return body;
}

/**
 * A second reading from the listener's own ChatGPT plan. Only parts whose words are in the
 * transcript and whose numbers come from those words are shown; the rule-based reading stays primary.
 */
export function ChatGPTReading({ result, onSelect = () => {}, selected, endpoint, compact = false, transcriptId = 'recording-transcript' }) {
  const [status, setStatus] = useState(null);
  const [models, setModels] = useState([]);
  const [reading, setReading] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const poll = useRef(0);

  useEffect(() => {
    json('/api/chatgpt/status').then(setStatus).catch(() => setStatus(null));
    return () => clearInterval(poll.current);
  }, []);

  useEffect(() => {
    if (status?.signed_in) json('/api/chatgpt/models').then(setModels).catch(() => setModels([]));
  }, [status?.signed_in]);

  function signIn() {
    window.open('/auth/chatgpt/start', '_blank', 'noopener');
    clearInterval(poll.current);
    const until = Date.now() + 180000;
    poll.current = setInterval(async () => {
      const next = await json('/api/chatgpt/status').catch(() => null);
      if (next?.signed_in || Date.now() > until) {
        clearInterval(poll.current);
        if (next) setStatus(next);
      }
    }, 2000);
  }

  async function chooseModel(model) {
    setStatus(await json('/api/chatgpt/model', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ model }) }));
  }

  async function read() {
    setBusy(true);
    setError('');
    try {
      setReading(await json(endpoint ?? `/api/clips/${encodeURIComponent(result.clip.clip_id)}/interpret?run=${result.run_id}`, { method: 'POST' }));
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  if (!status) return null;
  if (compact && !reading && !busy && !error) {
    // In a live strip: one quiet action; sign-in and model choice live on Recordings.
    return status.signed_in
      ? <button type="button" className="strip-replay" onClick={read}>Read with ChatGPT</button>
      : null;
  }
  return (
    <section className={`chatgpt${compact ? ' compact' : ''}`} aria-label="Reading with your ChatGPT plan">
      {!status.signed_in ? (
        <div className="chatgpt-row">
          <button type="button" className="recording-action quiet" onClick={signIn}>Continue with ChatGPT</button>
          <span className="chatgpt-note">Ask ChatGPT for a second reading, using your own ChatGPT plan.</span>
        </div>
      ) : (
        <>
          <div className="chatgpt-row" hidden={compact && !busy}>
            <button type="button" className="recording-action quiet" disabled={busy} onClick={read}>
              {busy ? 'Reading…' : 'Read with ChatGPT'}
            </button>
            {models.length > 0 && (
              <label className="chatgpt-model">
                <span className="sr-only">ChatGPT model</span>
                <select value={status.model || models[0].slug} onChange={(event) => chooseModel(event.target.value)}>
                  {models.map((model) => <option key={model.slug} value={model.slug}>{model.name}</option>)}
                </select>
              </label>
            )}
            <span className="chatgpt-note">Using ChatGPT plan. <a href={status.manage_usage} target="_blank" rel="noopener noreferrer">Manage usage</a></span>
          </div>
          {error && <p className="recording-error" role="alert">{error}</p>}
          {reading && (
            <div className="chatgpt-result">
              <p className="chatgpt-head">ChatGPT reading, checked against the transcript ({reading.seconds.toFixed(1)} s)</p>
              <ol className="clauses">
                {reading.parts.map((part) => (
                  <li key={part.span.join('-')} className={`clause ${part.kind === 'problem' ? 'flagged' : ''}`}>
                    <button type="button" aria-pressed={selected === part} aria-controls={transcriptId} onClick={() => onSelect(part)}>
                      <span className="clause-kind">{KIND[part.kind] ?? 'Other talk'}</span>
                      <span className="clause-line">{part.meaning}</span>
                    </button>
                  </li>
                ))}
              </ol>
              {reading.mishearings?.length > 0 && (
                <div className="chatgpt-mishearings">
                  <h4>Possibly misheard</h4>
                  <p>ChatGPT's suggestions from context. Not verified; the transcript and explanation are unchanged.</p>
                  <ul>
                    {reading.mishearings.map((m) => (
                      <li key={m.span.join('-')}>
                        <q>{m.heard}</q> could be <strong>{m.could_be}</strong>{m.evidence ? `. ${m.evidence}` : ''}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {reading.dropped.length > 0 && (
                <p className="chatgpt-dropped">
                  {reading.dropped.length} part{reading.dropped.length > 1 ? 's were' : ' was'} left out because the transcript doesn't support {reading.dropped.length > 1 ? 'them' : 'it'}: {reading.dropped.map((d) => d.reason.toLowerCase().replace(/\.$/, '')).join('; ')}.
                </p>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}

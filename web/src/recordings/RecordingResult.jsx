import React, { useId, useRef, useState } from 'react';

import { explanationParts, instructionValueParts, transcriptPieces } from './evidence.js';
import { HOSTED } from '../api.js';
import { ChatGPTReading } from './ChatGPTReading.jsx';
import { clauseText } from './reading.js';
import { STATE_ICONS as ICONS } from '../ui/states.js';

const LABELS = { explained: 'Explained', uncertain: 'Uncertain', unsupported: 'Unsupported' };
const CLIP_ORIGIN = { fresh: 'Fresh local transcription', cached: 'Saved transcription', corrected: 'Corrected transcription' };

export { modelName } from './modelName.js';
import { modelName } from './modelName.js';

const KIND_LABELS = {
  callsign: 'Aircraft', facility: 'Station', altitude: 'Altitude', heading: 'Heading', speed: 'Speed',
  direct: 'Route', contact: 'Frequency change', frequency: 'Frequency', squawk: 'Transponder', pressure: 'Pressure',
  runway: 'Runway', approach: 'Approach', ground: 'Ground', report: 'Report', expect: 'Expect', traffic: 'Traffic',
  radar_contact: 'Radar', acknowledgement: 'Reply', greeting: 'Greeting', farewell: 'Goodbye', thanks: 'Thanks',
  dialogue: 'Radio talk', request: 'Request', question: 'Question', instruction_other: 'Instruction', reason: 'Reason',
  condition: 'Condition', correction: 'Correction', negative: 'Negative', problem: 'Check this', say_again: 'Say again',
  unclear: 'Unclear',
};

/** Clause-by-clause reading: every part of the transmission, its words, and what is not understood. */
export function Understanding({ result, selected, onSelect, transcriptId = 'recording-transcript' }) {
  const understanding = result.understanding;
  if (!understanding || !understanding.clauses.length) return null;
  return (
    <section className="understanding" aria-label="What was said, part by part">
      {understanding.flags.length > 0 && (
        <ul className="flags" role="alert">
          {understanding.flags.map((flag) => <li key={flag.span.join('-')}>{flag.line}</li>)}
        </ul>
      )}
      <h3 className="understanding-title">Part by part</h3>
      <ol className="clauses">
        {understanding.clauses.map((clause) => {
          const label = KIND_LABELS[clause.kind] ?? clause.kind;
          const shown = clauseText(clause, label);
          return (
            <li key={clause.span.join('-')} className={`clause${clause.flag ? ' flagged' : ''}`}>
              <button type="button" aria-pressed={selected === clause} aria-controls={transcriptId}
                onClick={() => onSelect(clause)}>
                <span className="clause-kind">{label}</span>
                <span className={shown.heard ? 'clause-line heard' : 'clause-line'}>{shown.heard ? `“${shown.text}”` : shown.text}</span>
              </button>
            </li>
          );
        })}
      </ol>
      {understanding.unmatched.length > 0 && (
        <p className="unmatched-note">
          Not understood:{' '}
          {understanding.unmatched.map((part, index) => (
            <React.Fragment key={part.span.join('-')}>
              {index > 0 && ', '}
              <button type="button" className="evidence-token" aria-pressed={selected === part} aria-controls={transcriptId}
                onClick={() => onSelect(part)}>“{part.words}”</button>
            </React.Fragment>
          ))}
          . Outside standard phraseology. Listen to the recording.
        </p>
      )}
    </section>
  );
}

export function RecordingResult({ result, compact = false }) {
  const [evidence, setEvidence] = useState(null);
  const disclosure = useRef(null);
  const parts = explanationParts(result);
  const value = parts && instructionValueParts(parts[3], result.commands[0]);
  const pieces = transcriptPieces(result, evidence);
  // Each result (main and comparison) owns its transcript, so evidence controls point at their own copy.
  const transcriptId = `transcript-${useId().replace(/[^A-Za-z0-9_-]/g, '')}`;

  function token(kind, text) {
    return (
      <button type="button" className="evidence-token" aria-pressed={evidence === kind}
        aria-controls={transcriptId} onClick={() => {
          disclosure.current.open = true;
          setEvidence((current) => current === kind ? null : kind);
        }}>
        {text}
      </button>
    );
  }

  return (
    <section className="recording-result" aria-labelledby={compact ? undefined : 'recording-result-title'}>
      <div className="result-head">
        <h2 id={compact ? undefined : 'recording-result-title'} className={`result-label ${result.status}`} tabIndex={-1}>
          <svg viewBox="0 0 20 20" aria-hidden="true" focusable="false"><path d={ICONS[result.status]} fill="currentColor" fillRule="evenodd" /></svg>
          {LABELS[result.status]}
        </h2>
        {modelName(result) && (
          <span className="result-model">
            {modelName(result)}{result.timings_s ? `, ${result.timings_s.transcription.toFixed(1)} s` : ''}
          </span>
        )}
      </div>
      {result.status === 'explained' ? (
        <p className="recording-explanation">
          {parts ? (
            <>
              {parts[0]}{token('callsign', parts[1])}{parts[2]}
              {value ? <>{value[0]}{token('value', value[1])}{value[2]}</> : token('instruction', parts[3])}
              {parts[4]}
            </>
          ) : result.explanation}
        </p>
      ) : <p className="recording-reason">{result.reason}</p>}
      <Understanding result={result} selected={evidence} transcriptId={transcriptId} onSelect={(clause) => {
        disclosure.current.open = true;
        setEvidence((current) => current === clause ? null : clause);
      }} />
      <details className="recording-disclosure" ref={disclosure}>
        <summary>Read transcript</summary>
        <p className="transcript-label">Machine transcript</p>
        <p className="machine-transcript" id={transcriptId}>
          {result.transcript_raw.trim() ? pieces.map((piece, index) => piece.highlighted ?
            <mark key={index}>{piece.text}</mark> : <React.Fragment key={index}>{piece.text}</React.Fragment>) :
            'No speech was transcribed.'}
        </p>
      </details>
      {result.glossary.length > 0 && (
        <details className="recording-disclosure">
          <summary>Terminology</summary>
          <dl className="recording-facts">
            {result.glossary.map(({ term, definition, source }) => (
              <div key={term}><dt>{term}</dt><dd>{definition} {source?.startsWith('https://') && <a href={source}>Source</a>}</dd></div>
            ))}
          </dl>
        </details>
      )}
      <details className="recording-disclosure">
        <summary>Run details</summary>
        <dl className="recording-facts">
          <div><dt>Output</dt><dd>{CLIP_ORIGIN[result.output_origin] ?? result.output_origin}</dd></div>
          <div><dt>Source</dt><dd>{result.clip.source_id}, revision {result.clip.source_version}</dd></div>
          <div><dt>Manifest</dt><dd>{result.clip.manifest_version}</dd></div>
          {result.attribution && (
            <div><dt>Credit</dt><dd>{result.attribution} <a href={result.license_url}>Licence</a></dd></div>
          )}
          <div><dt>Model</dt><dd>{result.model}</dd></div>
          <div><dt>Model revision</dt><dd className="machine-value">{result.model_revision}</dd></div>
          <div><dt>Pipeline revision</dt><dd>{result.pipeline_revision}</dd></div>
          <div><dt>Run ID</dt><dd className="machine-value">{result.run_id}</dd></div>
          <div><dt>Audio SHA-256</dt><dd className="machine-value">{result.audio_sha256}</dd></div>
          <div><dt>Manifest SHA-256</dt><dd className="machine-value">{result.manifest_sha256}</dd></div>
        </dl>
      </details>
      {!HOSTED && !compact && result.output_origin !== 'cached' && <ChatGPTReading result={result} selected={evidence} transcriptId={transcriptId} onSelect={(part) => {
        disclosure.current.open = true;
        setEvidence((current) => current === part ? null : part);
      }} />}
    </section>
  );
}

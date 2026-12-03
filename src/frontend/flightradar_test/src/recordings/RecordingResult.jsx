import React, { useRef, useState } from 'react';

import { explanationParts, instructionValueParts, transcriptPieces } from './evidence.js';
import { ChatGPTReading } from './ChatGPTReading.jsx';

const LABELS = { explained: 'Explained', uncertain: 'Uncertain', unsupported: 'Unsupported' };
const CLIP_ORIGIN = { fresh: 'Fresh local transcription', cached: 'Cached transcription', corrected: 'Corrected transcription' };
const ICONS = {
  explained: 'M10 1.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zm-1.2 12.3L5 10l1.4-1.4 2.4 2.4 4.8-4.8L15 7.6z',
  uncertain: 'M10 1.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zm1 13.5H9v-2h2zm1.6-6.2c-.5.6-1.6 1.1-1.6 2.2H9c0-1.9 1.4-2.6 1.9-3.1.6-.6.3-1.7-.9-1.7-.8 0-1.4.6-1.4 1.4H6.8c0-1.9 1.4-3.2 3.2-3.2 2.6 0 3.6 2.6 2.6 4.4z',
  unsupported: 'M10 1.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM4 10a6 6 0 0 1 9.5-4.9l-8.4 8.4A6 6 0 0 1 4 10zm6 6a6 6 0 0 1-3.5-1.1l8.4-8.4A6 6 0 0 1 10 16z',
};

/** Which recognizer produced this result, in plain words. */
export function modelName(result, models) {
  if (!result.model) return null;
  const tuned = /uwb.*lora/i.test(result.model);
  return tuned ? 'Fine-tuned for ATC' : 'Untuned Whisper';
}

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
export function Understanding({ result, selected, onSelect }) {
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
        {understanding.clauses.map((clause) => (
          <li key={clause.span.join('-')} className={`clause ${clause.flag ? 'flagged' : ''}`}>
            <button type="button" aria-pressed={selected === clause} aria-controls="recording-transcript"
              onClick={() => onSelect(clause)}>
              <span className="clause-kind">{KIND_LABELS[clause.kind] ?? clause.kind}</span>
              <span className="clause-line">{clause.line}</span>
            </button>
          </li>
        ))}
        {understanding.unmatched.map((part) => (
          <li key={`u${part.span.join('-')}`} className="clause unmatched">
            <button type="button" aria-pressed={selected === part} aria-controls="recording-transcript" onClick={() => onSelect(part)}>
              <span className="clause-kind">Not understood</span>
              <span className="clause-line">“{part.words}” is outside standard phraseology. Listen to the recording.</span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function RecordingResult({ result, models, compact = false }) {
  const [evidence, setEvidence] = useState(null);
  const disclosure = useRef(null);
  const parts = explanationParts(result);
  const value = parts && instructionValueParts(parts[3], result.commands[0]);
  const pieces = transcriptPieces(result, evidence);

  function token(kind, text) {
    return (
      <button type="button" className="evidence-token" aria-pressed={evidence === kind}
        aria-controls="recording-transcript" onClick={() => {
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
        {modelName(result, models) && <span className="result-model">{modelName(result, models)}, {result.timings_s.transcription.toFixed(1)} s</span>}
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
      <Understanding result={result} selected={evidence} onSelect={(clause) => {
        disclosure.current.open = true;
        setEvidence((current) => current === clause ? null : clause);
      }} />
      {!compact && <ChatGPTReading result={result} selected={evidence} onSelect={(part) => {
        disclosure.current.open = true;
        setEvidence((current) => current === part ? null : part);
      }} />}
      <details className="recording-disclosure" ref={disclosure}>
        <summary>Read transcript</summary>
        <p className="transcript-label">Machine transcript</p>
        <p className="machine-transcript" id="recording-transcript">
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
          <div><dt>Model</dt><dd>{result.model}</dd></div>
          <div><dt>Model revision</dt><dd className="machine-value">{result.model_revision}</dd></div>
          <div><dt>Pipeline revision</dt><dd>{result.pipeline_revision}</dd></div>
          <div><dt>Run ID</dt><dd className="machine-value">{result.run_id}</dd></div>
          <div><dt>Audio SHA-256</dt><dd className="machine-value">{result.audio_sha256}</dd></div>
          <div><dt>Manifest SHA-256</dt><dd className="machine-value">{result.manifest_sha256}</dd></div>
        </dl>
      </details>
    </section>
  );
}

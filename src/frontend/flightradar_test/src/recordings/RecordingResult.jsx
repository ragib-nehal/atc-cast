import React, { useRef, useState } from 'react';

import { explanationParts, instructionValueParts, transcriptPieces } from './evidence.js';

const LABELS = { explained: 'Explained', uncertain: 'Uncertain', unsupported: 'Unsupported' };
const CLIP_ORIGIN = { fresh: 'Fresh local transcription', cached: 'Cached transcription', corrected: 'Corrected transcription' };

export function RecordingResult({ result }) {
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
    <section className="recording-result" aria-labelledby="recording-result-title">
      <h2 id="recording-result-title" className={`result-label ${result.status}`} tabIndex={-1}>
        {LABELS[result.status]}
      </h2>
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
          <div><dt>Source</dt><dd>{result.clip.source_id} · {result.clip.source_version}</dd></div>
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

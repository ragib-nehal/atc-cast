import './exchange.css';
import React from 'react';

import { ChatGPTReading } from '../recordings/ChatGPTReading.jsx';
import { modelName } from '../recordings/RecordingResult.jsx';
import { foldRepeats, normalizeCallsign } from './flight.js';

// Parts of a reading that only frame the message (who is addressed, hello, thanks) are not repeated
// in the meaning line; the speaker row already says who is talking.
const FRAME_KINDS = new Set(['callsign', 'facility', 'greeting', 'farewell', 'thanks']);

/** Turns of a live result; older results without turns are one turn. */
export function turnsOf(result) {
  if (result.turns?.length) return result.turns;
  return [{
    span: [0, result.transcript_raw.length], text: result.transcript_raw.trim(), readable: result.transcript_raw.trim(),
    direction: result.direction, status: result.status, explanation: result.explanation, reason: result.reason,
    understanding: result.understanding,
  }];
}

/** Very short fragments (a word or two in under 1.5 s) are hidden from the conversation by default. */
export function isFragment(result) {
  const words = (result.transcript_raw || '').trim().split(/\s+/).filter(Boolean).length;
  return words < 3 && (result.duration_s ?? 0) < 1.5;
}

function Speaker({ turn }) {
  const d = turn.direction || {};
  const aircraft = d.aircraft_written;
  const station = d.station || 'Tower';
  if (d.speaker === 'controller' && aircraft) {
    return <p className="turn-who controller"><span className="who-badge">{station}</span><span className="who-arrow" aria-label="to">→</span><span className="who-plane">{aircraft}</span></p>;
  }
  if (d.speaker === 'pilot' && aircraft) {
    return <p className="turn-who pilot"><span className="who-badge">{aircraft}</span><span className="who-arrow" aria-label="to">→</span><span className="who-plane">{station}</span></p>;
  }
  return (
    <p className="turn-who unclear">
      <span className="who-badge">Speaker unclear</span>
      {aircraft && <span className="who-note">mentions {aircraft}</span>}
    </p>
  );
}

function Meaning({ turn }) {
  if (turn.status === 'explained' && turn.explanation) return <p className="turn-meaning">{turn.explanation}</p>;
  const parts = (turn.understanding?.clauses || []).filter((c) => !FRAME_KINDS.has(c.kind));
  if (!parts.length) return null;
  return (
    <p className="turn-meaning partial">
      {parts.map((c, i) => (
        <React.Fragment key={c.span.join('-')}>
          {i > 0 && '; '}
          <span className={c.flag ? 'flagged' : undefined}>{c.line}</span>
        </React.Fragment>
      ))}
    </p>
  );
}

function Turn({ turn, locate }) {
  const shown = foldRepeats(turn.readable || turn.text);
  const d = turn.direction || {};
  const onLocate = locate?.(d.aircraft);
  const unmatched = turn.understanding?.unmatched || [];
  return (
    <div className={`turn ${d.speaker || 'unknown'}`}>
      <div className="turn-head">
        <Speaker turn={turn} />
        {onLocate && <button type="button" className="turn-locate" onClick={onLocate}>Show on map</button>}
      </div>
      <p className="turn-text">{shown.text || 'No speech was transcribed.'}</p>
      <Meaning turn={turn} />
      {d.from_context && <p className="turn-note">Callsign shortened on the radio; matched to {d.aircraft_written}, heard in full earlier on this channel.</p>}
      {d.possible?.length > 0 && <p className="turn-note">Not on the map. Possibly {d.possible.join(' or ')}.</p>}
      {shown.folded && <p className="turn-note">Repeated words were folded; they are likely a recognition loop, not speech.</p>}
      {unmatched.length > 0 && (
        <p className="turn-note">Not understood: {unmatched.map((u) => `“${foldRepeats(u.words).text}”`).join(', ')}</p>
      )}
    </div>
  );
}

/**
 * One received clip as a short conversation: each speaker turn shows who is talking to whom,
 * what was said (taxiways as letters), and what it means. The exact transcript, the model,
 * and the ChatGPT reading are under Details.
 */
export function Exchange({ entry, onReplay, locate, chatgpt }) {
  const { result } = entry;
  const turns = turnsOf(result);
  return (
    <li className="exchange">
      <div className="exchange-meta">
        <time dateTime={entry.at.toISOString()}>
          {entry.at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' })}
        </time>
        {onReplay && <button type="button" className="exchange-replay" onClick={onReplay} aria-label="Replay this transmission">▶ Replay</button>}
      </div>
      <div className="exchange-turns">
        {turns.map((turn) => <Turn key={turn.span.join('-')} turn={turn} locate={locate} />)}
        <details className="exchange-details">
          <summary>Details</summary>
          <p><span className="detail-label">Exact transcript</span> {result.transcript_raw.trim() || '—'}</p>
          <p><span className="detail-label">Heard on</span> {entry.source}{modelName(result) ? `, ${modelName(result)}` : ''}, {result.duration_s?.toFixed(1)} s of audio</p>
          <p className="detail-note">Who is speaking comes from where the callsign sits. That rule is not verified, and nothing here is for operational use.</p>
          {chatgpt && result.transcript_raw.trim() && (
            <ChatGPTReading result={result} compact
              endpoint={`/api/live/feeds/${encodeURIComponent(result.feed.id)}/interpret?day=${result.created_at.slice(0, 10)}&run=${result.run_id}`} />
          )}
        </details>
      </div>
    </li>
  );
}

/** Aircraft named anywhere in a result, as normalised designators. */
export function namedAircraft(result) {
  return [...new Set(turnsOf(result).map((t) => normalizeCallsign(t.direction?.aircraft)).filter(Boolean))];
}

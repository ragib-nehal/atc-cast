import React, { useRef, useState } from 'react';

import { apiUrl } from '../api.js';
import { Icon } from '../shell/Icon.jsx';

function timeLabel(seconds) {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
}

export function RecordingPlayer({ clip, onListen }) {
  const audio = useRef(null);
  const [playing, setPlaying] = useState(false);
  const [started, setStarted] = useState(false);
  const [ended, setEnded] = useState(false);
  const [duration, setDuration] = useState(0);
  const [position, setPosition] = useState(0);
  const [audioError, setAudioError] = useState(false);

  async function togglePlayback() {
    const player = audio.current;
    if (!player.paused) {
      player.pause();
      return;
    }
    if (audioError) player.load();
    setAudioError(false);
    try {
      await player.play();
    } catch (error) {
      if (error.name !== 'AbortError') setAudioError(true);
    }
  }

  const playLabel = audioError ? 'Retry audio' : playing ? 'Pause' : ended ? 'Play again' :
    started ? 'Resume' : 'Play recording';

  return (
    <div className="recording-player">
      <audio
        ref={audio}
        src={clip.audio_url ?? apiUrl(`/audio/${encodeURIComponent(clip.clip_id)}`)}
        preload="metadata"
        onLoadedMetadata={(event) => {
          const seconds = event.currentTarget.duration;
          setDuration(Number.isFinite(seconds) ? seconds : 0);
        }}
        onTimeUpdate={(event) => setPosition(event.currentTarget.currentTime)}
        onPlaying={() => {
          setPlaying(true);
          setStarted(true);
          setEnded(false);
          setAudioError(false);
          onListen();
        }}
        onPause={() => setPlaying(false)}
        onEnded={() => { setEnded(true); setPlaying(false); }}
        onError={() => { setAudioError(true); setPlaying(false); }}
      />
      <button type="button" className="listen-button" onClick={togglePlayback}>
        <Icon name={playing ? 'pause' : 'play'} size={18} /> {playLabel}
      </button>
      <label className="playhead">
        <span className="sr-only">Playback position</span>
        <input
          type="range"
          min="0"
          max={duration || 0}
          step="0.01"
          value={Math.min(position, duration)}
          style={{ '--progress': `${duration ? (Math.min(position, duration) / duration) * 100 : 0}%` }}
          disabled={!duration || audioError}
          aria-valuetext={`${timeLabel(position)} of ${timeLabel(duration || clip.duration_s)}`}
          onChange={(event) => {
            audio.current.currentTime = event.currentTarget.valueAsNumber;
            setPosition(event.currentTarget.valueAsNumber);
            setEnded(false);
          }}
        />
        <span aria-hidden="true">{timeLabel(position)} / {timeLabel(duration || clip.duration_s)}</span>
      </label>
      {audioError && <p role="alert" className="recording-error">Audio is unavailable. Retry audio or choose another recording.</p>}
    </div>
  );
}

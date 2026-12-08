import React, { useId, useState } from 'react';

import { towerChoices, towerCode, towerName, towerPlace } from '../data/towers.js';

const SHOWN = 8;

/**
 * Says which LiveATC tower is playing into the capture device, so the map, aircraft and
 * heard-callsign matching follow it. A search box with a listbox of matches (combobox pattern).
 */
export function TowerTuner({ towers, current, onTune, notice = '' }) {
  const id = useId();
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [focused, setFocused] = useState(false);
  const matches = towerChoices(towers, query, current, SHOWN);
  const expanded = open && matches.length > 0;
  const currentTower = towers.find((tower) => towerCode(tower) === current);

  async function choose(tower) {
    setOpen(false);
    setQuery('');
    if (towerCode(tower) === current) return;
    setBusy(true);
    setError('');
    try {
      await onTune(tower);
    } catch (problem) {
      setError(problem.message || 'The tower could not be set.');
    } finally {
      setBusy(false);
    }
  }

  function onKeyDown(event) {
    if (event.key === 'ArrowDown' && matches.length) {
      event.preventDefault();
      setOpen(true);
      setActive((index) => (index + 1) % matches.length);
    } else if (event.key === 'ArrowUp' && matches.length) {
      event.preventDefault();
      setOpen(true);
      setActive((index) => (index - 1 + matches.length) % matches.length);
    } else if (event.key === 'Enter' && expanded) {
      event.preventDefault();
      choose(matches[active]);
    } else if (event.key === 'Escape') {
      setOpen(false);
    }
  }

  return (
    <div className="tower-tuner">
      <label className="tower-tuner-field" htmlFor={`${id}-input`}>
        <span className="tower-tuner-label">Tower playing</span>
        <input id={`${id}-input`} type="text" role="combobox" aria-label="Tower you're playing" autoComplete="off" spellCheck="false"
          aria-expanded={expanded} aria-controls={`${id}-list`} aria-autocomplete="list"
          aria-activedescendant={expanded ? `${id}-option-${active}` : undefined}
          aria-describedby={`${id}-note`} disabled={busy}
          placeholder={focused || !currentTower ? 'Code, airport or city' : `${towerCode(currentTower)} ${towerPlace(currentTower)}`}
          value={query}
          onChange={(event) => { setQuery(event.target.value); setActive(0); setOpen(true); }}
          onFocus={() => { setFocused(true); setOpen(true); }}
          onBlur={() => { setFocused(false); setOpen(false); }}
          onClick={() => setOpen(true)}
          onKeyDown={onKeyDown} />
        <span className="tower-tuner-chevron" aria-hidden="true" />
      </label>
      {expanded && (
        <ul id={`${id}-list`} role="listbox" className="tower-tuner-list" aria-label={query.trim() ? 'Matching towers' : 'Major towers'}>
          {matches.map((tower, index) => (
            <li key={tower.id} id={`${id}-option-${index}`} role="option" aria-selected={index === active}
              className={[index === active && 'active', towerCode(tower) === current && 'current'].filter(Boolean).join(' ') || undefined}
              onMouseDown={(event) => { event.preventDefault(); choose(tower); }}
              onMouseEnter={() => setActive(index)}>
              <span className="tower-tuner-code">{towerCode(tower)}</span>
              <span className="tower-tuner-name">{towerName(tower)}</span>
              <span className="tower-tuner-place">{towerPlace(tower)}</span>
            </li>
          ))}
        </ul>
      )}
      <p id={`${id}-note`} className={error || notice ? 'tower-tuner-note error' : 'sr-only'} role={error || notice ? 'alert' : undefined}>
        {error || notice || 'Pick the tower whose LiveATC stream is playing, so the map shows its aircraft.'}
      </p>
    </div>
  );
}

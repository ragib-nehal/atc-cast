import React, { useEffect, useMemo, useRef, useState } from 'react';

import { findTowers, towerName, towerPlace } from '../data/towers.js';

const FEATURED = ['JFK', 'LAX', 'ORD', 'ATL', 'DEN', 'SFO'];

export function TowerDirectory({ towers, hidden, onSelect }) {
  const [query, setQuery] = useState('');
  const ordered = useMemo(() => {
    const featured = FEATURED.map((id) => towers.find((tower) => tower.id === id)).filter(Boolean);
    return [...featured, ...towers.filter((tower) => !FEATURED.includes(tower.id))];
  }, [towers]);
  const matches = useMemo(() => findTowers(ordered, query), [ordered, query]);
  // One tab stop for the whole list (roving tabindex); arrow keys, Home and End move within it.
  const [active, setActive] = useState(0);
  const list = useRef(null);
  useEffect(() => setActive(0), [query]);

  function focusRow(index) {
    const next = Math.max(0, Math.min(matches.length - 1, index));
    setActive(next);
    list.current?.querySelectorAll('.tower-row')[next]?.focus();
  }

  function onListKey(event) {
    const moves = { ArrowDown: active + 1, ArrowUp: active - 1, Home: 0, End: matches.length - 1, PageDown: active + 10, PageUp: active - 10 };
    if (!(event.key in moves)) return;
    event.preventDefault();
    focusRow(moves[event.key]);
  }

  return (
    <aside className="directory" aria-label="Tower directory" hidden={hidden}>
      <div className="directory-top">
        <h2 className="card-title">Find a tower</h2>
        <p>Search by airport, code, city or state.</p>
        <label className="search">
          <span className="search-icon" aria-hidden="true" />
          <input
            type="search"
            aria-label="Search towers"
            placeholder="Airport, code, city or state"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => { if (event.key === 'ArrowDown' && matches.length) { event.preventDefault(); focusRow(0); } }}
            aria-describedby="tower-search-hint"
          />
          <span id="tower-search-hint" className="sr-only">Press the down arrow to move into the results, then use the arrow keys.</span>
        </label>
      </div>
      <div className="directory-label">
        <h2>{matches.length === 1 ? 'tower' : 'towers'}</h2>
        <span aria-live="polite">{matches.length}</span>
      </div>
      {matches.length === 0 && <p className="empty">No towers match your search.</p>}
      <ul className="tower-list" ref={list} onKeyDown={onListKey}>
        {matches.map((tower, index) => (
          <li key={tower.id}>
            <button
              className="tower-row"
              type="button"
              tabIndex={index === active ? 0 : -1}
              onFocus={() => setActive(index)}
              onClick={(event) => onSelect(tower, event.currentTarget)}
            >
              <span className="tower-code">{tower.id}</span>
              <span className="tower-row-text">
                <strong>{towerName(tower)}</strong>
                <span>{towerPlace(tower)}</span>
              </span>
              <span className="row-arrow" aria-hidden="true">›</span>
            </button>
          </li>
        ))}
      </ul>
    </aside>
  );
}

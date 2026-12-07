import React, { useMemo, useState } from 'react';

import { findTowers, towerName, towerPlace } from '../data/towers.js';

const FEATURED = ['JFK', 'LAX', 'ORD', 'ATL', 'DEN', 'SFO'];

export function TowerDirectory({ towers, hidden, onSelect }) {
  const [query, setQuery] = useState('');
  const ordered = useMemo(() => {
    const featured = FEATURED.map((id) => towers.find((tower) => tower.id === id)).filter(Boolean);
    return [...featured, ...towers.filter((tower) => !FEATURED.includes(tower.id))];
  }, [towers]);
  const matches = useMemo(() => findTowers(ordered, query), [ordered, query]);

  return (
    <aside className="directory" aria-label="Tower directory" hidden={hidden}>
      <div className="directory-top">
        <h1>U.S. control towers</h1>
        <p>Airports with an FAA-listed control tower, military-only fields left out. Choose one on the map or search.</p>
        <label className="search">
          <span className="search-icon" aria-hidden="true" />
          <input
            type="search"
            aria-label="Search towers"
            placeholder="Airport, code, city or state"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
      </div>
      <div className="directory-label">
        <h2>{matches.length === 1 ? 'tower' : 'towers'}</h2>
        <span aria-live="polite">{matches.length}</span>
      </div>
      {matches.length === 0 && <p className="empty">No towers match your search.</p>}
      <ul className="tower-list">
        {matches.map((tower) => (
          <li key={tower.id}>
            <button
              className="tower-row"
              type="button"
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

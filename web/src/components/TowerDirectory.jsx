import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';

import { findTowers, towerName, towerPlace } from '../data/towers.js';

const FEATURED = ['JFK', 'LAX', 'ORD', 'ATL', 'DEN', 'SFO'];
const ROW_HEIGHT = 59;
const OVERSCAN = 6;

export function TowerDirectory({ towers, hidden, onSelect }) {
  const [query, setQuery] = useState('');
  const ordered = useMemo(() => {
    const featured = FEATURED.map((id) => towers.find((tower) => tower.id === id)).filter(Boolean);
    return [...featured, ...towers.filter((tower) => !FEATURED.includes(tower.id))];
  }, [towers]);
  const matches = useMemo(() => findTowers(ordered, query), [ordered, query]);
  // One tab stop for the whole list (roving tabindex); arrow keys, Home and End move within it.
  const [active, setActive] = useState(0);
  const [scrollTop, setScrollTop] = useState(0);
  const [visibleCount, setVisibleCount] = useState(20);
  const list = useRef(null);
  const pendingFocus = useRef(false);
  const firstIndex = Math.max(0, Math.floor(scrollTop / ROW_HEIGHT) - OVERSCAN);
  const lastIndex = Math.min(matches.length, firstIndex + visibleCount);

  useEffect(() => {
    setActive(0);
    pendingFocus.current = false;
    setScrollTop(0);
    if (list.current) list.current.scrollTop = 0;
  }, [query]);

  useEffect(() => {
    const element = list.current;
    if (!element) return undefined;
    const measure = () => setVisibleCount(Math.ceil(element.clientHeight / ROW_HEIGHT) + OVERSCAN * 2);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useLayoutEffect(() => {
    if (!pendingFocus.current) return;
    const row = list.current?.querySelector(`[data-index="${active}"]`);
    if (row) {
      row.focus();
      pendingFocus.current = false;
    }
  }, [active, firstIndex, lastIndex]);

  function focusRow(index) {
    if (!matches.length) return;
    const next = Math.max(0, Math.min(matches.length - 1, index));
    setActive(next);
    const row = list.current?.querySelector(`[data-index="${next}"]`);
    if (row) {
      row.focus();
      return;
    }
    pendingFocus.current = true;
    if (list.current) list.current.scrollTop = Math.max(0, next * ROW_HEIGHT - OVERSCAN * ROW_HEIGHT);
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
      <ul
        className="tower-list"
        ref={list}
        onKeyDown={onListKey}
        onScroll={(event) => setScrollTop(event.currentTarget.scrollTop)}
      >
        {firstIndex > 0 && <li className="tower-list-spacer" style={{ height: firstIndex * ROW_HEIGHT }} aria-hidden="true" />}
        {matches.slice(firstIndex, lastIndex).map((tower, offset) => {
          const index = firstIndex + offset;
          return (
          <li key={tower.id} aria-setsize={matches.length} aria-posinset={index + 1}>
            <button
              className="tower-row"
              type="button"
              data-index={index}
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
          );
        })}
        {lastIndex < matches.length && <li className="tower-list-spacer" style={{ height: (matches.length - lastIndex) * ROW_HEIGHT }} aria-hidden="true" />}
      </ul>
    </aside>
  );
}

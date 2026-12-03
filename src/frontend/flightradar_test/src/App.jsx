import React, { lazy, Suspense, useCallback, useLayoutEffect, useRef, useState } from 'react';

import { TowerDetails } from './components/TowerDetails.jsx';
import { TowerDirectory } from './components/TowerDirectory.jsx';
import { TowerMap } from './map/TowerMap.jsx';
import snapshot from './data/towers.json';

const Recordings = lazy(() => import('./recordings/Recordings.jsx'));
const Live = lazy(() => import('./live/Live.jsx'));
const VIEWS = ['recordings', 'live', 'towers'];
const viewFromHash = () => VIEWS.find((view) => location.hash === `#${view}`) ?? 'recordings';

function Towers() {
  const [selection, setSelection] = useState(null);
  const closeButton = useRef(null);
  const returnFocus = useRef(null);
  const selected = selection?.tower;

  function selectFromDirectory(tower, trigger) {
    returnFocus.current = trigger;
    setSelection({ tower, revealOnMap: true });
  }

  const selectFromMap = useCallback((tower, trigger) => {
    returnFocus.current = trigger;
    setSelection({ tower, revealOnMap: false });
  }, []);

  function closeDetails() {
    setSelection(null);
  }

  useLayoutEffect(() => {
    if (selection) {
      closeButton.current?.focus();
    } else if (returnFocus.current) {
      returnFocus.current.focus({ preventScroll: true });
      returnFocus.current = null;
    }
  }, [selection]);

  return (
    <>
      <main
        className={selected ? 'workspace has-selection' : 'workspace'}
        onKeyDown={(event) => {
          if (event.key === 'Escape' && selected) closeDetails();
        }}
      >
        <TowerDirectory
          towers={snapshot.towers}
          hidden={Boolean(selected)}
          onSelect={selectFromDirectory}
        />
        <TowerMap
          towers={snapshot.towers}
          selected={selected}
          reveal={selection?.revealOnMap ? selected : null}
          onSelect={selectFromMap}
        />
        {selected && <TowerDetails tower={selected} onClose={closeDetails} closeButtonRef={closeButton} />}
      </main>
      <footer className="footer">
        <span>Markers use airport reference coordinates.</span>
        <a href={snapshot.sourceUrl}>FAA NASR cycle {snapshot.effectiveDate}</a>
      </footer>
    </>
  );
}

export default function App() {
  const [view, setView] = useState(viewFromHash);

  React.useEffect(() => {
    const updateView = () => setView(viewFromHash());
    window.addEventListener('hashchange', updateView);
    return () => window.removeEventListener('hashchange', updateView);
  }, []);

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <strong>ATCCast</strong>
          <span className="brand-note">Recorded air traffic control, explained</span>
        </div>
        <nav className="app-nav" aria-label="Views">
          <a href="#recordings" aria-current={view === 'recordings' ? 'page' : undefined}>Recordings</a>
          <a href="#live" aria-current={view === 'live' ? 'page' : undefined}>Live</a>
          <a href="#towers" aria-current={view === 'towers' ? 'page' : undefined}>U.S. towers</a>
        </nav>
      </header>
      {view === 'towers' ? <Towers /> : (
        <Suspense fallback={<main className="recordings-loading" role="status">Loading…</main>}>
          {view === 'live' ? <Live /> : <Recordings />}
        </Suspense>
      )}
    </div>
  );
}

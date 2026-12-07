import React, { lazy, Suspense, useCallback, useLayoutEffect, useRef, useState } from 'react';

import { TowerDetails } from './components/TowerDetails.jsx';
import { TowerDirectory } from './components/TowerDirectory.jsx';
import { TowerMap } from './map/TowerMap.jsx';
import snapshot from './data/towers.json';
import { useContextFeed } from './context/useContextFeed.js';
import './context/context.css';

const Recordings = lazy(() => import('./recordings/Recordings.jsx'));
const Live = lazy(() => import('./live/Live.jsx'));
const Home = lazy(() => import('./home/Home.jsx'));
const VIEWS = ['home', 'recordings', 'live', 'towers'];
const viewFromHash = () => VIEWS.find((view) => location.hash === `#${view}`) ?? 'home';

const towerPoint = (tower) => ({ latitude: tower.position[0], longitude: tower.position[1] });

function Towers({ context, onRetryContext }) {
  const [selection, setSelection] = useState(null);
  const closeButton = useRef(null);
  const returnFocus = useRef(null);

  function selectFromDirectory(tower, trigger) {
    returnFocus.current = trigger;
    setSelection({ tower, reveal: towerPoint(tower) });
  }

  const selectFromMap = useCallback((tower, trigger) => {
    returnFocus.current = trigger;
    setSelection({ tower, reveal: null });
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
        className={selection ? 'workspace has-selection' : 'workspace'}
        onKeyDown={(event) => {
          if (event.key === 'Escape' && selection) closeDetails();
        }}
      >
        <TowerDirectory
          towers={snapshot.towers}
          hidden={Boolean(selection)}
          onSelect={selectFromDirectory}
        />
        <TowerMap
          towers={snapshot.towers}
          selected={selection?.tower ?? null}
          reveal={selection?.reveal ?? null}
          onSelect={selectFromMap}
        />
        {selection && (
          <TowerDetails
            tower={selection.tower} context={context} onRetryContext={onRetryContext}
            onClose={closeDetails} closeButtonRef={closeButton}
          />
        )}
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
  const { context, retry } = useContextFeed();

  React.useEffect(() => {
    const updateView = () => {
      setView(viewFromHash());
      window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', updateView);
    return () => window.removeEventListener('hashchange', updateView);
  }, []);

  return (
    <div className="app">
      <header className="topbar">
        <a className="brand" href="#home" aria-current={view === 'home' ? 'page' : undefined}>
          <strong>ATCCast</strong>
          <span className="brand-note">Recorded air traffic control, explained</span>
        </a>
        <nav className="app-nav" aria-label="Views">
          <a href="#recordings" aria-current={view === 'recordings' ? 'page' : undefined}>Recordings</a>
          <a href="#live" aria-current={view === 'live' ? 'page' : undefined}>Live</a>
          <a href="#towers" aria-current={view === 'towers' ? 'page' : undefined}>U.S. towers</a>
        </nav>
      </header>
      {view === 'towers' ? <Towers context={context} onRetryContext={retry} /> : (
        <Suspense fallback={<main className="recordings-loading" role="status">Loading…</main>}>
          {view === 'live' ? <Live /> : view === 'home' ? <Home /> : <Recordings />}
        </Suspense>
      )}
    </div>
  );
}

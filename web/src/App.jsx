import React, { lazy, Suspense, useCallback, useLayoutEffect, useRef, useState } from 'react';
import { flushSync } from 'react-dom';

import { TowerDetails } from './components/TowerDetails.jsx';
import { TowerDirectory } from './components/TowerDirectory.jsx';
import { TowerMap } from './map/TowerMap.jsx';
import snapshot from './data/towers.json';
import { cycleStatus } from './data/towers.js';
import { useContextFeed } from './airport-context/useContextFeed.js';
import { PageHeader } from './shell/PageHeader.jsx';
import { Sidebar } from './shell/Sidebar.jsx';
import { usesShell, viewFromHash, VIEWS } from './shell/nav.js';
import { Metric } from './ui/Card.jsx';
import './airport-context/context.css';
import './shell/shell.css';
import './ui/ui.css';

const loadRecordings = () => import('./recordings/Recordings.jsx');
const loadLive = () => import('./live/Live.jsx');
const loadHome = () => import('./home/Home.jsx');
const Recordings = lazy(loadRecordings);
const Live = lazy(loadLive);
const Home = lazy(loadHome);

function motionReduced() {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
}

const towerPoint = (tower) => ({ latitude: tower.position[0], longitude: tower.position[1] });
const cycle = cycleStatus(snapshot.effectiveDate);
const stateCount = new Set(snapshot.towers.map((tower) => tower.state).filter(Boolean)).size;

function Towers() {
  const [selection, setSelection] = useState(null);
  const { context, retry: onRetryContext } = useContextFeed({
    station: selection?.tower.icao ?? null, active: Boolean(selection),
  });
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
    <main
      className="view towers-view"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && selection) closeDetails();
      }}
    >
      <div className="view-inner">
        <PageHeader title="U.S. towers" subtitle="Civil airports with an FAA-listed control tower. Choose one on the map or search, and listen live where a live feed is available." />
        <div className="metrics three" aria-label="Tower data at a glance">
          <Metric label="Towered airports" value={snapshot.towers.length} note="Military-only fields left out" />
          <Metric label="States and territories" value={stateCount} note="With at least one tower" />
          <Metric
            label="FAA tower list" value={cycle.value} figure={false}
            note={<>{cycle.note}. <a href={snapshot.sourceUrl}>NASR subscription</a></>}
          />
        </div>
        <div className={selection ? 'workspace has-selection' : 'workspace'}>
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
        </div>
        <p className="view-foot">Markers use airport reference coordinates from the FAA NASR cycle {snapshot.effectiveDate}.</p>
      </div>
    </main>
  );
}

export default function App() {
  const [view, setView] = useState(() => viewFromHash(location.hash));
  const routeRef = useRef(view);
  const navigationId = useRef(0);
  routeRef.current = view;

  const navigate = useCallback(async (hash, { addHistory = true } = {}) => {
    const targetView = viewFromHash(hash);
    const currentView = routeRef.current;
    const id = ++navigationId.current;
    const canTransition = typeof document.startViewTransition === 'function' && !motionReduced();
    const preload = targetView === 'live' ? loadLive()
      : targetView === 'recordings' ? loadRecordings()
        : targetView === 'home' ? loadHome() : Promise.resolve();

    await preload.catch(() => {});
    if (id !== navigationId.current) return;

    const update = () => {
      if (addHistory) history.pushState(null, '', hash);
      routeRef.current = targetView;
      flushSync(() => setView(targetView));
      window.scrollTo(0, 0);
    };
    if (canTransition && currentView !== targetView) document.startViewTransition(update);
    else update();
  }, []);

  function handleNavigation(event) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const anchor = event.target instanceof Element ? event.target.closest('a[href^="#"]') : null;
    if (!anchor || anchor.target === '_blank' || anchor.hasAttribute('download')) return;
    const destination = new URL(anchor.href, location.href);
    if (destination.origin !== location.origin || destination.pathname !== location.pathname) return;
    const hash = destination.hash;
    const id = hash.slice(1).split('?')[0];
    if (!VIEWS.some((item) => item.id === id) || viewFromHash(hash) === view) return;
    event.preventDefault();
    void navigate(hash);
  }

  React.useEffect(() => {
    const updateView = () => {
      const nextView = viewFromHash(location.hash);
      if (nextView === routeRef.current) {
        window.scrollTo(0, 0);
        return;
      }
      void navigate(location.hash, { addHistory: false });
    };
    window.addEventListener('hashchange', updateView);
    return () => window.removeEventListener('hashchange', updateView);
  }, [navigate]);

  const loading = <main className="view view-loading" role="status">Loading…</main>;
  if (!usesShell(view)) {
    return <div className="site-root" onClick={handleNavigation}><Suspense fallback={loading}><Home /></Suspense></div>;
  }
  return (
    <div className="site-root" onClick={handleNavigation}>
      <div className="app-shell">
        <Sidebar view={view} />
        {view === 'towers' ? <Towers /> : (
          <Suspense fallback={loading}>
            {view === 'live' ? <Live /> : <Recordings />}
          </Suspense>
        )}
      </div>
    </div>
  );
}

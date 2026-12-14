import React, { lazy, Suspense, useCallback, useRef, useState } from 'react';
import { flushSync } from 'react-dom';

import { Sidebar } from './shell/Sidebar.jsx';
import { usesShell, viewFromHash, VIEWS } from './shell/nav.js';
import './airport-context/context.css';
import './shell/shell.css';
import './ui/ui.css';

const loadRecordings = () => import('./recordings/Recordings.jsx');
const loadLive = () => import('./live/Live.jsx');
const loadHome = () => import('./home/Home.jsx');
const loadTowers = () => import('./components/TowersPage.jsx');
const Recordings = lazy(loadRecordings);
const Live = lazy(loadLive);
const Home = lazy(loadHome);
const TowersPage = lazy(loadTowers);

function motionReduced() {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
}

export default function App() {
  const [view, setView] = useState(() => viewFromHash(location.hash));
  const routeRef = useRef(view);
  const navigationId = useRef(0);
  const towerWarmup = useRef(null);
  routeRef.current = view;

  function warmTowers() {
    if (!towerWarmup.current) {
      towerWarmup.current = loadTowers()
        .then(({ preloadTowerMap }) => preloadTowerMap())
        .catch(() => { towerWarmup.current = null; });
    }
    return towerWarmup.current;
  }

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

  function preloadTowerOnIntent(event) {
    const anchor = event.target instanceof Element ? event.target.closest('a[href^="#"]') : null;
    if (!anchor) return;
    const id = new URL(anchor.href, location.href).hash.slice(1).split('?')[0];
    if (id === 'towers') void warmTowers();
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
    return <div className="site-root" onClick={handleNavigation} onPointerOver={preloadTowerOnIntent} onFocusCapture={preloadTowerOnIntent}><Suspense fallback={loading}><Home /></Suspense></div>;
  }
  return (
    <div className="site-root" onClick={handleNavigation} onPointerOver={preloadTowerOnIntent} onFocusCapture={preloadTowerOnIntent}>
      <div className="app-shell">
        <Sidebar view={view} />
        <Suspense fallback={loading}>
          {view === 'live' ? <Live /> : view === 'recordings' ? <Recordings /> : <TowersPage />}
        </Suspense>
      </div>
    </div>
  );
}

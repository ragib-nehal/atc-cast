import React, { useCallback, useLayoutEffect, useRef, useState } from 'react';

import { TowerDetails } from './components/TowerDetails.jsx';
import { TowerDirectory } from './components/TowerDirectory.jsx';
import { TowerMap } from './map/TowerMap.jsx';
import snapshot from './data/towers.json';

export default function App() {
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
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-icon" aria-hidden="true"><span className="tower-art" /></span>
          <strong>ATCCast</strong>
        </div>
      </header>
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
        <a href={snapshot.sourceUrl}>FAA NASR · {snapshot.effectiveDate}</a>
      </footer>
    </div>
  );
}

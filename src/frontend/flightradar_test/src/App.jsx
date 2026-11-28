import React, { useCallback, useState } from 'react';

import { TowerDirectory } from './components/TowerDirectory.jsx';
import { TowerMap } from './map/TowerMap.jsx';
import snapshot from './data/towers.json';

export default function App() {
  const [selected, setSelected] = useState(null);
  const [reveal, setReveal] = useState(null);

  const selectFromMap = useCallback((tower) => {
    setSelected(tower);
  }, []);

  function selectFromDirectory(tower) {
    setSelected(tower);
    setReveal({ tower });
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-icon" aria-hidden="true"><span className="tower-art" /></span>
          <span>ATC <strong>Plain English</strong></span>
        </div>
        <span className="topbar-context">Tower map</span>
        <span className="intended-use">Educational use only</span>
      </header>
      <main className="workspace">
        <TowerDirectory
          towers={snapshot.towers}
          selected={selected}
          onSelect={selectFromDirectory}
        />
        <TowerMap
          towers={snapshot.towers}
          selected={selected}
          reveal={reveal}
          onSelect={selectFromMap}
        />
      </main>
      <footer className="footer">
        <span>Markers use airport reference coordinates.</span>
        <a href={snapshot.sourceUrl}>FAA NASR · {snapshot.effectiveDate}</a>
      </footer>
    </div>
  );
}

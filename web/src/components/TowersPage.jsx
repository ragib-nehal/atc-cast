import React, { useCallback, useLayoutEffect, useRef, useState } from 'react';

import { TowerDetails } from './TowerDetails.jsx';
import { TowerDirectory } from './TowerDirectory.jsx';
import { TowerMap, preloadTowerMap } from '../map/TowerMap.jsx';
import snapshot from '../data/towers.json';
import { cycleStatus } from '../data/towers.js';
import { useContextFeed } from '../airport-context/useContextFeed.js';
import { PageHeader } from '../shell/PageHeader.jsx';
import { Metric } from '../ui/Card.jsx';

export { preloadTowerMap };

const towerPoint = (tower) => ({ latitude: tower.position[0], longitude: tower.position[1] });
const cycle = cycleStatus(snapshot.effectiveDate);
const stateCount = new Set(snapshot.towers.map((tower) => tower.state).filter(Boolean)).size;

export default function TowersPage() {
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

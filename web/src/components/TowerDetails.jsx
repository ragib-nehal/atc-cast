import React from 'react';

import { towerName, towerPlace } from '../data/towers.js';
import { AirportContext } from '../airport-context/AirportContext.jsx';
import { TowerLive } from '../live/TowerLive.jsx';

function formatCoordinate(value, positive, negative) {
  return `${Math.abs(value).toFixed(4)}° ${value < 0 ? negative : positive}`;
}

export function TowerDetails({ tower, context, onRetryContext, onClose, closeButtonRef }) {
  const [latitude, longitude] = tower.position;
  const location = towerPlace(tower);

  return (
    <aside className="tower-details" aria-labelledby="tower-details-name">
      <div className="details-header">
        <span className="details-icon" aria-hidden="true"><span className="tower-art" /></span>
        <button
          className="details-close"
          type="button"
          aria-label="Close tower details"
          ref={closeButtonRef}
          onClick={onClose}
        >
          <span aria-hidden="true">×</span>
        </button>
      </div>
      <h2 id="tower-details-name">{towerName(tower)}</h2>
      {location && <p className="details-location">{location}</p>}
      <dl className="details-facts">
        <div><dt>FAA identifier</dt><dd>{tower.id}</dd></div>
        {tower.icao && <div><dt>ICAO identifier</dt><dd>{tower.icao}</dd></div>}
        <div className="details-wide">
          <dt>Airport reference point</dt>
          <dd>{formatCoordinate(latitude, 'N', 'S')}, {formatCoordinate(longitude, 'E', 'W')}</dd>
        </div>
      </dl>
      {tower.icao && <TowerLive icao={tower.icao} />}
      {context.state !== 'off' && (
        <AirportContext place={{ faaCode: tower.id, icao: tower.icao }} context={context} onRetry={onRetryContext} />
      )}
    </aside>
  );
}

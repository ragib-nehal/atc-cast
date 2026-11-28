import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';

import { addBaseMap } from './BaseMap.js';
import { REGIONS } from './regions.js';
import { TowerLayer } from './TowerLayer.jsx';

function fitRegion(map, region, fitting) {
  map.stop();
  fitting.current = true;
  map.fitBounds(region.bounds, { padding: [16, 44], animate: false });
  fitting.current = false;
}

export function TowerMap({ towers, selected, reveal, onSelect, children }) {
  const node = useRef(null);
  const [map, setMap] = useState(null);
  const [region, setRegion] = useState(REGIONS[0]);
  const activeRegion = useRef(REGIONS[0]);
  const fitting = useRef(false);

  useEffect(() => {
    const instance = L.map(node.current, {
      zoomControl: false,
      zoomSnap: 0.25,
      minZoom: 1,
      maxZoom: 19,
      maxBounds: [[-75, -200], [83, 200]],
      maxBoundsViscosity: 0.65,
    });
    fitRegion(instance, activeRegion.current, fitting);
    addBaseMap(instance);
    instance.on('dragstart zoomstart', () => {
      if (fitting.current) return;
      activeRegion.current = null;
      setRegion(null);
    });
    const resize = new ResizeObserver(() => {
      instance.invalidateSize();
      if (activeRegion.current) fitRegion(instance, activeRegion.current, fitting);
    });
    resize.observe(node.current);
    setMap(instance);
    return () => {
      resize.disconnect();
      instance.remove();
    };
  }, []);

  useEffect(() => {
    if (!reveal || !map) return;
    activeRegion.current = null;
    setRegion(null);
    map.stop();
    map.setView(reveal.position, Math.max(map.getZoom(), 10));
  }, [map, reveal]);

  function goToRegion(next) {
    if (!map) return;
    activeRegion.current = next;
    setRegion(next);
    fitRegion(map, next, fitting);
  }

  function zoom(direction) {
    if (!map) return;
    activeRegion.current = null;
    setRegion(null);
    map.setZoom(map.getZoom() + direction);
  }

  return (
    <section className="map-panel" aria-label="U.S. tower map">
      <div className="map-surface" ref={node} aria-label="Interactive map. Use arrow keys to pan and plus or minus to zoom." />
      {map && <TowerLayer map={map} towers={towers} selected={selected} onSelect={onSelect} />}
      {map && typeof children === 'function' && children(map)}
      <nav className="map-regions" aria-label="Map regions">
        {REGIONS.map((item) => (
          <button type="button" key={item.label} aria-pressed={item === region} onClick={() => goToRegion(item)}>
            {item.label}
          </button>
        ))}
      </nav>
      <div className="map-caption">
        <span className="map-legend-icon" aria-hidden="true"><span className="tower-art" /></span>
        <span>Airport control tower</span>
      </div>
      <div className="map-zoom" aria-label="Zoom">
        <button type="button" aria-label="Zoom in" onClick={() => zoom(1)}>+</button>
        <button type="button" aria-label="Zoom out" onClick={() => zoom(-1)}>−</button>
      </div>
    </section>
  );
}

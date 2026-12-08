import React, { useEffect, useRef, useState } from 'react';
import 'maplibre-gl/dist/maplibre-gl.css';
// MapLibre finds its worker beside its own module, which Vite relocates, so name the file.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';

import { towerName } from '../data/towers.js';
import { regionBounds, STYLE_URL, tintBasemap } from './mapStyle.js';
import { REGIONS } from './regions.js';

const reducedMotion = () => typeof window.matchMedia === 'function'
  && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** A tooltip built with text nodes, never HTML, since names come from data. */
function tip(title, detail) {
  const box = document.createElement('div');
  const strong = document.createElement('strong');
  strong.textContent = title;
  const span = document.createElement('span');
  span.textContent = detail;
  box.append(strong, span);
  return box;
}

/**
 * The Towers map: MapLibre over OpenFreeMap's Positron, tinted to the palette.
 * One focusable marker for each airport with an FAA control tower.
 */
export function TowerMap({ towers, selected, reveal, onSelect }) {
  const node = useRef(null);
  const mapRef = useRef(null);
  const markers = useRef(new Map());
  const callbacks = useRef({ onSelect });
  callbacks.current = { onSelect };
  const [status, setStatus] = useState('loading');
  const [region, setRegion] = useState(REGIONS[0]);
  const activeRegion = useRef(REGIONS[0]);

  useEffect(() => {
    let cancelled = false;
    let resize;
    import('maplibre-gl').then((maplibre) => {
      if (cancelled || !node.current) return;
      maplibre.setWorkerUrl(workerUrl);
      const map = new maplibre.Map({
        container: node.current,
        style: STYLE_URL,
        bounds: regionBounds(activeRegion.current),
        fitBoundsOptions: { padding: { top: 16, bottom: 16, left: 44, right: 44 } },
        attributionControl: { compact: true },
        minZoom: 1,
        maxZoom: 18,
      });
      mapRef.current = map;
      let loaded = false;
      // A style that can't be fetched errors and never fires load. One failed tile
      // also errors; the map still works, so that is not a failure.
      map.on('error', (event) => {
        if (!loaded && !cancelled && !('tile' in event)) setStatus('failed');
      });
      map.on('movestart', (event) => {
        if (!event.originalEvent) return;
        activeRegion.current = null;
        setRegion(null);
      });
      resize = new ResizeObserver(() => {
        map.resize();
        if (activeRegion.current) map.fitBounds(regionBounds(activeRegion.current), { padding: 32, animate: false });
      });
      resize.observe(node.current);

      // Towers: DOM markers with their own labels. They are out of the tab order (583 stops would
      // bury the page); the directory list beside the map is the keyboard route to every tower.
      const tooltip = new maplibre.Popup({ closeButton: false, closeOnClick: false, offset: 14, className: 'map-tip' });
      for (const tower of towers) {
        const label = `${tower.id}, ${towerName(tower)}`;
        const element = document.createElement('button');
        element.type = 'button';
        element.className = 'tower-marker';
        element.setAttribute('aria-label', label);
        element.setAttribute('aria-pressed', 'false');
        element.tabIndex = -1;
        element.innerHTML = '<span class="tower-art" aria-hidden="true"></span>';
        const lngLat = [tower.position[1], tower.position[0]];
        element.addEventListener('click', (event) => {
          event.stopPropagation();
          tooltip.remove();
          callbacks.current.onSelect(tower, element);
        });
        element.addEventListener('mouseenter', () => tooltip.setLngLat(lngLat).setDOMContent(tip(tower.id, towerName(tower))).addTo(map));
        element.addEventListener('mouseleave', () => tooltip.remove());
        const marker = new maplibre.Marker({ element }).setLngLat(lngLat).addTo(map);
        markers.current.set(tower.id, marker);
      }

      map.on('load', () => {
        loaded = true;
        tintBasemap(map);
        if (!cancelled) setStatus('ready');
      });
    }).catch(() => {
      if (!cancelled) setStatus('failed');
    });
    return () => {
      cancelled = true;
      resize?.disconnect();
      markers.current = new Map();
      mapRef.current?.remove();
      mapRef.current = null;
    };
  }, [towers]);

  // Selection: the chosen tower's marker is highlighted.
  const selectedTowerId = selected?.id ?? null;
  useEffect(() => {
    const marker = markers.current.get(selectedTowerId);
    if (!marker) return undefined;
    const element = marker.getElement();
    element.classList.add('is-selected');
    element.setAttribute('aria-pressed', 'true');
    element.style.zIndex = '2';
    return () => {
      element.classList.remove('is-selected');
      element.setAttribute('aria-pressed', 'false');
      element.style.zIndex = '';
    };
  }, [selectedTowerId, status]);

  useEffect(() => {
    const map = mapRef.current;
    if (!reveal || !map) return;
    activeRegion.current = null;
    setRegion(null);
    const target = { center: [reveal.longitude, reveal.latitude], zoom: Math.max(map.getZoom(), 10) };
    map.stop();
    if (reducedMotion()) map.jumpTo(target);
    else map.flyTo({ ...target, duration: 1200 });
  }, [reveal, status]);

  function goToRegion(next) {
    const map = mapRef.current;
    if (!map) return;
    activeRegion.current = next;
    setRegion(next);
    map.fitBounds(regionBounds(next), { padding: 32, animate: !reducedMotion() });
  }

  function zoom(direction) {
    const map = mapRef.current;
    if (!map) return;
    activeRegion.current = null;
    setRegion(null);
    if (direction > 0) map.zoomIn();
    else map.zoomOut();
  }

  return (
    <section className="map-panel" aria-label="U.S. tower map" data-map-status={status}>
      <div className="map-surface" ref={node} aria-label="Interactive map of airport control towers" role="region" />
      <nav className="map-regions" aria-label="Map regions">
        {REGIONS.map((item) => (
          <button type="button" key={item.label} aria-pressed={item === region} onClick={() => goToRegion(item)}>
            {item.label}
          </button>
        ))}
      </nav>
      <div className="map-caption">
        <span className="map-legend-icon" aria-hidden="true"><span className="tower-art" /></span>
        <span>Control tower</span>
      </div>
      <div className="map-zoom" aria-label="Zoom">
        <button type="button" aria-label="Zoom in" onClick={() => zoom(1)}>+</button>
        <button type="button" aria-label="Zoom out" onClick={() => zoom(-1)}>−</button>
      </div>
      {status === 'loading' && <p className="map-note" role="status">Loading the map…</p>}
      {status === 'failed' && (
        <p className="map-note" role="status">The map can’t load right now. Search and tower details still work.</p>
      )}
    </section>
  );
}

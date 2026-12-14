import React, { useEffect, useRef, useState } from 'react';
import 'maplibre-gl/dist/maplibre-gl.css';
// MapLibre finds its worker beside its own module, which Vite relocates, so name the file.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';

import { towerName } from '../data/towers.js';
import { regionBounds, STYLE_URL, tintBasemap } from './mapStyle.js';
import { REGIONS } from './regions.js';

const SOURCE_ID = 'airport-towers';
const MARKER_LAYER = 'airport-tower-markers';
const HOVER_LAYER = 'airport-tower-hover';
const SELECTED_LAYER = 'airport-tower-selected';
const MARKER_IMAGE = 'airport-tower-sprite';
const ACTIVE_IMAGE = 'airport-tower-sprite-active';
const BATCH_SIZE = 30;
const BATCH_DELAY_MS = 45;
const ICON_SIZE_STOPS = [[1, 0.28], [3, 0.4], [5, 0.58], [8, 0.85], [11, 1.1], [14, 1.4], [17, 1.7]];

let maplibrePromise;
function loadMapLibre() {
  if (!maplibrePromise) {
    maplibrePromise = import('maplibre-gl').catch((error) => {
      maplibrePromise = null;
      throw error;
    });
  }
  return maplibrePromise;
}

export function preloadTowerMap() {
  return loadMapLibre();
}

const reducedMotion = () => typeof window.matchMedia === 'function'
  && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** A tiny SVG version of the tower sprite, rasterized once for MapLibre's symbol layer. */
function spriteSvg(active = false) {
  const fill = active ? '#ffffff' : '#1d3354';
  const windows = active ? '#3d6e9e' : '#ffffff';
  return `<svg xmlns="http://www.w3.org/2000/svg" width="30" height="32" viewBox="0 0 30 32">
    ${active ? '<circle cx="15" cy="16" r="14" fill="#3d6e9e" stroke="#ffffff" stroke-width="2"/>' : ''}
    <path d="M13 1h4v3h11l-4 6h-4l2.2 8h4.2v3H3.6v-3h4.2L10 10H6L2 4h11z" fill="${fill}" stroke="${active ? '#3d6e9e' : '#ffffff'}" stroke-width=".8" stroke-linejoin="round"/>
    <path d="M10 6.7h2.2v2H10zm3.9 0h2.2v2h-2.2zm3.9 0H20v2h-2.2z" fill="${windows}"/>
  </svg>`;
}

function rasterizeSvg(svg, width, height) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => {
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const context = canvas.getContext('2d');
      if (!context) {
        reject(new Error('Could not create a canvas context for tower sprites.'));
        return;
      }
      context.drawImage(image, 0, 0, width, height);
      resolve(context.getImageData(0, 0, width, height));
    };
    image.onerror = () => reject(new Error('Could not rasterize the tower sprite.'));
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  });
}

async function addTowerSprites(map) {
  const [regular, active] = await Promise.all([
    rasterizeSvg(spriteSvg(), 60, 64),
    rasterizeSvg(spriteSvg(true), 60, 64),
  ]);
  map.addImage(MARKER_IMAGE, regular, { pixelRatio: 2 });
  map.addImage(ACTIVE_IMAGE, active, { pixelRatio: 2 });
}

function markerSizeAtZoom(zoom) {
  const first = ICON_SIZE_STOPS[0];
  const last = ICON_SIZE_STOPS[ICON_SIZE_STOPS.length - 1];
  if (zoom <= first[0]) return first[1];
  if (zoom >= last[0]) return last[1];
  const nextIndex = ICON_SIZE_STOPS.findIndex(([stop]) => stop >= zoom);
  const [fromZoom, fromSize] = ICON_SIZE_STOPS[nextIndex - 1];
  const [toZoom, toSize] = ICON_SIZE_STOPS[nextIndex];
  const progress = (zoom - fromZoom) / (toZoom - fromZoom);
  return fromSize + (toSize - fromSize) * progress;
}

function addMarkerLayer(map, id, image, filter, iconSize) {
  map.addLayer({
    id,
    type: 'symbol',
    source: SOURCE_ID,
    ...(filter ? { filter } : {}),
    layout: {
      'icon-image': image,
      'icon-size': iconSize,
      'icon-anchor': 'center',
      'icon-allow-overlap': true,
      'icon-ignore-placement': true,
    },
  });
}

const noTowerFilter = ['==', ['get', 'airportId'], '__none__'];
const towerFilter = (id) => id ? ['==', ['get', 'airportId'], id] : noTowerFilter;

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
 * Airport sprites share a single symbol layer and are revealed east to west in small batches.
 */
export function TowerMap({ towers, selected, reveal, onSelect }) {
  const node = useRef(null);
  const mapRef = useRef(null);
  const callbacks = useRef({ onSelect });
  callbacks.current = { onSelect };
  const selectedId = useRef(null);
  const hoveredId = useRef(null);
  const popupRef = useRef(null);
  const [status, setStatus] = useState('loading');
  const [region, setRegion] = useState(REGIONS[0]);
  const activeRegion = useRef(REGIONS[0]);

  useEffect(() => {
    let cancelled = false;
    let resize;
    let revealTimer;
    const byId = new Map(towers.map((tower) => [tower.id, tower]));
    const features = [...towers]
      .sort((a, b) => b.position[1] - a.position[1])
      .map((tower) => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [tower.position[1], tower.position[0]] },
        properties: { airportId: tower.id },
      }));

    loadMapLibre().then((maplibre) => {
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
      const tooltip = new maplibre.Popup({ closeButton: false, closeOnClick: false, offset: 14, className: 'map-tip' });
      popupRef.current = tooltip;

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

      map.on('load', async () => {
        loaded = true;
        try {
          tintBasemap(map);
          await addTowerSprites(map);
          if (cancelled) return;

          map.addSource(SOURCE_ID, {
            type: 'geojson',
            data: { type: 'FeatureCollection', features: [] },
          });
          let iconSize = markerSizeAtZoom(map.getZoom());
          addMarkerLayer(map, MARKER_LAYER, MARKER_IMAGE, undefined, iconSize);
          addMarkerLayer(map, HOVER_LAYER, ACTIVE_IMAGE, noTowerFilter, iconSize);
          addMarkerLayer(map, SELECTED_LAYER, ACTIVE_IMAGE, noTowerFilter, iconSize);
          map.on('zoom', () => {
            const nextSize = markerSizeAtZoom(map.getZoom());
            if (Math.abs(nextSize - iconSize) < 0.008) return;
            iconSize = nextSize;
            for (const layer of [MARKER_LAYER, HOVER_LAYER, SELECTED_LAYER]) {
              map.setLayoutProperty(layer, 'icon-size', nextSize);
            }
          });

          map.on('click', MARKER_LAYER, (event) => {
            const id = event.features?.[0]?.properties?.airportId;
            const tower = byId.get(id);
            if (!tower) return;
            tooltip.remove();
            map.getCanvas().focus({ preventScroll: true });
            callbacks.current.onSelect(tower, map.getCanvas());
          });
          map.on('mousemove', MARKER_LAYER, (event) => {
            const feature = event.features?.[0];
            const id = feature?.properties?.airportId;
            const tower = byId.get(id);
            if (!tower) return;
            map.getCanvas().style.cursor = 'pointer';
            if (hoveredId.current === id) return;
            hoveredId.current = id;
            if (id !== selectedId.current) map.setFilter(HOVER_LAYER, towerFilter(id));
            tooltip.setLngLat(feature.geometry.coordinates).setDOMContent(tip(tower.id, towerName(tower))).addTo(map);
          });
          map.on('mouseleave', MARKER_LAYER, () => {
            hoveredId.current = null;
            map.getCanvas().style.cursor = '';
            map.setFilter(HOVER_LAYER, noTowerFilter);
            tooltip.remove();
          });

          setStatus('ready');
          let index = 0;
          let revealed = [];
          const batchSize = reducedMotion() ? features.length : BATCH_SIZE;
          const initialDelay = reducedMotion() ? 0 : 70;
          const revealBatch = () => {
            if (cancelled) return;
            const next = features.slice(index, index + batchSize);
            revealed = revealed.concat(next);
            index += next.length;
            map.getSource(SOURCE_ID)?.setData({ type: 'FeatureCollection', features: revealed });
            if (index < features.length) revealTimer = window.setTimeout(revealBatch, BATCH_DELAY_MS);
          };
          revealTimer = window.setTimeout(revealBatch, initialDelay);
        } catch {
          if (!cancelled) setStatus('failed');
        }
      });
    }).catch(() => {
      if (!cancelled) setStatus('failed');
    });

    return () => {
      cancelled = true;
      clearTimeout(revealTimer);
      hoveredId.current = null;
      resize?.disconnect();
      popupRef.current?.remove();
      popupRef.current = null;
      mapRef.current?.remove();
      mapRef.current = null;
    };
  }, [towers]);

  const selectedTowerId = selected?.id ?? null;
  useEffect(() => {
    const map = mapRef.current;
    if (status !== 'ready' || !map) return;
    selectedId.current = selectedTowerId;
    hoveredId.current = null;
    map.getCanvas().style.cursor = '';
    popupRef.current?.remove();
    map.setFilter(SELECTED_LAYER, towerFilter(selectedTowerId));
    map.setFilter(HOVER_LAYER, noTowerFilter);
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

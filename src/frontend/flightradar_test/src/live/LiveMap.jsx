import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';

import { addBaseMap } from '../map/BaseMap.js';
import { TowerLayer } from '../map/TowerLayer.jsx';
import { STALE_S, estimatePosition, greatCircle, normalizeCallsign } from './flight.js';

const PLANE = 'M0-10L1.6-3.2L9-.5V1.6L1.6.4L1.2 6L4 8V9.4L0 8.4L-4 9.4V8L-1.2 6L-1.6.4L-9 1.6V-.5L-1.6-3.2Z';
const still = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const noop = () => {};

function aircraftIcon(aircraft) {
  return L.divIcon({
    className: 'aircraft-marker',
    html: `<span class="aircraft-turn"><svg viewBox="-12 -12 24 24" aria-hidden="true"><path d="${PLANE}"/></svg></span>` +
      '<span class="aircraft-tag"></span>',
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  });
}

/**
 * Leaflet map for the Live tab. Aircraft move every animation frame by dead reckoning
 * from their last report, blending to each new report over 1.5 s.
 */
export function LiveMap({ box, aircraft, selectedId, flight, towers, talking = {}, onSelect }) {
  const node = useRef(null);
  const [map, setMap] = useState(null);
  const markers = useRef(new Map());
  const route = useRef(null);
  const selectRef = useRef(onSelect);
  const talkingRef = useRef(talking);
  talkingRef.current = talking;
  selectRef.current = onSelect;

  useEffect(() => {
    const instance = L.map(node.current, { zoomControl: false, zoomSnap: 0.25, minZoom: 2, maxZoom: 14, worldCopyJump: true });
    instance.setView([45, 0], 3);
    addBaseMap(instance);
    instance.on('click', () => selectRef.current(null));
    const resize = new ResizeObserver(() => instance.invalidateSize());
    resize.observe(node.current);
    route.current = {
      planned: L.polyline([], { className: 'route-planned', interactive: false }).addTo(instance),
      flown: L.polyline([], { className: 'route-flown', interactive: false }).addTo(instance),
      airports: L.layerGroup().addTo(instance),
    };
    setMap(instance);
    return () => {
      resize.disconnect();
      instance.remove();
    };
  }, []);

  // Fly to the channel's area when it changes.
  useEffect(() => {
    if (!map || !box) return;
    const [south, west, north, east] = box;
    map.flyToBounds([[south, west], [north, east]], { padding: [20, 20], duration: still ? 0 : 1.2 });
  }, [map, box?.join(',')]);

  // Keep one marker per aircraft; remember where it was drawn so new reports blend in.
  useEffect(() => {
    if (!map) return;
    const seen = new Set();
    const now = performance.now();
    for (const item of aircraft) {
      seen.add(item.icao24);
      let entry = markers.current.get(item.icao24);
      if (!entry) {
        const marker = L.marker([item.latitude, item.longitude], {
          icon: aircraftIcon(item), keyboard: true, title: item.callsign || item.icao24, riseOnHover: true,
        }).addTo(map);
        marker.on('click', () => selectRef.current(item.icao24));
        entry = { marker };
        markers.current.set(item.icao24, entry);
      }
      entry.from = entry.shown;
      entry.blendStart = now;
      entry.data = item;
      const element = entry.marker.getElement();
      element.querySelector('.aircraft-tag').textContent = item.callsign || item.icao24;
      element.classList.toggle('ground', item.on_ground);
      element.setAttribute('aria-label', `${item.callsign || 'No callsign'}, aircraft ${item.icao24}`);
    }
    for (const [icao, entry] of markers.current) {
      if (seen.has(icao) || icao === selectedId) continue;
      entry.marker.remove();
      markers.current.delete(icao);
    }
  }, [map, aircraft, selectedId]);

  useEffect(() => {
    if (!map) return undefined;
    let frame = 0;
    const draw = (now) => {
      const seconds = Date.now() / 1000;
      for (const [icao, entry] of markers.current) {
        const target = estimatePosition(entry.data, seconds, still);
        let point = target;
        if (entry.from && !still) {
          const t = Math.min(1, (now - entry.blendStart) / 1500);
          const k = 1 - (1 - t) ** 3;
          point = [entry.from[0] + (target[0] - entry.from[0]) * k, entry.from[1] + (target[1] - entry.from[1]) * k];
          if (t >= 1) entry.from = null;
        }
        entry.shown = point;
        entry.marker.setLatLng(point);
        const element = entry.marker.getElement();
        element.firstChild.style.transform = `rotate(${entry.data.true_track_deg ?? 0}deg)`;
        element.classList.toggle('stale', seconds - entry.data.last_contact > STALE_S);
        element.classList.toggle('selected', icao === selectedId);
        const until = talkingRef.current[normalizeCallsign(entry.data.callsign)];
        element.classList.toggle('talking', Boolean(until && until > Date.now()));
      }
      const selected = markers.current.get(selectedId);
      const destination = flight?.reference?.route?.airports?.filter((a) => a.latitude != null).at(-1);
      if (selected?.shown && destination && !selected.data.on_ground) {
        const remaining = greatCircle(selected.shown, [destination.latitude, destination.longitude]);
        route.current.planned.setLatLngs(remaining);
      } else {
        route.current.planned.setLatLngs([]);
      }
      if (selected?.shown && flight?.track?.status === 'ok') {
        route.current.flown.setLatLngs([...flight.track.path.map((p) => [p.latitude, p.longitude]), selected.shown]);
      } else {
        route.current.flown.setLatLngs([]);
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [map, selectedId, flight]);

  // Airports on the route, and a view that fits the whole flight when it opens.
  useEffect(() => {
    if (!map) return;
    node.current.classList.toggle('has-selection', Boolean(selectedId));
    route.current.airports.clearLayers();
    const stops = flight?.reference?.route?.airports?.filter((a) => a.latitude != null) ?? [];
    stops.forEach((airport, index) => {
      L.circleMarker([airport.latitude, airport.longitude], {
        radius: 6, className: index === 0 ? 'route-airport origin' : 'route-airport', interactive: false,
      }).bindTooltip(`${airport.code} ${airport.location || airport.name || ''}`.trim(), {
        permanent: true, direction: 'right', offset: [8, 0], className: 'route-label',
      }).addTo(route.current.airports);
    });
    const selected = markers.current.get(selectedId);
    if (!flight || !selected) return;
    const points = [
      ...(flight.track?.status === 'ok' ? flight.track.path.map((p) => [p.latitude, p.longitude]) : []),
      ...stops.map((a) => [a.latitude, a.longitude]),
      [selected.data.latitude, selected.data.longitude],
    ];
    if (points.length > 1) map.flyToBounds(points, { padding: [40, 40], duration: still ? 0 : 1.1, maxZoom: 9 });
  }, [map, flight, selectedId]);

  function zoom(direction) {
    map?.setZoom(map.getZoom() + direction);
  }

  return (
    <section className="map-panel live-map" aria-label="Live aircraft map">
      <div className="map-surface" ref={node} aria-label="Map. Use arrow keys to pan and plus or minus to zoom. Tab to an aircraft and press Enter to open it." />
      {map && towers.length > 0 && <TowerLayer map={map} towers={towers} selected={null} onSelect={noop} />}
      <div className="map-zoom" aria-label="Zoom">
        <button type="button" aria-label="Zoom in" onClick={() => zoom(1)}>+</button>
        <button type="button" aria-label="Zoom out" onClick={() => zoom(-1)}>−</button>
      </div>
    </section>
  );
}

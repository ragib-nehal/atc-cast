import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { towerName } from '../data/towers.js';
import { DotGlobe } from '../map/DotGlobe.jsx';
import { boxBounds, GLOBE_COLORS } from '../map/globe.js';
import { STALE_S, estimatePosition, greatCircle, normalizeCallsign } from './flight.js';

const PLANE = 'M0-10L1.6-3.2L9-.5V1.6L1.6.4L1.2 6L4 8V9.4L0 8.4L-4 9.4V8L-1.2 6L-1.6.4L-9 1.6V-.5L-1.6-3.2Z';
const still = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const EMPTY = { type: 'FeatureCollection', features: [] };
/** How route lines are painted; the map key draws its samples from the same values. */
const ROUTE_PAINT = {
  flown: { color: GLOBE_COLORS.signal, width: 3 },
  planned: { color: '#4a4b48', width: 2, dash: [3, 2.5] },
};
// flight.js works in [lat, lon] pairs; GeoJSON wants [lon, lat].
const line = (points) => ({
  type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: points.map(([lat, lon]) => [lon, lat]) },
});
const collection = (features) => ({ type: 'FeatureCollection', features });
/** The last planned airport with a position: where the dashed remainder of a route points. */
const destinationOf = (flight) => flight?.reference?.route?.airports?.filter((a) => a.latitude != null).at(-1);
/** A flight's flown path up to where its marker is drawn now, and the great circle on to its destination. */
function routeLines(entry, flight, destination) {
  const flown = flight?.track?.status === 'ok'
    ? line([...flight.track.path.map((p) => [p.latitude, p.longitude]), entry.shown]) : null;
  const planned = destination && !entry.data.on_ground
    ? line(greatCircle(entry.shown, [destination.latitude, destination.longitude])) : null;
  return { flown, planned };
}

function aircraftElement() {
  const element = document.createElement('button');
  element.type = 'button';
  element.className = 'aircraft-marker';
  element.innerHTML = `<span class="aircraft-turn"><svg viewBox="-12 -12 24 24" aria-hidden="true"><path d="${PLANE}"/></svg></span>`
    + '<span class="aircraft-tag"></span>';
  return element;
}

/** Route lines live in the style, so they are added again whenever the style is replaced. */
function addRouteLayers(map) {
  if (map.getSource('route-flown')) return;
  // Planes heard on the channel: quieter lines, drawn under the selected flight's.
  map.addSource('heard-flown', { type: 'geojson', data: EMPTY });
  map.addSource('heard-planned', { type: 'geojson', data: EMPTY });
  map.addLayer({
    id: 'heard-planned', type: 'line', source: 'heard-planned',
    paint: { 'line-color': ROUTE_PAINT.planned.color, 'line-width': 1.5, 'line-opacity': 0.55, 'line-dasharray': ROUTE_PAINT.planned.dash },
  });
  map.addLayer({
    id: 'heard-flown', type: 'line', source: 'heard-flown',
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': ROUTE_PAINT.flown.color, 'line-width': 2, 'line-opacity': 0.6 },
  });
  map.addSource('route-flown', { type: 'geojson', data: EMPTY });
  map.addSource('route-planned', { type: 'geojson', data: EMPTY });
  map.addLayer({
    id: 'route-planned', type: 'line', source: 'route-planned',
    paint: { 'line-color': ROUTE_PAINT.planned.color, 'line-width': ROUTE_PAINT.planned.width, 'line-dasharray': ROUTE_PAINT.planned.dash },
  });
  map.addLayer({
    id: 'route-flown', type: 'line', source: 'route-flown',
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': ROUTE_PAINT.flown.color, 'line-width': ROUTE_PAINT.flown.width },
  });
}

/** A line sample for the key, stroked like the map layer (MapLibre dashes are in line widths). */
function LineSample({ paint }) {
  const dash = paint.dash?.map((n) => n * paint.width).join(' ');
  return (
    <svg className="map-key-sample" viewBox="0 0 28 8" aria-hidden="true">
      <line x1="1" y1="4" x2="27" y2="4" stroke={paint.color} strokeWidth={paint.width} strokeDasharray={dash}
        strokeLinecap={paint.dash ? 'butt' : 'round'} />
    </svg>
  );
}

/** A still copy of an aircraft marker, using the map's own classes. */
function PlaneSample({ state = '' }) {
  return (
    <span className={`map-key-sample aircraft-marker ${state}`.trim()} aria-hidden="true">
      <span className="aircraft-turn" style={{ transform: 'rotate(45deg)' }}><svg viewBox="-12 -12 24 24"><path d={PLANE} /></svg></span>
    </span>
  );
}

/** Phones keep the small map clear: the key starts closed there. */
const narrowScreen = () => typeof matchMedia === 'function' && matchMedia('(max-width: 760px)').matches;

/** What the lines and symbols on the Live map mean. The lines show when the key is open; the rest opens on request. */
function MapKey() {
  const [open] = useState(() => !narrowScreen());
  return (
    <details className="map-key" open={open}>
      <summary className="map-key-title">Map key</summary>
      <ul className="map-key-list">
        <li><LineSample paint={ROUTE_PAINT.flown} />Flown so far</li>
        <li><LineSample paint={ROUTE_PAINT.planned} />Heading to its listed destination, not the exact path</li>
      </ul>
      <details className="map-key-more">
        <summary>All symbols</summary>
        <ul className="map-key-list">
          <li><PlaneSample />Aircraft in the air</li>
          <li><PlaneSample state="ground" />On the ground</li>
          <li><PlaneSample state="stale" />No report for over {STALE_S} s</li>
          <li><PlaneSample state="talking" />Heard on the channel just now</li>
          <li><span className="map-key-sample tower-marker live-tower" aria-hidden="true"><span className="tower-art" /></span>Control tower</li>
          <li><span className="map-key-sample" aria-hidden="true"><span className="route-airport origin" /></span>Where the flight started</li>
          <li><span className="map-key-sample" aria-hidden="true"><span className="route-airport" /></span>Other airport on its route</li>
        </ul>
      </details>
    </details>
  );
}

/**
 * The Live tab's map: the dotted globe, which flies to the channel's area, with OpenFreeMap
 * detail once zoomed in. Aircraft move every animation frame by dead reckoning from their
 * last report, blending to each new report over 1.5 s.
 */
export function LiveMap({ box, aircraft, selectedId, flight, towers, talking = {}, heardFlights = [], onSelect }) {
  const [view, setView] = useState(null); // { map, maplibre }
  const markers = useRef(new Map());
  const selectRef = useRef(onSelect);
  const talkingRef = useRef(talking);
  talkingRef.current = talking;
  selectRef.current = onSelect;
  const [focus, setFocus] = useState(null);

  const onMap = useCallback((map, maplibre) => {
    addRouteLayers(map);
    map.on('style.load', () => addRouteLayers(map));
    map.on('click', () => selectRef.current(null));
    setView({ map, maplibre });
  }, []);

  // Fly to the channel's area when it changes.
  const boxKey = box?.join(',');
  useEffect(() => {
    if (box) setFocus({ bounds: boxBounds(box), maxZoom: 10 });
  }, [boxKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // Towers in the channel's area, as quiet landmarks.
  useEffect(() => {
    if (!view) return undefined;
    const placed = towers.map((tower) => {
      const element = document.createElement('span');
      element.className = 'tower-marker live-tower';
      element.title = `${tower.id}, ${towerName(tower)}`;
      element.innerHTML = '<span class="tower-art" aria-hidden="true"></span>';
      return new view.maplibre.Marker({ element }).setLngLat([tower.position[1], tower.position[0]]).addTo(view.map);
    });
    return () => placed.forEach((marker) => marker.remove());
  }, [view, towers]);

  // Keep one marker per aircraft; remember where it was drawn so new reports blend in.
  useEffect(() => {
    if (!view) return;
    const seen = new Set();
    const now = performance.now();
    for (const item of aircraft) {
      seen.add(item.icao24);
      let entry = markers.current.get(item.icao24);
      if (!entry) {
        const element = aircraftElement();
        element.addEventListener('click', (event) => {
          event.stopPropagation();
          selectRef.current(item.icao24);
        });
        const marker = new view.maplibre.Marker({ element }).setLngLat([item.longitude, item.latitude]).addTo(view.map);
        entry = { marker };
        markers.current.set(item.icao24, entry);
      }
      entry.from = entry.shown;
      entry.blendStart = now;
      entry.data = item;
      const element = entry.marker.getElement();
      element.querySelector('.aircraft-tag').textContent = item.callsign || item.icao24;
      element.classList.toggle('ground', Boolean(item.on_ground));
      element.setAttribute('aria-label', `${item.callsign || 'No callsign'}, aircraft ${item.icao24}`);
    }
    for (const [icao, entry] of markers.current) {
      if (seen.has(icao) || icao === selectedId) continue;
      entry.marker.remove();
      markers.current.delete(icao);
    }
  }, [view, aircraft, selectedId]);

  useEffect(() => () => {
    for (const entry of markers.current.values()) entry.marker.remove();
    markers.current = new Map();
  }, []);

  const destination = useMemo(() => destinationOf(flight), [flight]);
  const heardRoutes = useMemo(
    () => heardFlights.map((item) => ({ ...item, destination: destinationOf(item.flight) })),
    [heardFlights],
  );

  useEffect(() => {
    if (!view) return undefined;
    const { map } = view;
    let frame = 0;
    let routeShown = true;
    let heardShown = true;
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
        entry.marker.setLngLat([point[1], point[0]]);
        const element = entry.marker.getElement();
        element.firstChild.style.transform = `rotate(${entry.data.true_track_deg ?? 0}deg)`;
        element.classList.toggle('stale', seconds - entry.data.last_contact > STALE_S);
        element.classList.toggle('selected', icao === selectedId);
        const until = talkingRef.current[normalizeCallsign(entry.data.callsign)];
        element.classList.toggle('talking', Boolean(until && until > Date.now()));
      }
      const heardFlown = map.getSource('heard-flown');
      const heardPlanned = map.getSource('heard-planned');
      const drawn = heardRoutes.map((item) => {
        const entry = markers.current.get(item.icao24);
        return entry?.shown ? routeLines(entry, item.flight, item.destination) : {};
      });
      if (drawn.length && heardFlown && heardPlanned) {
        heardFlown.setData(collection(drawn.map((d) => d.flown).filter(Boolean)));
        heardPlanned.setData(collection(drawn.map((d) => d.planned).filter(Boolean)));
        heardShown = true;
      } else if (heardShown && heardFlown && heardPlanned) {
        heardFlown.setData(EMPTY);
        heardPlanned.setData(EMPTY);
        heardShown = false;
      }
      const selected = markers.current.get(selectedId);
      const flown = map.getSource('route-flown');
      const planned = map.getSource('route-planned');
      if (selected?.shown && flown && planned) {
        const lines = routeLines(selected, flight, destination);
        planned.setData(lines.planned || EMPTY);
        flown.setData(lines.flown || EMPTY);
        routeShown = true;
      } else if (routeShown && flown && planned) {
        flown.setData(EMPTY);
        planned.setData(EMPTY);
        routeShown = false;
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [view, selectedId, flight, destination, heardRoutes]);

  // Airports on the route, and a view that fits the whole flight when it opens.
  useEffect(() => {
    if (!view) return undefined;
    const stops = flight?.reference?.route?.airports?.filter((a) => a.latitude != null) ?? [];
    const placed = stops.map((airport, index) => {
      const element = document.createElement('span');
      element.className = index === 0 ? 'route-airport origin' : 'route-airport';
      const label = document.createElement('span');
      label.className = 'route-label';
      label.textContent = `${airport.code} ${airport.location || airport.name || ''}`.trim();
      element.append(label);
      return new view.maplibre.Marker({ element }).setLngLat([airport.longitude, airport.latitude]).addTo(view.map);
    });
    const selected = markers.current.get(selectedId);
    if (flight && selected) {
      const points = [
        ...(flight.track?.status === 'ok' ? flight.track.path.map((p) => [p.longitude, p.latitude]) : []),
        ...stops.map((a) => [a.longitude, a.latitude]),
        [selected.data.longitude, selected.data.latitude],
      ];
      if (points.length > 1) {
        const lngs = points.map((p) => p[0]);
        const lats = points.map((p) => p[1]);
        setFocus({ bounds: [[Math.min(...lngs), Math.min(...lats)], [Math.max(...lngs), Math.max(...lats)]], maxZoom: 9, padding: { top: 60, bottom: 90, left: 70, right: 150 } });
      }
    }
    return () => placed.forEach((marker) => marker.remove());
  }, [view, flight, selectedId]);

  function zoom(direction) {
    if (!view) return;
    if (direction > 0) view.map.zoomIn();
    else view.map.zoomOut();
  }

  return (
    <section className="map-panel live-map" aria-label="Live aircraft map">
      <DotGlobe
        className={selectedId ? 'map-surface has-selection' : 'map-surface'}
        detail
        focus={focus}
        initial={{ center: box ? [(box[1] + box[3]) / 2, (box[0] + box[2]) / 2] : [-40, 40], zoom: 1.4 }}
        role="region"
        label="Map of aircraft near the channel. Tab to an aircraft and press Enter to open it."
        onMap={onMap}
      />
      <MapKey />
      <div className="map-zoom" aria-label="Zoom">
        <button type="button" aria-label="Zoom in" onClick={() => zoom(1)}>+</button>
        <button type="button" aria-label="Zoom out" onClick={() => zoom(-1)}>−</button>
      </div>
    </section>
  );
}

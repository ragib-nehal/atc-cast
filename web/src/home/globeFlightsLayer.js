// Draws Home's example flights on the DotGlobe map: planes on great circles, a solid trail behind
// and a dashed line ahead, in the Live map's line language. Not live flights.
import { PLANE, ROUTE_PAINT } from '../map/routePaint.js';
import { easeInOut, facesCamera, legAt, resolveRoutes } from './globeFlights.js';

const LEG_S = 18;
const REST_S = 1.5;
const CYCLE_S = 2 * (LEG_S + REST_S);
const STILL_AT = 0.45; // Reduced motion: each plane is shown, unmoving, this far along its route.
const DATA_EVERY_MS = 33; // Line data at about 30 fps; the planes themselves move every frame.

// Steel trails vanish into the globe's steel hexagons, so the globe draws routes in navy ink.
// The line language (solid flown, dashed ahead) and the dash pattern stay the Live map's.
const INK = '#1d3354';
const reducedMotion = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const lineFeatures = (lines) => ({
  type: 'FeatureCollection',
  features: lines.map((points) => ({ type: 'Feature', properties: {}, geometry: { type: 'LineString', coordinates: points.map(([lat, lon]) => [lon, lat]) } })),
});

/** Where one plane is `seconds` into its cycle: out, rest, back, rest. */
function flightAt(route, seconds) {
  const s = ((seconds % CYCLE_S) + CYCLE_S) % CYCLE_S;
  const half = LEG_S + REST_S;
  const back = s >= half;
  const local = back ? s - half : s;
  const t = local >= LEG_S ? 1 : easeInOut(local / LEG_S);
  return legAt(back ? route.back : route.path, t);
}

/**
 * Start the example flights on a loaded globe map. Returns a function that stops them and removes
 * everything they added. Pauses on hover, while the tab is hidden and while the globe is off screen.
 */
export function startGlobeFlights(map, maplibre, towers) {
  const routes = resolveRoutes(towers).map((route) => ({ ...route, back: [...route.path].reverse() }));
  if (!routes.length) return () => {};
  const before = map.getLayer('points-halo') ? 'points-halo' : undefined;
  map.addSource('flights-flown', { type: 'geojson', data: lineFeatures([]) });
  map.addSource('flights-ahead', { type: 'geojson', data: lineFeatures([]) });
  map.addLayer({
    id: 'flights-ahead', type: 'line', source: 'flights-ahead',
    paint: { 'line-color': INK, 'line-width': 1.6, 'line-opacity': 0.75, 'line-dasharray': ROUTE_PAINT.planned.dash },
  }, before);
  map.addLayer({
    id: 'flights-flown', type: 'line', source: 'flights-flown',
    layout: { 'line-join': 'round', 'line-cap': 'round' },
    paint: { 'line-color': INK, 'line-width': 2.6, 'line-opacity': 0.95 },
  }, before);

  const planes = routes.map(() => {
    const element = document.createElement('div');
    element.className = 'globe-plane';
    element.innerHTML = `<svg viewBox="-12 -12 24 24" aria-hidden="true"><path d="${PLANE}"/></svg>`;
    return { element, glyph: element.firstChild, marker: new maplibre.Marker({ element }).setLngLat([0, 0]).addTo(map) };
  });

  let states = [];
  const draw = (seconds, withData) => {
    const { lat, lng } = map.getCenter();
    states = routes.map((route, i) => flightAt(route, seconds + (i * CYCLE_S) / routes.length));
    states.forEach((state, i) => {
      const { marker, glyph } = planes[i];
      const [plat, plon] = state.point;
      marker.setLngLat([plon, plat]);
      const next = state.ahead[1] || state.point;
      const prev = state.flown.at(-2) || state.point;
      const [from, to] = next === state.point ? [prev, state.point] : [state.point, next];
      const a = map.project([from[1], from[0]]);
      const b = map.project([to[1], to[0]]);
      if (Math.hypot(b.x - a.x, b.y - a.y) > 0.01) glyph.style.transform = `rotate(${(Math.atan2(b.x - a.x, a.y - b.y) * 180) / Math.PI}deg)`;
      glyph.style.opacity = facesCamera(state.point, [lat, lng]) ? '1' : '0';
    });
    if (withData) {
      map.getSource('flights-flown')?.setData(lineFeatures(states.map((s) => s.flown)));
      map.getSource('flights-ahead')?.setData(lineFeatures(states.map((s) => s.ahead)));
    }
  };

  const container = map.getContainer();
  const cleanups = [];
  if (reducedMotion()) {
    const still = STILL_AT * LEG_S; // A point on the outbound leg (before easing).
    draw(still, true);
    const onMove = () => draw(still, false);
    map.on('move', onMove);
    cleanups.push(() => map.off('move', onMove));
  } else {
    let clock = 0;
    let last = null;
    let lastData = 0;
    let frame = 0;
    let hovered = false;
    let onScreen = true;
    const tick = (now) => {
      if (last !== null && !hovered && !document.hidden) clock += Math.min(0.1, (now - last) / 1000);
      last = now;
      const withData = now - lastData >= DATA_EVERY_MS;
      if (withData) lastData = now;
      draw(clock, withData);
      frame = onScreen ? requestAnimationFrame(tick) : 0;
    };
    const resume = () => { if (!frame) { last = null; frame = requestAnimationFrame(tick); } };
    const enter = () => { hovered = true; };
    const leave = () => { hovered = false; };
    container.addEventListener('pointerenter', enter);
    container.addEventListener('pointerleave', leave);
    const seen = new IntersectionObserver(([entry]) => {
      onScreen = entry.isIntersecting;
      if (onScreen) resume();
    });
    seen.observe(container);
    resume();
    cleanups.push(() => {
      cancelAnimationFrame(frame);
      seen.disconnect();
      container.removeEventListener('pointerenter', enter);
      container.removeEventListener('pointerleave', leave);
    });
  }

  let stopped = false;
  const stopLoop = () => {
    if (stopped) return;
    stopped = true;
    cleanups.forEach((stop) => stop());
  };
  // The globe removes its map on unmount; the loop must not outlive it.
  map.once('remove', stopLoop);

  return () => {
    if (stopped) return;
    stopLoop();
    planes.forEach(({ marker }) => marker.remove());
    for (const id of ['flights-flown', 'flights-ahead']) {
      if (map.getLayer(id)) map.removeLayer(id);
      if (map.getSource(id)) map.removeSource(id);
    }
  };
}

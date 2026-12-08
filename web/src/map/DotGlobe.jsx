import React, { useEffect, useRef, useState } from 'react';
import 'maplibre-gl/dist/maplibre-gl.css';
// MapLibre finds its worker beside its own module, which Vite relocates, so name the file.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';

import {
  DETAIL_FROM, DETAIL_FULL, dotCollection, dotSize, dotSizeStep, fitZoom, GLOBE_CAMERA, globeRadius, globeStyle, MIN_FIT, HEX_ICON, hexImage, pointCollection, spinStep, withDetail,
} from './globe.js';
import { STYLE_URL, tintBasemap } from './mapStyle.js';

const reducedMotion = () => typeof window.matchMedia === 'function'
  && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const easeOut = (t) => 1 - (1 - t) ** 3;

/**
 * A globe drawn as a honeycomb of hexagon land dots over a lit sphere, with optional highlighted
 * points. It needs no tiles. The sphere is a CSS gradient disc behind the canvas, kept the
 * globe's size on every frame, so the light stays put while the land turns.
 *
 * - `points`: [{ id, lng, lat }] drawn in airport-beacon green with a white ring.
 * - `focus`: { bounds: [[w, s], [e, n]], maxZoom, padding } or { center: [lng, lat], zoom }; the globe eases there.
 * - `spin`: turn slowly while idle. Off with reduced motion, paused on hover, drag or a hidden tab.
 * - `detail`: add OpenFreeMap's Positron under the dots when zoomed in (needs internet; dots stay if it fails).
 * - `initial.zoom: 'fit'` sizes the globe to its box until someone zooms.
 * - `role`: 'img' for a picture; 'region' when the caller adds focusable markers.
 * - `onMap(map, maplibre)`: for callers that add their own markers and layers.
 */
export function DotGlobe({
  points, focus, spin = false, interactive = true, detail = false,
  initial = { center: [-96, 36], zoom: 1.6 }, label = 'Globe', role = 'img', className = '', onMap, children,
}) {
  const node = useRef(null);
  const sphere = useRef(null);
  const mapRef = useRef(null);
  const pointsRef = useRef(points);
  pointsRef.current = points;
  const onMapRef = useRef(onMap);
  onMapRef.current = onMap;
  const paused = useRef(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let resize;
    const fit = initial.zoom === 'fit';
    Promise.all([import('maplibre-gl'), import('../data/landDots.json')]).then(([maplibre, land]) => {
      if (cancelled || !node.current) return;
      maplibre.setWorkerUrl(workerUrl);
      const base = () => globeStyle({ dots: land.default.dots, points: pointsRef.current });
      const map = new maplibre.Map({
        container: node.current,
        style: base(),
        center: initial.center,
        zoom: fit ? fitZoom(Math.min(node.current.clientWidth, node.current.clientHeight), undefined, { lat: initial.center[1], height: node.current.clientHeight }) : initial.zoom,
        interactive,
        attributionControl: detail ? { compact: true } : false,
        renderWorldCopies: false,
        maxZoom: detail ? 14 : 5,
        minZoom: fitZoom(Math.min(node.current.clientWidth, node.current.clientHeight), MIN_FIT, { height: node.current.clientHeight }),
        ...GLOBE_CAMERA,
      });
      // Upright only: no right-drag, two-finger or keyboard rotation (the sphere disc assumes it).
      map.touchZoomRotate.disableRotation();
      map.keyboard.disableRotation();
      mapRef.current = map;
      // The hexagon icon. Each style (the first, and the Positron swap) needs it before the land is
      // laid out, so add it on style.load and resend the dots: tiles laid out without it stay empty.
      const addHex = () => {
        if (map.hasImage(HEX_ICON)) return;
        const ratio = Math.min(window.devicePixelRatio || 1, 3);
        map.addImage(HEX_ICON, hexImage(ratio), { pixelRatio: ratio });
      };
      map.on('styleimagemissing', (event) => { if (event.id === HEX_ICON) addHex(); });
      // MapLibre draws the globe larger toward the poles at the same zoom, so the hexagons are
      // re-sized with the centre's latitude (in 5% steps) to keep the honeycomb closed.
      let sizeStep = null;
      const sizeDots = () => {
        const { lat } = map.getCenter();
        if (dotSizeStep(lat) === sizeStep || !map.getLayer('land-dots')) return;
        sizeStep = dotSizeStep(lat);
        map.setLayoutProperty('land-dots', 'icon-size', dotSize(undefined, lat));
      };
      map.on('move', sizeDots);
      map.on('style.load', () => {
        addHex();
        map.getSource('land-dots')?.setData(dotCollection(land.default.dots));
        sizeStep = null;
        sizeDots();
      });
      // Keep the sphere disc under the globe: centred in the box, the globe's radius, and gone once
      // the street-level basemap has taken over.
      const placeSphere = () => {
        const disc = sphere.current;
        if (!disc || !node.current) return;
        const zoom = map.getZoom();
        const { clientWidth: w, clientHeight: h } = node.current;
        const radius = globeRadius(zoom, { lat: map.getCenter().lat, height: h, fov: map.getVerticalFieldOfView() });
        disc.style.width = `${radius * 2}px`;
        disc.style.height = `${radius * 2}px`;
        disc.style.transform = `translate(${w / 2 - radius}px, ${h / 2 - radius}px)`;
        const fade = Math.min(1, Math.max(0, (zoom - DETAIL_FROM) / (DETAIL_FULL - DETAIL_FROM)));
        disc.style.opacity = String(1 - fade);
      };
      map.on('render', placeSphere);
      placeSphere();
      let fitting = fit;
      map.on('movestart', (event) => {
        if (event.originalEvent) paused.current = true;
      });
      map.on('zoomstart', (event) => {
        if (event.originalEvent) fitting = false;
      });
      resize = new ResizeObserver(() => {
        map.resize();
        const { clientWidth, clientHeight } = node.current ?? {};
        if (!clientWidth) return;
        map.setMinZoom(fitZoom(Math.min(clientWidth, clientHeight), MIN_FIT, { height: clientHeight }));
        if (fitting) map.setZoom(fitZoom(Math.min(clientWidth, clientHeight), undefined, { lat: map.getCenter().lat, height: clientHeight }));
      });
      resize.observe(node.current);
      map.once('load', () => {
        if (cancelled) return;
        setReady(true);
        onMapRef.current?.(map, maplibre);
      });
      if (detail) {
        fetch(STYLE_URL).then((response) => (response.ok ? response.json() : Promise.reject())).then((style) => {
          if (cancelled) return;
          map.setStyle(withDetail(base(), style), { diff: false });
          map.once('style.load', () => tintBasemap(map));
        }).catch(() => {}); // Offline: the dots alone still place everything.
      }
    });
    return () => {
      cancelled = true;
      resize?.disconnect();
      mapRef.current?.remove();
      mapRef.current = null;
      setReady(false);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const source = mapRef.current?.getSource('points');
    source?.setData(pointCollection(points));
  }, [points, ready]);

  // Idle spin, a frame at a time, so any interaction can stop it at once.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !spin || reducedMotion()) return undefined;
    let frame = 0;
    let last = performance.now();
    const turn = (now) => {
      const seconds = Math.min(0.1, (now - last) / 1000);
      last = now;
      if (!paused.current && !document.hidden && !map.isMoving()) {
        const { lng, lat } = map.getCenter();
        map.jumpTo({ center: spinStep([lng, lat], seconds) });
      }
      frame = requestAnimationFrame(turn);
    };
    frame = requestAnimationFrame(turn);
    return () => cancelAnimationFrame(frame);
  }, [spin, ready]);

  const focusKey = JSON.stringify(focus ?? null);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focus) return;
    paused.current = true;
    map.stop();
    const animate = !reducedMotion();
    const options = { duration: animate ? 750 : 0, easing: easeOut, essential: false };
    if (focus.bounds) map.fitBounds(focus.bounds, { ...options, padding: focus.padding ?? 32, maxZoom: focus.maxZoom ?? 9 });
    else map.easeTo({ ...options, center: focus.center, zoom: focus.zoom ?? map.getZoom() });
  }, [focusKey, ready]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div
      className={`dot-globe ${className}`.trim()}
      data-ready={ready || undefined}
      onPointerEnter={() => { paused.current = true; }}
      onPointerLeave={() => { if (!focus) paused.current = false; }}
    >
      <div className="dot-globe-sphere" ref={sphere} aria-hidden="true" />
      <div className="dot-globe-surface" ref={node} role={role} aria-label={label} />
      {children}
    </div>
  );
}

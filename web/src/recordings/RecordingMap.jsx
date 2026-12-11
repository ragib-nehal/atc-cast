import React, { useEffect, useRef, useState } from 'react';

import { createMap, mapControls, svgEl } from '../map/worldMap.js';

// The basemap is most of the Recordings bundle (about 470 kB, mostly the 1:50m detail views).
// Load it on its own, so the clip list and player appear without waiting for it.
let worldRequest = null;
const loadWorld = () => (worldRequest ??= import('../map/world.json').then((module) => module.default));

export function recordingRegion(clip) {
  return clip.context.split(';')[0].trim();
}

export function RecordingMap({ regions, selectedRegion, focus, onRegion }) {
  const host = useRef(null);
  const map = useRef(null);
  const [world, setWorld] = useState(null);

  useEffect(() => {
    let alive = true;
    loadWorld().then((loaded) => { if (alive) setWorld(loaded); }, () => { worldRequest = null; });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    if (!world) return undefined;
    const mount = host.current;
    const figure = document.createElement('div');
    figure.className = 'coverage-map';
    const svg = svgEl('svg', { role: 'group', tabindex: '0', 'aria-label': 'World map of recording coverage' });
    figure.append(svg);
    mount.append(figure);
    map.current = createMap({ figure, svg, regions, world, onRegion, regionFocusWidth: 200 });
    mapControls(map.current, figure);

    return () => {
      map.current.destroy();
      map.current = null;
      figure.remove();
    };
  }, [world, regions, onRegion]);

  useEffect(() => {
    map.current?.markRegion(selectedRegion);
  }, [world, selectedRegion, regions, onRegion]);

  useEffect(() => {
    if (focus && map.current?.hasRegion(focus.region) && !map.current.zoomed()) map.current.zoomTo(focus.region);
  }, [world, focus]);

  return (
    <figure className="recording-map">
      <div ref={host} aria-busy={world ? undefined : 'true'} />
      <figcaption>Shaded regions have verified recordings. Regions only, not airport or aircraft positions.</figcaption>
    </figure>
  );
}

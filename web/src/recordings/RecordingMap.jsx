import React, { useEffect, useRef } from 'react';

import { createMap, mapControls, svgEl } from '../../../src/atc_input/demo_assets/map.js';
import world from '../../../src/atc_input/demo_assets/world.json';

export function recordingRegion(clip) {
  return clip.context.split(';')[0].trim();
}

export function RecordingMap({ regions, selectedRegion, focus, onRegion }) {
  const host = useRef(null);
  const map = useRef(null);

  useEffect(() => {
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
  }, [regions, onRegion]);

  useEffect(() => {
    map.current?.markRegion(selectedRegion);
  }, [selectedRegion, regions, onRegion]);

  useEffect(() => {
    if (focus && map.current?.hasRegion(focus.region) && !map.current.zoomed()) map.current.zoomTo(focus.region);
  }, [focus]);

  return (
    <figure className="recording-map">
      <div ref={host} />
      <figcaption>Shaded regions have verified recordings. Regions only, not airport or aircraft positions.</figcaption>
    </figure>
  );
}

import { useEffect, useRef } from 'react';
import L from 'leaflet';
import { towerName } from '../data/towers.js';

const sprite = L.divIcon({
  className: 'tower-marker',
  html: '<span class="tower-art" aria-hidden="true"></span>',
  iconSize: [25, 25],
  iconAnchor: [12, 12],
});

export function TowerLayer({ map, towers, selected, onSelect }) {
  const markers = useRef(new Map());

  useEffect(() => {
    const layer = L.layerGroup().addTo(map);
    const entries = new Map();
    for (const tower of towers) {
      const label = `${tower.id} · ${towerName(tower)}`;
      const marker = L.marker(tower.position, { icon: sprite, title: label, riseOnHover: true });
      const tooltip = document.createElement('span');
      tooltip.textContent = label;
      marker.bindTooltip(tooltip, { direction: 'top', offset: [0, -13], opacity: 1 });
      marker.addTo(layer);
      const element = marker.getElement();
      marker.on('click', () => {
        marker.closeTooltip();
        onSelect(tower, element);
      });
      element.setAttribute('aria-label', label);
      element.setAttribute('aria-pressed', 'false');
      element.addEventListener('keydown', (event) => {
        if (event.key !== ' ') return;
        event.preventDefault();
        marker.closeTooltip();
        onSelect(tower, element);
      });
      entries.set(tower.id, marker);
    }
    markers.current = entries;
    return () => {
      layer.remove();
      markers.current = new Map();
    };
  }, [map, towers, onSelect]);

  const selectedId = selected?.id;
  useEffect(() => {
    const marker = markers.current.get(selectedId);
    if (!marker) return undefined;
    const element = marker.getElement();
    element.classList.add('is-selected');
    element.setAttribute('aria-pressed', 'true');
    marker.setZIndexOffset(1000);
    return () => {
      element.classList.remove('is-selected');
      element.setAttribute('aria-pressed', 'false');
      marker.setZIndexOffset(0);
    };
  }, [selectedId, map, towers, onSelect]);

  return null;
}

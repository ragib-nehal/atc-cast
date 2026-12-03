import L from 'leaflet';

// OpenStreetMap standard tiles, attributed and keyless. styles.css mutes them to
// grey (.map-surface .leaflet-tile-pane) so towers, aircraft, and routes carry the colour.
export function addBaseMap(map) {
  map.attributionControl.setPrefix(false);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    maxZoom: 19,
    referrerPolicy: 'strict-origin-when-cross-origin',
  }).addTo(map);
}

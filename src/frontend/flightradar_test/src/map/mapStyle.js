// Basemap helpers for the MapLibre Towers map. Pure, so node --test can check them.

// OpenFreeMap's Positron style: keyless, attribution added by MapLibre. Tiles are
// loaded at view time; never bulk-download or bundle them.
export const STYLE_URL = 'https://tiles.openfreemap.org/styles/positron';

// Mirrors the CSS tokens in styles.css (--land, --water, --coast), because MapLibre
// paints on a canvas and cannot read CSS custom properties.
const TINTS = [
  ['background', 'background-color', '#fbfbf8'],
  ['water', 'fill-color', '#e2e9ed'],
  ['park', 'fill-color', '#f1f3ef'],
  ['landuse_residential', 'fill-color', '#f4f5f2'],
  ['boundary_2', 'line-color', '#b8c4cb'],
  ['boundary_3', 'line-color', '#b8c4cb'],
];
// Place names step back so the towers lead.
const PLACE_INK = '#6b7782';

export function tintBasemap(map) {
  for (const [layer, property, color] of TINTS) {
    if (map.getLayer(layer)) map.setPaintProperty(layer, property, color);
  }
  for (const layer of map.getStyle()?.layers ?? []) {
    if (layer.type === 'symbol' && /^(label_|water_name|waterway|airport|highway-name)/.test(layer.id)) {
      map.setPaintProperty(layer.id, 'text-color', PLACE_INK);
    }
  }
}

/** regions.js keeps Leaflet's [[south, west], [north, east]]; MapLibre wants [[west, south], [east, north]]. */
export function regionBounds(region) {
  const [[south, west], [north, east]] = region.bounds;
  return [[west, south], [east, north]];
}


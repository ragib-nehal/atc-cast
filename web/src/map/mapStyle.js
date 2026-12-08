// Basemap helpers for the MapLibre Towers map. Pure, so node --test can check them.

// OpenFreeMap's Positron style: keyless, attribution added by MapLibre. Tiles are
// loaded at view time; never bulk-download or bundle them.
export const STYLE_URL = 'https://tiles.openfreemap.org/styles/positron';

// Mirrors the CSS tokens in styles.css (--land, --water, --shore, --map-ink), because MapLibre
// paints on a canvas and cannot read CSS custom properties. tests/palette.test.js keeps them in step.
export const MAP_COLORS = { land: '#f3f5f6', water: '#d6e8f7', shore: '#a9b6bf', ink: '#5a5b58' };
const TINTS = [
  ['background', 'background-color', MAP_COLORS.land],
  ['water', 'fill-color', MAP_COLORS.water],
  ['park', 'fill-color', '#d9eadf'],
  ['landuse_residential', 'fill-color', '#dde9e2'],
  ['boundary_2', 'line-color', MAP_COLORS.shore],
  ['boundary_3', 'line-color', MAP_COLORS.shore],
];
// Place names step back so the towers lead, while staying readable (4.5:1) on land and water.
const PLACE_INK = MAP_COLORS.ink;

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


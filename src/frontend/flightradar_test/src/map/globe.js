// Pure helpers for the dotted globe, so node --test can check them.

// Mirrors the CSS tokens, because MapLibre paints on a canvas. The sphere itself is a CSS
// gradient behind the canvas (.dot-globe-sphere), so the globe's own background is clear.
export const GLOBE_COLORS = {
  land: '#f3f5f6',
  dot: '#6096ba',
  signal: '#3d6e9e',
  beacon: '#1f9d55',
  halo: '#ffffff',
};
const CLEAR = 'rgba(255, 255, 255, 0)';

/** The land-dot icon: a pointy-top hexagon, so the honeycomb rows interlock. */
export const HEX_ICON = 'hex';
export const HEX_PX = 16; // CSS pixels across, before icon-size

/** Fraction of the gap between neighbouring dots that a hexagon fills. */
const HEX_FILL = 0.95;
/** Land-dot step in degrees (landDots.json "step"); MapLibre draws the globe 512 * 2^z / pi px across. */
export function hexIconSize(step = 1.2) {
  const gapAtZ0 = (512 / (2 * Math.PI)) * (step * Math.PI / 180);
  return (gapAtZ0 * HEX_FILL) / HEX_PX;
}

/** Draws the hexagon icon as RGBA pixels for map.addImage(id, image, { pixelRatio: ratio }). */
export function hexImage(ratio = 1) {
  const size = Math.round(HEX_PX * ratio);
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  const r = size / 2;
  ctx.beginPath();
  for (let i = 0; i < 6; i += 1) {
    const a = Math.PI / 6 + (i * Math.PI) / 3; // pointy top
    ctx.lineTo(r + r * Math.cos(a) * 0.98, r + r * Math.sin(a) * 0.98);
  }
  ctx.closePath();
  ctx.lineJoin = 'round';
  ctx.lineWidth = size * 0.04;
  ctx.fillStyle = GLOBE_COLORS.dot;
  ctx.strokeStyle = GLOBE_COLORS.dot;
  ctx.fill();
  ctx.stroke();
  return { width: size, height: size, data: ctx.getImageData(0, 0, size, size).data };
}
// The dots give way to the real basemap between these zooms.
export const DETAIL_FROM = 4.5;
export const DETAIL_FULL = 6;
// The dots are gone before the basemap starts: by zoom 4.5 a hexagon is wider than 60 px, and
// a half-faded honeycomb over the street map hid it whenever a flight was fitted at zoom 4.5-6.
export const DOTS_GONE_FROM = 3.5;

const feature = (lng, lat, properties = {}) => ({
  type: 'Feature', properties, geometry: { type: 'Point', coordinates: [lng, lat] },
});

/** Land dots ([[lng, lat], …]) as one GeoJSON collection. */
export function dotCollection(dots) {
  return { type: 'FeatureCollection', features: dots.map(([lng, lat]) => feature(lng, lat)) };
}

/** Highlighted points: [{ id, lng, lat }]. Items without numeric coordinates are skipped. */
export function pointCollection(points = []) {
  return {
    type: 'FeatureCollection',
    features: points
      .filter((p) => Number.isFinite(p.lng) && Number.isFinite(p.lat))
      .map((p) => feature(p.lng, p.lat, { id: String(p.id ?? '') })),
  };
}

/** A feed box [south, west, north, east] as MapLibre bounds [[west, south], [east, north]]. */
export function boxBounds([south, west, north, east]) {
  return [[west, south], [east, north]];
}

/** How much smaller MapLibre's globe is at a centre latitude than at the equator, at one zoom. */
const latScale = (lat) => Math.cos((Math.min(Math.abs(lat), 85.051129) * Math.PI) / 180);

/**
 * The land hexagons' icon-size expression. They grow with zoom (base 2) so the gaps stay a fixed
 * share of the spacing, and with 1/cos(latitude) of the centre, because MapLibre draws the globe
 * that much larger there at the same zoom (it lowers the zoom as you pan toward a pole).
 */
export function dotSize(step = 1.2, lat = 0) {
  const size = hexIconSize(step) / latScale(lat);
  // From zoom -3: dragging toward a pole lowers the zoom below 0, and a curve that stopped at 0
  // would hold the hexagons at their zoom-0 size there while the globe stays the same.
  return ['interpolate', ['exponential', 2], ['zoom'], -3, size / 8, 8, size * 256];
}

/** Rounds the latitude scale into 5% steps, so the hexagons are re-sized only when it shows. */
export function dotSizeStep(lat) {
  return Math.round(Math.log(1 / latScale(lat)) / Math.log(1.05));
}

/** The globe's own layers: hexagon land dots in a honeycomb, then highlighted points with a soft halo. */
export function globeLayers({ fadeDots = false, step = 1.2 } = {}) {
  const fade = (full) => (fadeDots
    ? ['interpolate', ['linear'], ['zoom'], DOTS_GONE_FROM, full, DETAIL_FROM, 0]
    : full);
  return [
    {
      // Sized with zoom so the gaps stay even. Viewport-aligned: map-aligned symbols drop out on MapLibre's globe.
      id: 'land-dots', type: 'symbol', source: 'land-dots',
      layout: {
        'icon-image': HEX_ICON,
        'icon-size': dotSize(step),
        'icon-pitch-alignment': 'viewport',
        'icon-rotation-alignment': 'viewport',
        'icon-allow-overlap': true,
        'icon-ignore-placement': true,
      },
      paint: { 'icon-opacity': fade(0.9) },
    },
    {
      id: 'points-halo', type: 'circle', source: 'points',
      paint: { 'circle-color': GLOBE_COLORS.beacon, 'circle-radius': 5, 'circle-opacity': 0.14, 'circle-blur': 0.5 },
    },
    {
      id: 'points', type: 'circle', source: 'points',
      paint: {
        // Airport-beacon green with a white ring: the ring separates a dot from the steel hexagons.
        'circle-color': GLOBE_COLORS.beacon, 'circle-radius': ['interpolate', ['linear'], ['zoom'], 1, 2.3, 4, 3.6],
        'circle-stroke-color': GLOBE_COLORS.halo, 'circle-stroke-width': 1,
      },
    },
  ];
}

/** A self-contained globe style: no tiles, works offline. */
export function globeStyle({ dots, points } = {}) {
  return {
    version: 8,
    projection: { type: 'globe' },
    sources: {
      'land-dots': { type: 'geojson', data: dotCollection(dots ?? []) },
      points: { type: 'geojson', data: pointCollection(points) },
    },
    layers: [
      { id: 'sphere', type: 'background', paint: { 'background-color': CLEAR } },
      ...globeLayers(),
    ],
  };
}

/**
 * The globe over a full basemap style (OpenFreeMap Positron): its layers appear from
 * DETAIL_FROM, the sphere warms to land color, and the dots have faded out just before.
 */
export function withDetail(base, detail) {
  const layers = detail.layers
    .filter((layer) => layer.type !== 'background')
    .map((layer) => ({ ...layer, minzoom: Math.max(layer.minzoom ?? 0, DETAIL_FROM) }));
  return {
    ...detail,
    projection: base.projection,
    sources: { ...detail.sources, ...base.sources },
    layers: [
      {
        id: 'sphere', type: 'background',
        paint: {
          'background-color': ['interpolate', ['linear'], ['zoom'],
            DETAIL_FROM, CLEAR, DETAIL_FULL, GLOBE_COLORS.land],
        },
      },
      ...layers,
      ...globeLayers({ fadeDots: true }),
    ],
  };
}

/** Degrees to turn the globe each second while idle: one turn in about four minutes. */
export const SPIN_DEG_PER_S = 1.5;

/** Next idle-spin center. The center drifts west, so the surface turns eastward like the Earth; wrapped to [-180, 180). */
export function spinStep([lng, lat], seconds) {
  const next = lng - SPIN_DEG_PER_S * seconds;
  return [((next + 540) % 360) - 180, lat];
}

/** The zoom at which a globe fills `fraction` of a square `size` px wide (MapLibre draws it about 163 px across at zoom 0). */
/** MapLibre's default vertical field of view, in degrees (getVerticalFieldOfView()). */
export const GLOBE_FOV = 36.87;

/** The camera's distance to the map centre in CSS pixels, for a canvas height and field of view. */
const cameraDistance = (height, fov) => (0.5 / Math.tan((fov * Math.PI) / 360)) * height;


/**
 * The globe's on-screen radius in CSS pixels. MapLibre scales the sphere by 1/cos(latitude) of the
 * centre, and its perspective camera sees less than half the sphere, so the outline is
 * f*R / sqrt(f^2 + 2fR) for a sphere of radius R seen from distance f. Checked against pixel
 * measurements of the rendered globe at several latitudes and zooms (within 0.5 px).
 */
export function globeRadius(zoom, { lat = 0, height = 600, fov = GLOBE_FOV } = {}) {
  const sphere = (512 * 2 ** zoom) / (2 * Math.PI) / latScale(lat);
  const f = cameraDistance(height, fov);
  return (f * sphere) / Math.sqrt(f * f + 2 * f * sphere);
}

/** The zoom at which the globe fills `fraction` of a box `size` px across (the inverse of globeRadius). */
export function fitZoom(size, fraction = 0.92, { lat = 0, height = size, fov = GLOBE_FOV } = {}) {
  const r = (Math.max(size, 1) * fraction) / 2;
  const f = cameraDistance(Math.max(height, 1), fov);
  const sphere = (r * r + r * Math.sqrt(r * r + f * f)) / f;
  return Math.log2((sphere * 2 * Math.PI * latScale(lat)) / 512);
}

/**
 * Camera limits for the globe: always upright and facing it (no pitch or rotation), because the
 * lit sphere is drawn flat behind the canvas; and never smaller than about half its box.
 */
export const GLOBE_CAMERA = { maxPitch: 0, pitchWithRotate: false, dragRotate: false, touchPitch: false };
export const MIN_FIT = 0.5;

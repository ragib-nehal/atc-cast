// Pure helpers for the dotted globe, so node --test can check them.

// Mirrors the CSS tokens, because MapLibre paints on a canvas.
export const GLOBE_COLORS = {
  sphere: '#eef2f4',
  land: '#fbfbf8',
  dot: '#8ea4b7',
  signal: '#a01a5f',
  halo: '#ffffff',
};
// The dots give way to the real basemap between these zooms.
export const DETAIL_FROM = 4.5;
export const DETAIL_FULL = 6;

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

/** The globe's own layers: a sphere, land dots, then highlighted points with a soft halo. */
export function globeLayers({ fadeDots = false } = {}) {
  const fade = (full) => (fadeDots
    ? ['interpolate', ['linear'], ['zoom'], DETAIL_FROM, full, DETAIL_FULL, 0]
    : full);
  return [
    {
      id: 'land-dots', type: 'circle', source: 'land-dots',
      paint: {
        'circle-color': GLOBE_COLORS.dot,
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 0, 1.3, 3, 2.4, 5, 3.2],
        'circle-opacity': fade(0.85),
        'circle-pitch-alignment': 'map',
      },
    },
    {
      id: 'points-halo', type: 'circle', source: 'points',
      paint: { 'circle-color': GLOBE_COLORS.signal, 'circle-radius': 5, 'circle-opacity': 0.14, 'circle-blur': 0.5 },
    },
    {
      id: 'points', type: 'circle', source: 'points',
      paint: {
        'circle-color': GLOBE_COLORS.signal, 'circle-radius': ['interpolate', ['linear'], ['zoom'], 1, 1.7, 4, 3],
        'circle-stroke-color': GLOBE_COLORS.halo, 'circle-stroke-width': 0.6,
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
      { id: 'sphere', type: 'background', paint: { 'background-color': GLOBE_COLORS.sphere } },
      ...globeLayers(),
    ],
  };
}

/**
 * The globe over a full basemap style (OpenFreeMap Positron): its layers appear from
 * DETAIL_FROM, the sphere warms to land color, and the dots fade out.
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
            DETAIL_FROM, GLOBE_COLORS.sphere, DETAIL_FULL, GLOBE_COLORS.land],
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
export function fitZoom(size, fraction = 0.92) {
  return Math.log2(Math.max(size, 1) * fraction / 163);
}

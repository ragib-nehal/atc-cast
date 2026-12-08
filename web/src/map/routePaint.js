// How route lines are painted on every map: solid for the path flown, dashed for the way ahead.
// The Live map, its key and Home's example flights share these values.
import { GLOBE_COLORS } from './globe.js';

export const ROUTE_PAINT = {
  flown: { color: GLOBE_COLORS.signal, width: 3 },
  planned: { color: '#4a4b48', width: 2, dash: [3, 2.5] },
};

/** The aircraft glyph, nose up, in a 24-unit box centred on 0. */
export const PLANE = 'M0-10L1.6-3.2L9-.5V1.6L1.6.4L1.2 6L4 8V9.4L0 8.4L-4 9.4V8L-1.2 6L-1.6.4L-9 1.6V-.5L-1.6-3.2Z';

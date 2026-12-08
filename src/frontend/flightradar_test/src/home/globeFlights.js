// Example flights on Home's globe. Illustrative only: these are not live flights. Pure, for node --test.
import { towerCode } from '../data/towers.js';
import { greatCircle } from '../live/flight.js';

/** Pairs of towered airports, chosen to spread across the globe's first view. */
export const ROUTES = [['KJFK', 'KLAX'], ['KSEA', 'KMIA'], ['KORD', 'KDFW'], ['KBOS', 'KDEN']];

const toRad = (deg) => (deg * Math.PI) / 180;

/** Each route as a great-circle path of [lat, lon], with positions from the FAA snapshot. */
export function resolveRoutes(towers, routes = ROUTES) {
  const at = new Map(towers.map((tower) => [towerCode(tower), tower.position]));
  return routes
    .filter(([from, to]) => at.has(from) && at.has(to))
    .map(([from, to]) => ({ from, to, path: greatCircle(at.get(from), at.get(to), 96) }));
}

/** Where a plane is at fraction t of a path, with the part flown and the part still ahead. */
export function legAt(path, t) {
  const f = Math.min(1, Math.max(0, t)) * (path.length - 1);
  const i = Math.min(path.length - 2, Math.floor(f));
  const k = f - i;
  const [a, b] = [path[i], path[i + 1]];
  const point = [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k];
  return { point, flown: [...path.slice(0, i + 1), point], ahead: [point, ...path.slice(i + 1)] };
}

/** Slow start, slow finish: a plane climbing out and settling in. */
export const easeInOut = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);

/** True when a [lat, lon] point is on the side of the globe facing the camera centred on `center`. */
export function facesCamera(point, center, limit = 80) {
  const [lat1, lon1, lat2, lon2] = [...point, ...center].map(toRad);
  const cos = Math.sin(lat1) * Math.sin(lat2) + Math.cos(lat1) * Math.cos(lat2) * Math.cos(lon1 - lon2);
  return cos > Math.cos(toRad(limit));
}

"""The dotted globe's land points: even spacing and land-only, holes excluded."""

import importlib.util
import math
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "src/frontend/flightradar_test/tools/build_land_dots.py"
spec = importlib.util.spec_from_file_location("build_land_dots", TOOL)
build_land_dots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_land_dots)


def square(west, south, east, north):
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


class LandDotsTests(unittest.TestCase):
    def test_grid_spacing_stays_even_toward_the_poles(self):
        points = list(build_land_dots.grid(10))
        rows = {}
        for lon, lat in points:
            rows.setdefault(lat, []).append(lon)
        self.assertEqual(len(rows), int(180 / (10 * math.sqrt(3) / 2)))
        for lat, lons in rows.items():
            gap_km = 360 / len(lons) * math.cos(math.radians(lat)) * 111
            self.assertLess(abs(gap_km - 10 * 111), 10 * 111 * 0.6)

    def test_alternate_rows_are_shifted_half_a_column(self):
        rows = {}
        for lon, lat in build_land_dots.grid(10):
            rows.setdefault(lat, []).append(lon)
        lats = sorted(rows)
        # Two equatorial rows with the same column count: the second is offset by half a gap.
        for a, b in zip(lats, lats[1:]):
            if len(rows[a]) == len(rows[b]):
                gap = 360 / len(rows[a])
                offset = (min(rows[b]) - min(rows[a])) % gap
                self.assertAlmostEqual(min(offset, gap - offset), gap / 2, places=6)
                break
        else:
            self.fail("no neighbouring rows with equal column counts")

    def test_only_points_on_land_and_outside_holes_are_kept(self):
        collection = {"features": [{"geometry": {"type": "Polygon", "coordinates": [
            square(-30, -30, 30, 30), square(-10, -10, 10, 10)]}}]}
        dots = build_land_dots.land_dots(collection, step=4)
        self.assertTrue(dots)
        for lon, lat in dots:
            self.assertTrue(-30 <= lon <= 30 and -30 <= lat <= 30)
            self.assertFalse(-10 < lon < 10 and -10 < lat < 10)

    def test_multipolygons_count_each_part(self):
        collection = {"features": [{"geometry": {"type": "MultiPolygon", "coordinates": [
            [square(-60, 0, -40, 20)], [square(40, 0, 60, 20)]]}}]}
        dots = build_land_dots.land_dots(collection, step=4)
        self.assertTrue(any(lon < 0 for lon, _ in dots))
        self.assertTrue(any(lon > 0 for lon, _ in dots))


if __name__ == "__main__":
    unittest.main()

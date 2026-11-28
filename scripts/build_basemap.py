"""Build the demo's world basemap from Natural Earth GeoJSON.

Natural Earth is public domain. Download these files from the pinned tag into a
directory outside the checkout, then run:

    python3 scripts/build_basemap.py /path/to/natural-earth-geojson

Source: https://github.com/nvkelso/natural-earth-vector/tree/v5.1.2/geojson
Files: ne_110m_land.geojson, ne_50m_admin_0_countries.geojson

The output holds projected SVG paths only: world land at 1:110m for the opening
view, 1:50m country shapes around Europe that appear when the map zooms, and the
outline of each verified recording region. Regions are keyed by the clip
manifest's `context` text so markers come from recording coverage, not guesses.
"""

import json
import math
import sys
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "src/atc_input/demo_assets/world.json"
SOURCE = "Natural Earth v5.1.2 (public domain), 1:110m land and 1:50m admin-0 countries"
WIDTH = 1000.0
DETAIL_BOXES = (  # west, south, east, north
    (-45.0, 15.0, 85.0, 78.0),     # Europe, Middle East, North Africa
    (-130.0, 15.0, -45.0, 62.0),   # North America
)
# Manifest context prefix -> Natural Earth country whose boundary approximates it.
REGIONS = {"Czech airspace": "CZE"}

A1, A2, A3, A4 = 1.340264, -0.081106, 0.000893, 0.003796
M = math.sqrt(3) / 2
X_MAX, Y_MAX = 2.7064, 1.3173
SCALE = WIDTH / (2 * X_MAX)


def project(lon: float, lat: float) -> tuple[float, float]:
    """Equal Earth projection scaled to a WIDTH-wide SVG with the origin top left."""
    lam, phi = math.radians(lon), math.radians(lat)
    theta = math.asin(M * math.sin(phi))
    t2, t6 = theta * theta, theta ** 6
    x = lam * math.cos(theta) / (M * (A1 + 3 * A2 * t2 + t6 * (7 * A3 + 9 * A4 * t2)))
    y = theta * (A1 + A2 * t2 + t6 * (A3 + A4 * t2))
    return (x + X_MAX) * SCALE, (Y_MAX - y) * SCALE


def clip_ring(ring: list, box: tuple) -> list:
    """Sutherland-Hodgman clip of a lon/lat ring to a rectangle."""
    west, south, east, north = box
    edges = [(lambda p: p[0] >= west, 0, west), (lambda p: p[0] <= east, 0, east),
             (lambda p: p[1] >= south, 1, south), (lambda p: p[1] <= north, 1, north)]
    points = ring
    for inside, axis, limit in edges:
        if not points:
            break
        result = []
        for index, current in enumerate(points):
            previous = points[index - 1]
            if inside(current):
                if not inside(previous):
                    result.append(_cross(previous, current, axis, limit))
                result.append(current)
            elif inside(previous):
                result.append(_cross(previous, current, axis, limit))
        points = result
    return points


def _cross(a, b, axis, limit):
    t = (limit - a[axis]) / (b[axis] - a[axis])
    return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]


def rings(geometry: dict) -> list:
    if geometry["type"] == "Polygon":
        return list(geometry["coordinates"])
    if geometry["type"] == "MultiPolygon":
        return [ring for polygon in geometry["coordinates"] for ring in polygon]
    return []


def path(ring_list: list) -> str:
    parts = []
    for ring in ring_list:
        points, last = [], None
        for lon, lat in ring:
            x, y = project(lon, lat)
            point = f"{x:.1f} {y:.1f}"
            if point != last:
                points.append(point)
                last = point
        if len(points) > 2:
            parts.append("M" + "L".join(points) + "Z")
    return "".join(parts)


def bounds(ring_list: list) -> list:
    xs, ys = zip(*(project(lon, lat) for ring in ring_list for lon, lat in ring))
    return [round(min(xs), 1), round(min(ys), 1), round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)]


def main(source_dir: Path) -> None:
    land = json.loads((source_dir / "ne_110m_land.geojson").read_text())
    countries = json.loads((source_dir / "ne_50m_admin_0_countries.geojson").read_text())
    land_rings = [ring for feature in land["features"] for ring in rings(feature["geometry"])]
    detail = []
    regions = {}
    by_code = {feature["properties"]["ADM0_A3"]: feature for feature in countries["features"]}
    for feature in countries["features"]:
        for box in DETAIL_BOXES:
            clipped = [clip_ring(ring, box) for ring in rings(feature["geometry"])]
            detail.extend(ring for ring in clipped if len(ring) > 2)
    for context, code in REGIONS.items():
        region_rings = rings(by_code[code]["geometry"])
        regions[context] = {"d": path(region_rings), "box": bounds(region_rings),
                            "boundary": f"Natural Earth 1:50m {by_code[code]['properties']['ADMIN']} boundary"}
    height = round(2 * Y_MAX * SCALE, 1)
    OUTPUT.write_text(json.dumps({
        "source": SOURCE,
        "view": [0, 0, WIDTH, height],
        "detail_views": [bounds([[[b[0], b[1]], [b[2], b[3]]]]) for b in DETAIL_BOXES],
        "land": path(land_rings),
        "detail": path(detail),
        "regions": regions,
    }, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))

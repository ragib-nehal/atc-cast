"""Build the dotted globe's land points from Natural Earth.

Natural Earth is public domain. Download the pinned file into the ignored
data/local folder, then run from this app's folder:

    curl -sSfL -o ../../../data/local/naturalearth/ne_110m_land.geojson \\
      https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_110m_land.geojson
    python3 tools/build_land_dots.py ../../../data/local/naturalearth/ne_110m_land.geojson

The output is a roughly equal-area honeycomb of lon/lat points that fall on land,
one row a line, with the source and its SHA-256.
"""

import hashlib
import json
import math
import sys
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "src/data/landDots.json"
SOURCE = "Natural Earth v5.1.2 ne_110m_land.geojson (public domain)"
STEP = 1.2  # degrees between neighbouring dots; columns widen toward the poles to keep spacing even
ROW = math.sqrt(3) / 2  # a honeycomb: rows sit this fraction of a step apart


def grid(step=STEP):
    """A honeycomb of points about `step` degrees apart on the sphere: rows by latitude,
    every other row shifted half a column, so each dot has six even neighbours."""
    rise = step * ROW
    rows = int(180 / rise)
    for row in range(rows):
        lat = -90 + rise * (row + 0.5)
        count = max(1, round(360 * math.cos(math.radians(lat)) / step))
        shift = 0.5 if row % 2 else 0.0
        for column in range(count):
            lon = -180 + 360 * (column + 0.5 + shift) / count
            yield (lon + 180) % 360 - 180, lat


def in_ring(lon, lat, ring):
    """Even-odd ray test against one closed lon/lat ring."""
    inside = False
    for index, (x1, y1) in enumerate(ring):
        x0, y0 = ring[index - 1]
        if (y1 > lat) != (y0 > lat) and lon < (x0 - x1) * (lat - y1) / (y0 - y1) + x1:
            inside = not inside
    return inside


def polygons(geometry):
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    return []


def land_dots(collection, step=STEP):
    shapes = []
    for feature in collection["features"]:
        for polygon in polygons(feature["geometry"]):
            outer = polygon[0]
            xs, ys = [p[0] for p in outer], [p[1] for p in outer]
            shapes.append(((min(xs), min(ys), max(xs), max(ys)), outer, polygon[1:]))
    dots = []
    for lon, lat in grid(step):
        for (west, south, east, north), outer, holes in shapes:
            if west <= lon <= east and south <= lat <= north and in_ring(lon, lat, outer) \
                    and not any(in_ring(lon, lat, hole) for hole in holes):
                dots.append([round(lon, 2), round(lat, 2)])
                break
    return dots


def main(source):
    data = source.read_bytes()
    dots = land_dots(json.loads(data))
    head = json.dumps({"source": SOURCE, "sourceSha256": hashlib.sha256(data).hexdigest(), "step": STEP})
    rows = ",\n".join(json.dumps(dot, separators=(",", ":")) for dot in dots)
    OUTPUT.write_text(head[:-1] + ', "dots": [\n' + rows + "\n]}\n", encoding="utf-8")
    print(f"Wrote {len(dots)} dots to {OUTPUT} ({OUTPUT.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))

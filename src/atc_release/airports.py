"""Build data/airports.geojson from one pinned OurAirports airports.csv.

The catalog is reference context: airports listed in OurAirports for the 50
states and D.C. It never establishes that a field is open or public-use.
"""

import argparse
import csv
import gzip
import json
import math
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

from atc_contracts import sha256_file

COLUMNS = {"id", "ident", "type", "name", "latitude_deg", "longitude_deg", "iso_country", "iso_region",
           "scheduled_service", "icao_code", "iata_code", "local_code"}
TYPES = ("large_airport", "medium_airport", "small_airport")
STATES = frozenset(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
    "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())
# The airport schema's latitude bounds: every point in the 50 states and D.C.
LATITUDE = (17.0, 72.0)


def _coordinates(row: dict) -> list[float] | None:
    try:
        lat, lon = float(row["latitude_deg"]), float(row["longitude_deg"])
    except ValueError:
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None
    if not (LATITUDE[0] <= lat <= LATITUDE[1] and -180 <= lon <= 180):
        return None
    return [lon, lat]


def _drop_reason(row: dict) -> str | None:
    if row["type"] in ("closed", "heliport"):
        return row["type"]
    if row["iso_country"] != "US":
        return "non_us"
    if not row["iso_region"].startswith("US-") or row["iso_region"][3:] not in STATES:
        return "region_not_allowed"
    if row["type"] not in TYPES:
        return "type_not_allowed"
    if not row["id"].isdigit() or not row["ident"].strip() or not row["name"].strip():
        return "missing_identity"
    if _coordinates(row) is None:
        return "invalid_coordinates"
    return None


def _feature(row: dict) -> dict:
    def code(name):
        return row[name].strip() or None
    return {
        "type": "Feature",
        "id": row["id"],
        "geometry": {"type": "Point", "coordinates": _coordinates(row)},
        "properties": {
            "name": row["name"].strip(), "ident": row["ident"].strip(),
            "iata_code": code("iata_code"), "icao_code": code("icao_code"), "local_code": code("local_code"),
            "state": row["iso_region"].removeprefix("US-"), "type": row["type"],
            "scheduled_service": row["scheduled_service"] == "yes",
        },
    }


def _build(source_csv: Path, output_file: Path, source_revision: str, expected_sha256: str):
    actual = sha256_file(source_csv)
    if actual != expected_sha256:
        raise ValueError(f"Input SHA-256 {actual} does not match the pinned {expected_sha256}")
    with source_csv.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = COLUMNS - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Input is missing columns: {sorted(missing)}")
        rows = list(reader)
    seen, features, dropped = set(), [], Counter()
    for row in rows:
        if row["id"] in seen:
            raise ValueError(f"Input has a duplicate id {row['id']}")
        seen.add(row["id"])
        reason = _drop_reason(row)
        if reason:
            dropped[reason] += 1
        else:
            features.append(_feature(row))
    features.sort(key=lambda f: int(f["id"]))
    catalog = {"type": "FeatureCollection", "schema_version": 1, "source_revision": source_revision,
               "source_sha256": actual, "features": features}
    data = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output_file.parent, delete=False) as handle:
        handle.write(data)
    os.replace(handle.name, output_file)
    report = {
        "rows_read": len(rows),
        "kept_by_type": dict(sorted(Counter(f["properties"]["type"] for f in features).items())),
        "dropped_by_reason": dict(sorted(dropped.items())),
        "output_bytes": len(data),
        "output_gzip_bytes": len(gzip.compress(data, mtime=0)),
    }
    return output_file, report


def build_airport_catalog(source_csv: Path, output_file: Path, source_revision: str,
                          expected_sha256: str) -> Path:
    """Write the U.S. catalog, or raise ValueError without writing if the input is not the pinned one."""
    return _build(source_csv, output_file, source_revision, expected_sha256)[0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atc_release.airports", description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="the pinned OurAirports airports.csv")
    parser.add_argument("--output", type=Path, required=True, help="where to write airports.geojson")
    parser.add_argument("--source-revision", required=True, help="the pinned source revision")
    parser.add_argument("--sha256", required=True, help="the pinned SHA-256 of the input")
    args = parser.parse_args(argv)
    try:
        _, report = _build(args.input, args.output, args.source_revision, args.sha256)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

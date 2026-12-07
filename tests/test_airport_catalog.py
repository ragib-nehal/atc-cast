"""The APP2 airport catalog builder: pinned input, U.S. filtering, and distinct IDs."""

import contextlib
import csv
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import schema_check
from atc_release.airports import build_airport_catalog, main

HEADER = ["id", "ident", "type", "name", "latitude_deg", "longitude_deg", "elevation_ft", "continent",
          "iso_country", "iso_region", "municipality", "scheduled_service", "icao_code", "iata_code",
          "gps_code", "local_code", "home_link", "wikipedia_link", "keywords"]

# Invented rows in the OurAirports layout. The (id, why) comment says whether each is kept.
ROWS = [
    # Kept: one per type, plus Alaska, Hawaii, and D.C.
    ("900101", "KZZA", "large_airport", "Synthetic Harbor Intl", "40.64", "-73.78", "US", "US-NY", "yes", "KZZA", "ZZA", "ZZA"),
    ("900102", "PZZB", "medium_airport", "Synthetic Tundra", "61.17", "-149.99", "US", "US-AK", "yes", "PZZB", "ZZB", "ZZB"),
    ("900103", "PHZC", "medium_airport", "Synthetic Lagoon", "21.32", "-157.92", "US", "US-HI", "yes", "PHZC", "", "HZC"),
    ("900104", "DC01", "small_airport", "Synthetic Capitol Strip", "38.90", "-77.03", "US", "US-DC", "no", "", "", ""),
    ("900105", "AK02", "small_airport", "Synthetic Aleutian Field", "52.71", "174.11", "US", "US-AK", "no", "", "", "AK02"),
    # Kept: a code collision. Its ident and IATA code both equal 900101's IATA code.
    ("900106", "ZZA", "small_airport", "Synthetic Collision Field", "42.00", "-75.00", "US", "US-NY", "no", "", "ZZA", "ZZA"),
    # Dropped.
    ("900201", "KZZD", "closed", "Synthetic Closed Field", "41.00", "-74.00", "US", "US-NY", "no", "", "", ""),
    ("900202", "ZZ1H", "heliport", "Synthetic Rooftop Heliport", "40.75", "-73.99", "US", "US-NY", "no", "", "", ""),
    ("900203", "CZZE", "large_airport", "Synthetic Northern Intl", "43.68", "-79.63", "CA", "CA-ON", "yes", "CZZE", "ZZE", ""),
    ("900204", "TZZF", "medium_airport", "Synthetic Island Territory", "18.44", "-66.00", "US", "US-PR", "yes", "TZZF", "ZZF", ""),
    ("900205", "ZZ2G", "small_airport", "Synthetic Swapped Point", "-73.50", "40.90", "US", "US-NY", "no", "", "", ""),
    ("900206", "ZZ3H", "small_airport", "Synthetic Blank Point", "", "-90.00", "US", "US-IL", "no", "", "", ""),
    ("900207", "ZZ4S", "seaplane_base", "Synthetic Seaplane Base", "47.60", "-122.30", "US", "US-WA", "no", "", "", ""),
]
KEPT = {"900101", "900102", "900103", "900104", "900105", "900106"}


def write_csv(path: Path, rows=ROWS) -> str:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_NONNUMERIC)
        writer.writerow(HEADER)
        for (id_, ident, type_, name, lat, lon, country, region, scheduled, icao, iata, local) in rows:
            writer.writerow([id_, ident, type_, name, lat, lon, "", "NA", country, region, "", scheduled,
                             icao, iata, "", local, "", "", ""])
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AirportCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "airports.csv"
        self.sha = write_csv(self.source)
        self.output = self.root / "out/airports.geojson"

    def tearDown(self):
        self.tmp.cleanup()

    def build(self):
        path = build_airport_catalog(self.source, self.output, "a9426f7", self.sha)
        return json.loads(path.read_text(encoding="utf-8"))

    def test_us_catalog_includes_ak_hi_and_dc(self):
        catalog = self.build()
        self.assertEqual(schema_check.errors(catalog, schema_check.load("airport_catalog.schema.json")), [])
        self.assertEqual(catalog["source_revision"], "a9426f7")
        self.assertEqual(catalog["source_sha256"], self.sha)
        features = {f["id"]: f for f in catalog["features"]}
        self.assertEqual(set(features), KEPT)
        self.assertEqual({f["properties"]["state"] for f in features.values()}, {"NY", "AK", "HI", "DC"})
        self.assertEqual(features["900102"]["geometry"]["coordinates"], [-149.99, 61.17])
        self.assertEqual(features["900105"]["geometry"]["coordinates"], [174.11, 52.71])
        hawaii = features["900103"]["properties"]
        self.assertEqual((hawaii["iata_code"], hawaii["icao_code"], hawaii["local_code"]), (None, "PHZC", "HZC"))
        self.assertIs(hawaii["scheduled_service"], True)
        self.assertIs(features["900104"]["properties"]["scheduled_service"], False)

    def test_keeps_distinct_ids_when_codes_collide(self):
        features = {f["id"]: f["properties"] for f in self.build()["features"]}
        self.assertEqual(features["900101"]["iata_code"], "ZZA")
        self.assertEqual(features["900106"]["iata_code"], "ZZA")
        self.assertEqual(features["900106"]["ident"], "ZZA")
        self.assertEqual(features["900101"]["name"], "Synthetic Harbor Intl")
        self.assertEqual(features["900106"]["name"], "Synthetic Collision Field")

    def test_refuses_a_different_input_hash(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            build_airport_catalog(self.source, self.output, "a9426f7", "0" * 64)
        self.assertFalse(self.output.exists())

    def test_refuses_duplicate_ids_and_missing_columns(self):
        write_csv(self.source, ROWS + [ROWS[0]])
        sha = hashlib.sha256(self.source.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "duplicate id 900101"):
            build_airport_catalog(self.source, self.output, "a9426f7", sha)
        self.source.write_text("id,ident,name\n1,X,Y\n", encoding="utf-8")
        sha = hashlib.sha256(self.source.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "missing columns"):
            build_airport_catalog(self.source, self.output, "a9426f7", sha)
        self.assertFalse(self.output.exists())

    def test_cli_prints_the_build_report(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            main(["--input", str(self.source), "--output", str(self.output),
                  "--source-revision", "a9426f7", "--sha256", self.sha])
        report = json.loads(stdout.getvalue())
        self.assertEqual(report["rows_read"], len(ROWS))
        self.assertEqual(report["kept_by_type"], {"large_airport": 1, "medium_airport": 2, "small_airport": 3})
        self.assertEqual(report["dropped_by_reason"], {
            "closed": 1, "heliport": 1, "non_us": 1, "region_not_allowed": 1,
            "invalid_coordinates": 2, "type_not_allowed": 1})
        self.assertEqual(report["output_bytes"], self.output.stat().st_size)
        self.assertGreater(report["output_gzip_bytes"], 0)


if __name__ == "__main__":
    unittest.main()

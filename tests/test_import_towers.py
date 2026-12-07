"""The tower map importer keeps civil and joint-use towers and drops military-only fields."""

import csv
import importlib.util
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "src/frontend/flightradar_test/tools/import_towers.py"
spec = importlib.util.spec_from_file_location("import_towers", TOOL)
import_towers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(import_towers)

DATE = "2026/11/26"
# (site, id, name, ownership, use)
SITES = [
    ("1.A", "JFK", "JOHN F KENNEDY INTL", "PU", "PU"),
    ("2.A", "BAB", "BEALE AFB", "MA", "PR"),
    ("3.A", "CHS", "CHARLESTON AFB/INTL", "MA", "PU"),
    ("4.A", "NZY", "NORTH ISLAND NAS", "MN", "PR"),
]


def write_zip(path, member, rows):
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr(member, text.getvalue())


class ImportTowersTests(unittest.TestCase):
    def test_military_only_fields_are_dropped_and_joint_use_fields_stay(self):
        with tempfile.TemporaryDirectory() as folder:
            atc, apt = Path(folder, "atc.zip"), Path(folder, "apt.zip")
            write_zip(atc, "ATC_BASE.csv", [{
                "EFF_DATE": DATE, "SITE_NO": site, "SITE_TYPE_CODE": "A", "FACILITY_TYPE": "ATCT",
                "COUNTRY_CODE": "US", "FACILITY_ID": ident, "ICAO_ID": f"K{ident}", "FACILITY_NAME": name,
                "CITY": "CITY", "STATE_CODE": "NY",
            } for site, ident, name, _, _ in SITES])
            write_zip(apt, "APT_BASE.csv", [{
                "EFF_DATE": DATE, "SITE_NO": site, "SITE_TYPE_CODE": "A", "COUNTRY_CODE": "US",
                "STATE_NAME": "NEW YORK", "LAT_DECIMAL": "40.6", "LONG_DECIMAL": "-73.8",
                "OWNERSHIP_TYPE_CODE": owner, "FACILITY_USE_CODE": use,
            } for site, _, _, owner, use in SITES])
            snapshot = import_towers.build_snapshot(atc, apt)
        self.assertEqual(sorted(t["id"] for t in snapshot["towers"]), ["CHS", "JFK"])
        self.assertEqual(snapshot["effectiveDate"], "2026-11-26")


if __name__ == "__main__":
    unittest.main()

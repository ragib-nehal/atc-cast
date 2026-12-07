"""Build the tower map snapshot from two FAA NASR CSV ZIP archives."""

import argparse
import csv
import hashlib
import io
import json
import math
import zipfile
from pathlib import Path


def read_rows(archive, member):
    with zipfile.ZipFile(archive) as bundle:
        with io.TextIOWrapper(bundle.open(member), encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))


# Airport ownership codes for the armed forces and the Coast Guard (NASR APT_BASE).
MILITARY_OWNERSHIP = {"MA", "MN", "MR", "CG"}


def is_military_only(airport):
    """A military-owned field closed to the public. Joint-use fields (public use) stay."""
    return airport["OWNERSHIP_TYPE_CODE"] in MILITARY_OWNERSHIP and airport["FACILITY_USE_CODE"] != "PU"


def site_key(row):
    return row["SITE_NO"], row["SITE_TYPE_CODE"]


def build_snapshot(atc_path, airport_path):
    airports = {site_key(row): row for row in read_rows(airport_path, "APT_BASE.csv")}
    towers = []
    dates = set()
    for row in read_rows(atc_path, "ATC_BASE.csv"):
        if row["COUNTRY_CODE"] != "US" or not row["FACILITY_TYPE"].startswith("ATCT"):
            continue
        airport = airports[site_key(row)]
        if airport["COUNTRY_CODE"] != "US" or airport["EFF_DATE"] != row["EFF_DATE"]:
            raise ValueError(f"Airport country or release mismatch: {row['FACILITY_ID']}")
        if is_military_only(airport):
            continue
        lat, lon = (float(airport[key]) for key in ("LAT_DECIMAL", "LONG_DECIMAL"))
        if not (math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180):
            raise ValueError(f"Invalid airport reference point: {row['FACILITY_ID']}")
        dates.add(row["EFF_DATE"].replace("/", "-"))
        towers.append({
            "id": row["FACILITY_ID"], "icao": row["ICAO_ID"],
            "name": row["FACILITY_NAME"], "city": row["CITY"], "state": row["STATE_CODE"],
            "stateName": airport["STATE_NAME"], "position": [lat, lon],
        })
    if len(dates) != 1 or len({tower["id"] for tower in towers}) != len(towers):
        raise ValueError("Expected one FAA cycle and a unique ID for every tower")
    effective_date = dates.pop()
    return {
        "effectiveDate": effective_date,
        "sourceUrl": "https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/"
                     f"NASR_Subscription/{effective_date}/",
        "sourceSha256": {label: hashlib.sha256(path.read_bytes()).hexdigest()
                         for label, path in (("ATC", atc_path), ("APT", airport_path))},
        "towers": sorted(towers, key=lambda tower: (tower["name"], tower["id"])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("atc_archive", type=Path)
    parser.add_argument("airport_archive", type=Path)
    args = parser.parse_args()
    snapshot = build_snapshot(args.atc_archive, args.airport_archive)
    towers = snapshot.pop("towers")
    # Keep one facility on each line so changes in the snapshot are reviewable.
    head = json.dumps(snapshot, indent=2).removesuffix("\n}")
    rows = ",\n".join("    " + json.dumps(tower, ensure_ascii=False) for tower in towers)
    output = Path(__file__).resolve().parents[1] / "src/data/towers.json"
    output.write_text(head + ',\n  "towers": [\n' + rows + "\n  ]\n}\n", encoding="utf-8", newline="\n")
    print(f"Wrote {len(towers)} tower records for {snapshot['effectiveDate']}")


if __name__ == "__main__":
    main()

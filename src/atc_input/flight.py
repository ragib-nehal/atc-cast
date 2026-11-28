"""Reference data for one aircraft: planned route, airline, and airframe.

Reads a local, pinned copy of Virtual Radar Server's standing data (CC0):
https://github.com/vradarserver/standing-data. Nothing is fetched at runtime.
Routes are filed per callsign, not per flight, so a route is *planned* and can
be out of date for today's flight. The browser compares it with the flown track.
"""

import csv
import re
from functools import lru_cache
from pathlib import Path

SOURCE = "Virtual Radar Server standing data (CC0)"
CALLSIGN = re.compile(r"^(?P<code>[A-Z]{2,3}|[A-Z][0-9]|[0-9][A-Z])(?P<number>\d[A-Z0-9]*)$")
NUMBER = re.compile(r"^(\d{1,4}|\d{1,3}[A-Z]|\d{1,2}[A-Z]{2}|[A-Z]{1,2})$")


def _rows(path: Path):
    if not path.is_file():
        return
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def _revision(root: Path) -> str | None:
    head = root / ".git" / "HEAD"
    try:
        ref = head.read_text().strip()
        if ref.startswith("ref: "):
            ref = (root / ".git" / ref[5:]).read_text().strip()
        return ref if re.fullmatch(r"[0-9a-f]{40}", ref) else None
    except OSError:
        return None


class StandingData:
    def __init__(self, root: Path):
        self.root = root.resolve(strict=True)
        if not (self.root / "routes" / "schema-01").is_dir():
            raise ValueError("Standing data is missing routes/schema-01")
        self.revision = _revision(self.root)
        self.airlines_by_icao: dict[str, dict] = {}
        self.icao_by_iata: dict[str, str] = {}
        for path in sorted((self.root / "airlines" / "schema-01").glob("*.csv")):
            for row in _rows(path):
                if row.get("ICAO"):
                    self.airlines_by_icao[row["ICAO"]] = row
                    if row.get("IATA"):
                        self.icao_by_iata.setdefault(row["IATA"], row["ICAO"])

    def normalize(self, callsign: str | None) -> str | None:
        """The repository's documented normalisation: ICAO code plus number without leading zeros."""
        if not callsign:
            return None
        match = CALLSIGN.match("".join(callsign.split()).upper())
        if not match:
            return None
        code = match["code"]
        if len(code) == 2:
            code = self.icao_by_iata.get(code, code)
        number = match["number"].lstrip("0")
        if not number or number.isalpha():
            number = "0" + number
        return code + number if NUMBER.match(number) else None

    def route(self, callsign: str | None) -> dict | None:
        normalized = self.normalize(callsign)
        if not normalized:
            return None
        code = CALLSIGN.match(normalized)["code"]
        folder = self.root / "routes" / "schema-01" / code[0]
        files = [folder / f"{code}-all.csv"]
        files += [folder / f"{code}-{digit}.csv" for digit in "0123456789"]
        row = next((r for path in files for r in self._file(path) if r.get("Callsign") == normalized), None)
        if not row or not row.get("AirportCodes"):
            return None
        stops = [self.airport(code) or {"code": code} for code in row["AirportCodes"].split("-")]
        return {"callsign": normalized, "airports": stops, "airline": self.airline(row.get("AirlineCode"))}

    def airline(self, code: str | None) -> dict | None:
        row = self.airlines_by_icao.get(code or "")
        return {"icao": row["ICAO"], "iata": row.get("IATA") or None, "name": row["Name"]} if row else None

    def airport(self, code: str) -> dict | None:
        if not re.fullmatch(r"[A-Z0-9]{3,4}", code or ""):
            return None
        path = self.root / "airports" / "schema-01" / code[0] / f"{code[:2]}.csv"
        for row in self._file(path):
            if row.get("Code") == code:
                try:
                    lat, lon = float(row["Latitude"]), float(row["Longitude"])
                except (TypeError, ValueError):
                    lat = lon = None
                return {"code": code, "name": row.get("Name"), "location": row.get("Location") or None,
                        "country": row.get("CountryISO2") or None, "iata": row.get("IATA") or None,
                        "latitude": lat, "longitude": lon}
        return None

    def aircraft(self, icao24: str) -> dict | None:
        key = (icao24 or "").upper()
        if not re.fullmatch(r"[0-9A-F]{6}", key):
            return None
        path = self.root / "aircraft" / "schema-01" / key[0] / key[:2] / f"{key[:3]}.csv"
        for row in self._file(path):
            if row.get("ICAO") == key:
                return {"registration": row.get("Registration") or None, "type_icao": row.get("ModelICAO") or None,
                        "model": row.get("ManufacturerAndModel") or None, "operator": row.get("Operator") or None,
                        "year_built": row.get("YearBuilt") or None}
        return None

    @lru_cache(maxsize=512)
    def _file(self, path: Path) -> tuple:
        return tuple(_rows(path) or ())

    def lookup(self, icao24: str, callsign: str | None) -> dict:
        return {"source": SOURCE, "revision": self.revision, "aircraft": self.aircraft(icao24),
                "route": self.route(callsign)}

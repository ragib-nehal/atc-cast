"""Parse one provider payload into contract items (data/schemas/aviation_context.schema.json).

Each parser returns (items, rejected_count). Unknown values stay null; an item
whose required time or position cannot be read is rejected and counted, never
shown with a guessed value.
"""

import hashlib
import json
import math
import re
import xml.etree.ElementTree as ElementTree
from datetime import datetime, timezone

NAS_PAGE = "https://nasstatus.faa.gov/"
UTC_TEXT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z")
# A NOTAM's effective range: YYMMDDhhmm-YYMMDDhhmm, PERM, or an estimated end.
NOTAM_RANGE = re.compile(r"(\d{10})-(\d{10}|PERM)(EST)?\s*$")
PUBLISHED_UTC = re.compile(r"([A-Z][a-z]{2}) (\d{1,2}) at (\d{2}):(\d{2}) UTC\.?")


def utc(moment: datetime) -> str:
    """UTC ISO 8601 with a Z suffix; milliseconds only when present."""
    moment = moment.astimezone(timezone.utc)
    spec = "milliseconds" if moment.microsecond else "seconds"
    return moment.isoformat(timespec=spec).replace("+00:00", "Z")


def _epoch(value) -> str | None:
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        return None
    return utc(datetime.fromtimestamp(value, timezone.utc))


def _iso(value) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return utc(moment) if moment.tzinfo else None


def is_utc(value) -> bool:
    return isinstance(value, str) and bool(UTC_TEXT.fullmatch(value)) and _iso(value) is not None


def _text(value) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _number(value) -> float | int | None:
    return value if type(value) in (int, float) and math.isfinite(value) else None


def code_index(airports: dict, field: str) -> dict[str, set[str]]:
    """Map each exact code in one identifier field to the airport IDs that carry it."""
    index: dict[str, set[str]] = {}
    for feature in airports["features"]:
        code = feature["properties"].get(field)
        if code:
            index.setdefault(code, set()).add(feature["id"])
    return index


def _join(index: dict[str, set[str]], code: str) -> str | None:
    """Link only a unique match; an ambiguous or unknown code stays unlinked."""
    ids = index.get(code, set())
    return next(iter(ids)) if len(ids) == 1 else None


def _event_id(*parts) -> str:
    return "nas-" + hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:16]


def _child(element, tag: str) -> str | None:
    found = element.find(tag)
    return _text(found.text) if found is not None else None


def _closure_times(reason: str, start_text: str | None, reopen_text: str | None):
    """Times from the NOTAM range, checked against the published text. None means reject."""
    match = NOTAM_RANGE.search(reason)
    if not match:
        return (None, None)
    start = datetime.strptime(match.group(1), "%y%m%d%H%M").replace(tzinfo=timezone.utc)
    end = (None if match.group(2) == "PERM"
           else datetime.strptime(match.group(2), "%y%m%d%H%M").replace(tzinfo=timezone.utc))
    for moment, text in ((start, start_text), (end, reopen_text)):
        if moment is None or text is None:
            continue
        published = PUBLISHED_UTC.fullmatch(text)
        if not published or (published.group(1), int(published.group(2)), int(published.group(3)),
                             int(published.group(4))) != (moment.strftime("%b"), moment.day, moment.hour,
                                                          moment.minute):
            return None
    return (utc(start), utc(end) if end else None)


def parse_faa(xml: str, airports: dict) -> tuple[list[dict], int]:
    """Parse the FAA NAS Status airport-status XML. FAA codes join on the OurAirports local code."""
    if "<!ENTITY" in xml or "<!entity" in xml:
        raise ValueError("Refusing XML with entity declarations")
    root = ElementTree.fromstring(xml)
    index = code_index(airports, "local_code")
    items, rejected = [], 0

    def add(event_type, code, reason, starts_at, ends_at, scope):
        items.append({
            "event_id": _event_id(event_type, code, reason, starts_at, scope),
            "airport_id": _join(index, code), "airport_code": code, "event_type": event_type,
            "reason": reason, "starts_at": starts_at, "ends_at": ends_at, "scope": scope,
            "advisory_url": NAS_PAGE,
        })

    for delay in root.findall("Delay_type"):
        stops = delay.findall("Ground_Stop_List/Program")
        delays = delay.findall("Ground_Delay_List/Ground_Delay")
        closures = delay.findall("Airport_Closure_List/Airport")
        general = delay.findall("Arrival_Departure_Delay_List/Delay")
        known = stops + delays + closures + general
        # Count entries of any list this parser does not know, so a shape change is visible.
        rejected += sum(len(list(entries)) for entries in delay if entries.tag != "Name") - len(known)
        for program in stops:
            code = _child(program, "ARPT")
            if not code:
                rejected += 1
                continue
            # The feed gives no start and only a local end time without a date: keep both unknown.
            add("ground_stop", code, _child(program, "Reason"), None, None, None)
        for program in delays:
            code = _child(program, "ARPT")
            if not code:
                rejected += 1
                continue
            parts = [f"{label} {value}" for label, value in
                     (("Average delay", _child(program, "Avg")), ("maximum", _child(program, "Max"))) if value]
            add("ground_delay_program", code, _child(program, "Reason"), None, None, "; ".join(parts) or None)
        for closure in closures:
            code, text = _child(closure, "ARPT"), _child(closure, "Reason")
            times = _closure_times(text or "", _child(closure, "Start"), _child(closure, "Reopen"))
            if not code or not text or times is None:
                rejected += 1
                continue
            # The closure text states what is closed (its scope); the feed gives no cause.
            add("airport_closure", code, None, times[0], times[1], text)
        for entry in general:
            code, timing = _child(entry, "ARPT"), entry.find("Arrival_Departure")
            direction = timing.get("Type") if timing is not None else None
            low, high = (_child(timing, "Min"), _child(timing, "Max")) if timing is not None else (None, None)
            if not code or direction not in ("Arrival", "Departure") or not low or not high:
                rejected += 1
                continue
            trend = _child(timing, "Trend")
            scope = f"{direction} delays of {low} to {high}" + (f", trend {trend.lower()}" if trend else "")
            # The feed's reason is a short code such as VOL:Multi-taxi; it is kept as published.
            add(f"{direction.lower()}_delay", code, _child(entry, "Reason"), None, None, scope)
    return items, rejected


def parse_weather(payload: list[dict], airports: dict) -> tuple[list[dict], int]:
    """Parse Aviation Weather Center METAR and TAF JSON. Stations join on the ICAO code."""
    index = code_index(airports, "icao_code")
    items, rejected = [], 0
    for report in payload if isinstance(payload, list) else []:
        station = _text(report.get("icaoId")) if isinstance(report, dict) else None
        if not station:
            rejected += 1
            continue
        if "rawTAF" in report:
            kind, summary = "TAF", _text(report.get("rawTAF"))
            issued, observed = _iso(report.get("issueTime")), None
            valid_from, valid_until = _epoch(report.get("validTimeFrom")), _epoch(report.get("validTimeTo"))
            when = issued
        elif report.get("metarType") in ("METAR", "SPECI"):
            kind, summary = "METAR", _text(report.get("rawOb"))
            issued, observed, valid_from, valid_until = None, _epoch(report.get("obsTime")), None, None
            when = observed
        else:
            rejected += 1
            continue
        if not summary or not when:
            rejected += 1
            continue
        items.append({
            "report_id": f"{station}-{kind}-{when}", "airport_id": _join(index, station),
            "station_or_area": station, "kind": kind, "issued_at": issued, "observed_at": observed,
            "valid_from": valid_from, "valid_until": valid_until, "summary": summary,
            "report_url": f"https://aviationweather.gov/api/data/{kind.lower()}?ids={station}",
        })
    if not isinstance(payload, list):
        rejected += 1
    return items, rejected


def parse_aircraft(payload: dict) -> tuple[list[dict], int]:
    """Parse an adsb.lol point query. Position time is the response time minus seen_pos."""
    aircraft = payload.get("ac") if isinstance(payload, dict) else None
    aircraft = aircraft if isinstance(aircraft, list) else []
    now = _number(payload.get("now")) if isinstance(payload, dict) else None
    if now is None:
        return [], len(aircraft)
    items, rejected = [], 0
    for plane in aircraft:
        plane = plane if isinstance(plane, dict) else {}
        hex_id, lat, lon, age = (_text(plane.get("hex")), _number(plane.get("lat")), _number(plane.get("lon")),
                                 _number(plane.get("seen_pos")))
        if (not hex_id or lat is None or lon is None or age is None or age < 0
                or not -90 <= lat <= 90 or not -180 <= lon <= 180):
            rejected += 1
            continue
        speed = _number(plane.get("gs"))
        items.append({
            "aircraft_id": hex_id, "callsign": _text(plane.get("flight")), "latitude": lat, "longitude": lon,
            # alt_baro is "ground" on the surface; that is not a measured altitude, so it stays null.
            "altitude_ft": _number(plane.get("alt_baro")),
            "ground_speed_kt": speed if speed is not None and speed >= 0 else None,
            "observed_at": utc(datetime.fromtimestamp(now / 1000 - age, timezone.utc)),
        })
    return items, rejected

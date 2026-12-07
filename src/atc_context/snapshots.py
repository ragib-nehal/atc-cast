"""Assemble data/context.json from saved provider files and their .meta.json records."""

import json
import os
import tempfile
from pathlib import Path
from xml.etree.ElementTree import ParseError

from atc_contracts import external_root, sha256_file

from .providers import is_utc, parse_aircraft, parse_faa, parse_weather

META_FIELDS = {"source", "source_url", "retrieved_at", "data_as_of", "coverage", "is_illustrative", "input_sha256"}
ADVISORY_FIELDS = {"event_id", "airport_id", "airport_code", "event_type", "reason", "starts_at", "ends_at",
                   "scope", "advisory_url"}
# Shown when a layer has no input: no usable result, so the layer is unavailable.
DEFAULT_SOURCES = {
    "advisories": ("FAA NAS Status", "https://nasstatus.faa.gov/"),
    "weather": ("Aviation Weather Center", "https://aviationweather.gov/data/api/"),
    "aircraft": ("adsb.lol", "https://www.adsb.lol/"),
}


def _meta(path: Path) -> dict:
    meta_path = path.with_name(path.name + ".meta.json")
    if not meta_path.is_file():
        raise ValueError(f"{path.name} has no sibling {meta_path.name}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if not isinstance(meta, dict) or set(meta) != META_FIELDS:
        raise ValueError(f"{meta_path.name} fields must be {sorted(META_FIELDS)}")
    if not is_utc(meta["retrieved_at"]) or not (meta["data_as_of"] is None or is_utc(meta["data_as_of"])):
        raise ValueError(f"{meta_path.name}: times must be UTC ISO 8601 ending in Z")
    if not str(meta["source_url"]).startswith("https://") or type(meta["is_illustrative"]) is not bool:
        raise ValueError(f"{meta_path.name}: needs an https source_url and a boolean is_illustrative")
    if not all(isinstance(meta[f], str) and meta[f].strip() for f in ("source", "coverage")):
        raise ValueError(f"{meta_path.name}: needs a source and a coverage label")
    if sha256_file(path) != meta["input_sha256"]:
        raise ValueError(f"{path.name}: SHA-256 differs from {meta_path.name}")
    return meta


def _unavailable(name: str, meta: dict | None = None) -> dict:
    source, url = DEFAULT_SOURCES[name]
    return {
        "source": meta["source"] if meta else source, "source_url": meta["source_url"] if meta else url,
        "retrieved_at": meta["retrieved_at"] if meta else None, "data_as_of": None,
        "coverage": meta["coverage"] if meta else "Not captured for this snapshot",
        "is_illustrative": meta["is_illustrative"] if meta else False,
        "state": "unavailable", "rejected_count": 0, "items": [],
    }


def _valid_advisory(item) -> bool:
    if not isinstance(item, dict) or set(item) != ADVISORY_FIELDS:
        return False
    texts = ("event_id", "airport_code", "event_type")
    return (all(isinstance(item[f], str) and item[f].strip() for f in texts)
            and str(item["advisory_url"]).startswith("https://")
            and (item["airport_id"] is None or (isinstance(item["airport_id"], str) and item["airport_id"].isdigit()))
            and all(item[f] is None or isinstance(item[f], str) for f in ("reason", "scope"))
            and all(item[f] is None or is_utc(item[f]) for f in ("starts_at", "ends_at")))


def _parse_archive(text: str) -> tuple[list[dict], int]:
    """A reviewed JSON array of advisory items already in the contract shape."""
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("The FAA archive must be a JSON array of advisory items")
    items = [item for item in data if _valid_advisory(item)]
    return items, len(data) - len(items)


def build_snapshot(airports_file: Path, output_file: Path, faa: Path | None = None,
                   faa_archive: Path | None = None, weather: Path | None = None,
                   aircraft: Path | None = None) -> dict:
    """Write context.json and return a report. Reads local files only."""
    if faa and faa_archive:
        raise ValueError("Pass --faa or --faa-archive, not both")
    airports = json.loads(airports_file.read_text(encoding="utf-8"))
    if airports.get("type") != "FeatureCollection" or airports.get("schema_version") != 1:
        raise ValueError("--airports must be an airports.geojson catalog")
    inputs = {
        "advisories": (faa_archive, _parse_archive) if faa_archive else
                      (faa, lambda text: parse_faa(text, airports)),
        "weather": (weather, lambda text: parse_weather(json.loads(text), airports)),
        "aircraft": (aircraft, lambda text: parse_aircraft(json.loads(text))),
    }
    # Check every meta file and hash before parsing or writing anything.
    metas = {name: _meta(path) for name, (path, _) in inputs.items() if path}
    output_file = external_root(output_file.parent) / output_file.name

    context, report = {"schema_version": 1}, {}
    for name, (path, parse) in inputs.items():
        if not path:
            context[name], report[name] = _unavailable(name), "unavailable: no input"
            continue
        meta = metas[name]
        try:
            items, rejected = parse(path.read_text(encoding="utf-8"))
        except (ParseError, json.JSONDecodeError, ValueError, AttributeError, TypeError) as error:
            context[name], report[name] = _unavailable(name, meta), f"unavailable: {error}"
            continue
        context[name] = {
            "source": meta["source"], "source_url": meta["source_url"], "retrieved_at": meta["retrieved_at"],
            "data_as_of": meta["data_as_of"], "coverage": meta["coverage"],
            "is_illustrative": meta["is_illustrative"], "state": "available", "rejected_count": rejected,
            "items": items,
        }
        report[name] = f"available: {len(items)} items, {rejected} rejected"

    output_file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=output_file.parent, delete=False,
                                     suffix=".tmp") as handle:
        json.dump(context, handle, ensure_ascii=False, allow_nan=False, indent=2)
        handle.write("\n")
    os.replace(handle.name, output_file)
    return report

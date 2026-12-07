"""python -m atc_context snapshot: build data/context.json from saved local files."""

import argparse
import json
import sys
from pathlib import Path

from .snapshots import build_snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atc_context")
    commands = parser.add_subparsers(dest="command", required=True)
    snapshot = commands.add_parser("snapshot", help="build context.json from saved provider files")
    snapshot.add_argument("--airports", type=Path, required=True, help="the pinned airports.geojson")
    snapshot.add_argument("--output", type=Path, required=True, help="where to write context.json")
    snapshot.add_argument("--faa", type=Path, help="a saved FAA NAS Status airport-status XML")
    snapshot.add_argument("--faa-archive", type=Path, help="a reviewed JSON array of advisory items")
    snapshot.add_argument("--weather", type=Path, help="a saved Aviation Weather Center METAR/TAF JSON")
    snapshot.add_argument("--aircraft", type=Path, help="a saved adsb.lol point query JSON")
    args = parser.parse_args(argv)
    try:
        report = build_snapshot(args.airports, args.output, faa=args.faa, faa_archive=args.faa_archive,
                                weather=args.weather, aircraft=args.aircraft)
    except (ValueError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

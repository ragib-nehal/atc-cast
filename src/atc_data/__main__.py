"""Prepare ATC data locally, with an optional pinned UWB-ATCC download."""

import argparse
import hashlib
import json
import os
import wave
from pathlib import Path

from atc_contracts import load_manifest, validate_records

from .prepare import initialize, prepare
from .training import export_training
from .uwb import catalog_uwb
from .uwb_source import fetch_uwb, import_uwb


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data-root", default=os.environ.get("ATC_DATA_ROOT"))
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    commands.add_parser("fetch-uwb", help="Download and verify the pinned UWB training shards")
    commands.add_parser("import-uwb", help="Unpack verified UWB shards and audit rejected clips")
    training = commands.add_parser("export-training", help="Write cleaned ASR pairs and app development inputs")
    training.add_argument("--version", required=True)
    build = commands.add_parser("prepare")
    build.add_argument("--catalog", type=Path, required=True)
    build.add_argument("--version", required=True)
    build.add_argument("--seed", default="atc-v1")
    build.add_argument("--demo-session", action="append", default=[], metavar="SOURCE:SESSION")
    check = commands.add_parser("validate")
    check.add_argument("--manifest-dir", type=Path, required=True)
    pilot = commands.add_parser("pilot")
    pilot.add_argument("--manifest", type=Path, required=True)
    pilot.add_argument("--count", type=int, default=30)
    uwb = commands.add_parser("catalog-uwb")
    uwb.add_argument("--export", type=Path, required=True)
    uwb.add_argument("--output", type=Path, required=True)
    uwb.add_argument("--revision", required=True)
    return cli


def main() -> None:
    cli = parser()
    args = cli.parse_args()
    if not args.data_root:
        cli.error("Set ATC_DATA_ROOT or pass --data-root")
    root = Path(args.data_root).expanduser().resolve()
    try:
        if args.command == "init":
            initialize(root)
            result = {"status": "Data folders created"}
        elif args.command == "fetch-uwb":
            result = fetch_uwb(root)
        elif args.command == "import-uwb":
            result = import_uwb(root)
        elif args.command == "export-training":
            result = export_training(root, args.version)
        elif args.command == "prepare":
            result = prepare(root, args.catalog, args.version, args.seed, set(args.demo_session))
        elif args.command == "validate":
            records = []
            for split in ("development", "validation", "test", "demo"):
                records.extend(load_manifest(args.manifest_dir / f"{split}.jsonl", root,
                                             allowed_splits={split}))
            if not records:
                raise ValueError("Manifest collection is empty")
            validate_records(records, root)
            result = {"status": "Manifest checks passed", "clips": len(records)}
        elif args.command == "pilot":
            if args.count <= 0:
                raise ValueError("Pilot count must be positive")
            records = load_manifest(args.manifest, root, allowed_splits={"development"})
            eligible = [r for r in records if r["speaker_role"] == "controller"]
            eligible.sort(key=lambda r: hashlib.sha256(r["clip_id"].encode()).hexdigest())
            result = {"requested": args.count, "selected": len(eligible[:args.count]),
                      "clip_ids": [r["clip_id"] for r in eligible[:args.count]],
                      "note": "Curated controller roles; command coverage needs human annotation."}
        else:
            count = catalog_uwb(root, args.export, args.output, args.revision)
            result = {"catalog_rows": count}
    except (ValueError, OSError, KeyError, TypeError, EOFError, wave.Error) as error:
        cli.exit(2, f"Data intake failed: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

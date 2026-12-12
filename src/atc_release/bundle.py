"""Assemble a verified release bundle: the Vite build, the three JSON artifacts, and approved audio.

The bundle is a static folder that runs locally or on a static host. Only
allowlisted files are copied. The staged folder is checked once, as a whole,
before it is published under its final name, and a receipt written beside it
(never inside it) records what it holds and where each part came from.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from atc_contracts import external_root, sha256_file
from atc_contracts.schema import errors, load

from .replay import read_release_review

# Vite's output: index.html and hashed files in assets/, plus what the app copies from public/:
# the favicon, its photographs in img/, and its fonts with their OFL licence texts. Anything
# else, such as a source map, a .env file, or a stray data folder, is refused.
WEB_FILE = re.compile(r"index\.html|favicon\.svg|assets/[A-Za-z0-9._-]+\.(?:js|mjs|css|woff2?|svg|png)"
                      r"|img/[A-Za-z0-9._-]+\.(?:jpg|png|webp)|fonts/[A-Za-z0-9._-]+\.(?:woff2|txt)")
AUDIO_FILE = re.compile(r"audio/([A-Za-z0-9_-]+)\.wav")
DATA_FILES = {"airports.geojson": "airport_catalog.schema.json", "context.json": "aviation_context.schema.json",
              "clips.json": "replay_catalog.schema.json"}
ADVISORY_LAYERS = ("advisories", "weather")


def _files(root: Path) -> dict[str, Path]:
    """Every file under root by its POSIX relative path; links are refused."""
    found = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(f"{relative} is a link, which is not allowed in a release")
        if path.is_file():
            found[relative] = path
    return found


def _read_json(path: Path, name: str):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"{name} could not be read: {error}") from None


def _plan(web_dist: Path, replay_dir: Path, airports: Path, context: Path) -> dict[str, Path]:
    """Map each bundle path to its source, refusing anything outside the allowlist."""
    plan = {}
    for relative, path in _files(web_dist.resolve(strict=True)).items():
        if not WEB_FILE.fullmatch(relative):
            raise ValueError(f"web build file {relative} is not allowed in a release")
        plan[relative] = path
    if "index.html" not in plan:
        raise ValueError("the web build has no index.html; run npm --prefix web run build")
    replay = _files(replay_dir.resolve(strict=True))
    if "data/clips.json" not in replay:
        raise ValueError("the replay folder has no data/clips.json; export it with python -m atc_release.replay")
    for relative, path in replay.items():
        if relative != "data/clips.json" and not AUDIO_FILE.fullmatch(relative):
            raise ValueError(f"replay file {relative} is not allowed in a release")
        plan[relative] = path
    plan["data/airports.geojson"] = airports.resolve(strict=True)
    plan["data/context.json"] = context.resolve(strict=True)
    return plan


def _check_bundle(root: Path, review: dict) -> dict:
    """Check a complete bundle folder and return what the receipt needs."""
    data = {}
    for name, schema in DATA_FILES.items():
        value = _read_json(root / "data" / name, name)
        problems = errors(value, load(schema))
        if problems:
            raise ValueError(f"{name} does not match {schema}: {'; '.join(problems[:3])}")
        data[name] = value
    airport_ids = {feature["id"] for feature in data["airports.geojson"]["features"]}
    clips = data["clips.json"]["clips"]

    referenced = set()
    for clip in clips:
        clip_id = clip["clip_id"]
        if clip["airport_id"] is not None and clip["airport_id"] not in airport_ids:
            raise ValueError(f"{clip_id}: airport_id {clip['airport_id']} is not in airports.geojson")
        if clip["audio_url"] != f"audio/{clip_id}.wav":
            raise ValueError(f"{clip_id}: audio_url must be audio/{clip_id}.wav")
        audio = root / clip["audio_url"]
        if not audio.is_file():
            raise ValueError(f"{clip_id}: {clip['audio_url']} is missing")
        head = audio.read_bytes()[:12]
        if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            raise ValueError(f"{clip_id}: {clip['audio_url']} is not a WAV file")
        if sha256_file(audio) != clip["audio_sha256"]:
            raise ValueError(f"{clip_id}: {clip['audio_url']} checksum differs from clips.json")
        referenced.add(clip["audio_url"])
    for relative in _files(root):
        if relative.startswith("audio/") and relative not in referenced:
            raise ValueError(f"{relative} is not referenced by clips.json")
    for layer in ADVISORY_LAYERS:
        for item in data["context.json"][layer]["items"]:
            if item["airport_id"] is not None and item["airport_id"] not in airport_ids:
                raise ValueError(f"context.json {layer}: airport_id {item['airport_id']} is not in airports.geojson")

    # The bundle must carry exactly the clips and runs the release review selected.
    selected = {entry["clip_id"]: entry for entry in review["clips"]}
    exported = {clip["clip_id"]: clip for clip in clips}
    for clip_id in sorted(selected.keys() | exported.keys()):
        entry, clip = selected.get(clip_id), exported.get(clip_id)
        if entry is None or clip is None:
            raise ValueError(f"{clip_id}: listed in only one of the release review and clips.json")
        if (clip["run_id"], clip["airport_id"]) != (entry["run_id"], entry["airport_id"]):
            raise ValueError(f"{clip_id}: the exported run or airport differs from the release review")
        if (clip["model"], clip["model_revision"]) != (review["model"], review["model_revision"]):
            raise ValueError(f"{clip_id}: the exported model differs from the release review")
        comparison = clip.get("comparison")
        if "compare_model" not in review:
            if comparison is not None:
                raise ValueError(f"{clip_id}: clips.json has a comparison the release review does not name")
        elif (comparison is None or comparison["run_id"] != entry["compare_run_id"]
              or (comparison["model"], comparison["model_revision"])
              != (review["compare_model"], review["compare_model_revision"])):
            raise ValueError(f"{clip_id}: the exported comparison differs from the release review")
    return data


def _receipt(data: dict, review: dict, review_sha256: str, files: dict[str, str]) -> dict:
    airports, context, clips = data["airports.geojson"], data["context.json"], data["clips.json"]["clips"]
    attribution = [{"name": "OurAirports", "url": "https://ourairports.com/"}]
    for layer in ("advisories", "weather"):
        attribution.append({"name": context[layer]["source"], "url": context[layer]["source_url"]})
    for clip in clips:
        attribution.append({"name": clip["attribution"], "url": clip["license_url"]})
    unique = [dict(pair) for pair in dict.fromkeys(tuple(sorted(a.items())) for a in attribution)]
    identity = json.dumps({"audience": review["audience"], "files": files}, sort_keys=True).encode()
    return {
        "schema_version": 1,
        "release_id": f"rel-{hashlib.sha256(identity).hexdigest()[:16]}",
        "audience": review["audience"],
        "review": {"reviewed_by": review["reviewed_by"], "reviewed_at": review["reviewed_at"], "sha256": review_sha256},
        "model": review["model"],
        "model_revision": review["model_revision"],
        "airports": {"source_revision": airports["source_revision"], "source_sha256": airports["source_sha256"],
                     "airport_count": len(airports["features"])},
        "context": {
            layer: {"source": context[layer]["source"], "source_url": context[layer]["source_url"],
                    "state": context[layer]["state"], "retrieved_at": context[layer]["retrieved_at"],
                    "is_illustrative": context[layer]["is_illustrative"], "item_count": len(context[layer]["items"])}
            for layer in ("advisories", "weather")
        },
        "clips": [{key: clip[key] for key in ("clip_id", "run_id", "status", "source_id", "source_version",
                                               "audio_sha256")} for clip in clips],
        "attribution": unique,
        "files": files,
    }


def build_release_bundle(web_dist: Path, replay_dir: Path, airports: Path, context: Path, release_review: Path,
                         output_dir: Path, receipt: Path) -> Path:
    """Write a new verified bundle at output_dir and its receipt, or raise ValueError and write nothing."""
    review = read_release_review(release_review)
    output_dir = external_root(output_dir.parent) / output_dir.name
    receipt = external_root(receipt.parent) / receipt.name
    if receipt.is_relative_to(output_dir):
        raise ValueError("Write the receipt outside the bundle; it holds the reviewer's name")
    for path in (output_dir, receipt):
        if path.exists():
            raise ValueError(f"{path} already exists; write each release to a new path")
    plan = _plan(web_dist, replay_dir, airports, context)

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".bundle-", dir=output_dir.parent))
    try:
        for relative, source in plan.items():
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        data = _check_bundle(staging, review)
        files = {relative: sha256_file(path) for relative, path in _files(staging).items()}
        if set(files) != set(plan):
            raise ValueError("the staged bundle differs from the planned file list")
        record = _receipt(data, review, sha256_file(release_review), files)
        staging.rename(output_dir)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    receipt.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=receipt.parent, delete=False, encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
        handle.write("\n")
    os.replace(handle.name, receipt)
    return output_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atc_release.bundle", description=__doc__.splitlines()[0])
    parser.add_argument("--web-dist", type=Path, required=True, help="web/dist from npm run build")
    parser.add_argument("--replay-dir", type=Path, required=True, help="an APP1 export (data/clips.json, audio/)")
    parser.add_argument("--airports", type=Path, required=True, help="the APP2 airports.geojson")
    parser.add_argument("--context", type=Path, required=True, help="the APP3 context.json")
    parser.add_argument("--release-review", type=Path, required=True, help="the review the replay was exported with")
    parser.add_argument("--output-dir", type=Path, required=True, help="a new folder for this release")
    parser.add_argument("--receipt", type=Path, required=True, help="a new receipt path outside the release")
    args = parser.parse_args(argv)
    try:
        bundle = build_release_bundle(args.web_dist, args.replay_dir, args.airports, args.context,
                                      args.release_review, args.output_dir, args.receipt)
    except (ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    record = json.loads(args.receipt.read_text(encoding="utf-8"))
    print(json.dumps({
        "output_dir": str(bundle),
        "receipt": str(args.receipt),
        "release_id": record["release_id"],
        "audience": record["audience"],
        "clips": len(record["clips"]),
        "files": len(record["files"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

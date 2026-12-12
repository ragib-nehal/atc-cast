"""Export reviewed demo runs as a replay bundle: data/clips.json and audio/<clip_id>.wav.

The exporter never runs speech recognition. It projects saved runs from the
local recording demo into the public replay contract
(data/schemas/replay_catalog.schema.json), checks them against the manifest
and the release review, and copies the original audio unchanged. When the
review names a comparison model, each clip also carries that model's saved run
as `comparison`, checked by the same rules.
"""

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path

from atc_contracts import external_root, load_manifest, resolve_file, sha256_file

REVIEW_FIELDS = {"schema_version", "audience", "reviewed_by", "reviewed_at", "model", "model_revision",
                 "sources", "clips"}
REVIEW_CLIP_FIELDS = {"clip_id", "run_id", "airport_id", "airport_ident", "airport_evidence", "public_clearance"}
# Optional: a second model's saved run per clip, shown beside the main result.
COMPARE_FIELDS = {"compare_model", "compare_model_revision"}
COMPARE_CLIP_FIELD = "compare_run_id"
AUDIENCES = {"team", "permitted_viewers", "public"}
STATUSES = ("explained", "uncertain", "unsupported")
# The clause-by-clause reading, copied field by field so nothing else in it reaches the bundle.
UNDERSTANDING_FIELDS = {"clauses", "unmatched", "flags", "callsign", "coverage", "complete", "summary",
                        "instruction_count"}
CLIP_ID = re.compile(r"[A-Za-z0-9_-]+")
RUN_ID = re.compile(r"[0-9a-f]{32}")


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def read_release_review(path: Path) -> dict:
    review = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(review, dict) or set(review) not in (REVIEW_FIELDS, REVIEW_FIELDS | COMPARE_FIELDS):
        raise ValueError("Release review fields differ from release_review.schema.json")
    compare = COMPARE_FIELDS <= set(review)
    if review["schema_version"] != 1 or review["audience"] not in AUDIENCES:
        raise ValueError("Release review needs schema_version 1 and a known audience")
    for field in ("reviewed_by", "model", "model_revision", *(sorted(COMPARE_FIELDS) if compare else ())):
        if not _text(review[field]):
            raise ValueError(f"Release review is missing {field}")
    if compare and (review["compare_model"], review["compare_model_revision"]) == (review["model"],
                                                                                   review["model_revision"]):
        raise ValueError("Release review compares a model with itself")
    date.fromisoformat(review["reviewed_at"])
    if not isinstance(review["sources"], dict) or not isinstance(review["clips"], list) or not review["clips"]:
        raise ValueError("Release review needs sources and at least one clip")
    for source_id, source in review["sources"].items():
        if (not isinstance(source, dict) or set(source) != {"attribution", "license_url"}
                or not _text(source["attribution"]) or not str(source["license_url"]).startswith("https://")):
            raise ValueError(f"Release review source {source_id} needs attribution and an https license URL")
    seen = set()
    for entry in review["clips"]:
        expected = REVIEW_CLIP_FIELDS | ({COMPARE_CLIP_FIELD} if compare else set())
        if not isinstance(entry, dict) or set(entry) != expected:
            raise ValueError("Release review clip fields differ from release_review.schema.json; "
                             "with a compare_model, every clip needs a compare_run_id")
        clip_id = entry["clip_id"]
        if not isinstance(clip_id, str) or not CLIP_ID.fullmatch(clip_id):
            raise ValueError(f"Unsafe clip ID in the release review: {clip_id!r}")
        if not isinstance(entry["run_id"], str) or not RUN_ID.fullmatch(entry["run_id"]):
            raise ValueError(f"{clip_id}: invalid run ID")
        if compare and not (isinstance(entry[COMPARE_CLIP_FIELD], str) and RUN_ID.fullmatch(entry[COMPARE_CLIP_FIELD])
                            and entry[COMPARE_CLIP_FIELD] != entry["run_id"]):
            raise ValueError(f"{clip_id}: invalid comparison run ID")
        if clip_id in seen:
            raise ValueError(f"{clip_id}: listed more than once; select exactly one saved run per clip")
        seen.add(clip_id)
        airport = entry["airport_id"]
        if airport is not None and not (isinstance(airport, str) and airport.isdigit()
                                        and _text(entry["airport_ident"]) and _text(entry["airport_evidence"])):
            raise ValueError(f"{clip_id}: an airport mapping needs the airport_id, ident, and evidence")
        for field in ("airport_ident", "airport_evidence", "public_clearance"):
            if entry[field] is not None and not _text(entry[field]):
                raise ValueError(f"{clip_id}: {field} must be text or null")
    return review


def _check_run(run: dict, entry: dict, row: dict, manifest_sha256: str, model: tuple[str, str],
               run_id: str | None = None) -> None:
    clip_id = entry["clip_id"]
    run_id = run_id or entry["run_id"]
    if run.get("run_id") != run_id:
        raise ValueError(f"{clip_id}: the run file does not hold run {run_id}")
    if run.get("clip", {}).get("clip_id") != clip_id:
        raise ValueError(f"{clip_id}: run {run_id} belongs to another clip")
    if run.get("output_origin") != "fresh":
        raise ValueError(f"{clip_id}: only an original saved run can be exported")
    if run.get("clip", {}).get("split") not in {"development", "demo"}:
        raise ValueError(f"{clip_id}: the run's split is not development or demo")
    if run.get("audio_sha256") != row["sha256"]:
        raise ValueError(f"{clip_id}: the run's audio checksum differs from the manifest")
    if run.get("manifest_sha256") != manifest_sha256:
        raise ValueError(f"{clip_id}: the run was made from a different manifest")
    if run["clip"].get("source_review_sha256") != row["source_review_sha256"]:
        raise ValueError(f"{clip_id}: the run used a different source review")
    if (run.get("model"), run.get("model_revision")) != model:
        raise ValueError(f"{clip_id}: run {run_id}'s model differs from the release review's model")
    status = run.get("status")
    if status not in STATUSES:
        raise ValueError(f"{clip_id}: unknown status {status!r}")
    understanding = run.get("understanding")
    if not isinstance(understanding, dict) or set(understanding) < UNDERSTANDING_FIELDS:
        raise ValueError(f"{clip_id}: run {run_id} has no clause-by-clause reading; "
                         "it predates the current pipeline, so make a fresh run")
    if status == "explained":
        # Altitude and heading commands, or a reading where every clause is understood (for example a
        # frequency change), as demo_result.schema.json allows.
        ok = (_text(run.get("explanation")) and isinstance(run.get("callsign"), dict)
              and (bool(run.get("commands")) or understanding.get("complete") is True)
              and run.get("reason") is None and run.get("reason_code") is None)
    else:
        ok = (run.get("explanation") is None and run.get("callsign") is None and run.get("commands") == []
              and _text(run.get("reason")) and _text(run.get("reason_code")))
    if not ok:
        raise ValueError(f"{clip_id}: the {status} run {run_id} breaks the withholding rules")


def _reading(run: dict) -> dict:
    """The parts of a run that depend on the model: what was heard and how it was read."""
    return {
        "run_id": run["run_id"],
        "model": run["model"],
        "model_revision": run["model_revision"],
        "pipeline_revision": run["pipeline_revision"],
        "output_origin": "cached",
        "transcript_raw": run["transcript_raw"],
        "status": run["status"],
        "reason_code": run["reason_code"],
        "reason": run["reason"],
        "explanation": run["explanation"],
        "callsign": run["callsign"],
        "commands": run["commands"],
        "glossary": run["glossary"],
        "understanding": {field: run["understanding"][field] for field in sorted(UNDERSTANDING_FIELDS)},
    }


def _project(run: dict, entry: dict, row: dict, source: dict, comparison: dict | None = None) -> dict:
    """The public projection: an allowlist, so private run fields never reach the bundle."""
    reading = _reading(run)
    clip = {
        "clip_id": entry["clip_id"],
        "audio_url": f"audio/{entry['clip_id']}.wav",
        "audio_sha256": row["sha256"],
        "duration_s": row["duration_s"],
        "source_id": row["source_id"],
        "source_version": row["source_version"],
        "manifest_version": row["manifest_version"],
        "context": row["context"],
        "attribution": source["attribution"],
        "license_url": source["license_url"],
        "manifest_sha256": run["manifest_sha256"],
        "run_id": reading["run_id"],
        "model": reading["model"],
        "model_revision": reading["model_revision"],
        "pipeline_revision": reading["pipeline_revision"],
        "output_origin": "cached",
        "speaker_role": row["speaker_role"],
        "role_source": row["role_source"],
        **{key: reading[key] for key in ("transcript_raw", "status", "reason_code", "reason", "explanation",
                                         "callsign", "commands", "glossary", "understanding")},
        "airport_id": entry["airport_id"],
    }
    if comparison is not None:
        clip["comparison"] = _reading(comparison)
    return clip


def build_replay_catalog(data_root: Path, manifest: str, run_dir: Path, release_review: Path,
                         output_dir: Path) -> Path:
    """Verify every selected run, then write a new replay bundle at output_dir and return it."""
    root = data_root.resolve(strict=True)
    manifest_path = resolve_file(root, manifest)
    rows = {row["clip_id"]: row for row in
            load_manifest(manifest_path, root, allowed_splits={"development", "demo"})}
    manifest_sha256 = sha256_file(manifest_path)
    review = read_release_review(release_review)
    run_dir = run_dir.resolve(strict=True)
    output_dir = external_root(output_dir.parent) / output_dir.name
    if output_dir.exists():
        raise ValueError(f"{output_dir} already exists; write each export to a new folder")

    model = (review["model"], review["model_revision"])
    compare_model = (review["compare_model"], review["compare_model_revision"]) if "compare_model" in review else None
    clips, audio = [], {}

    def saved_run(clip_id: str, run_id: str) -> dict:
        run_path = run_dir / f"{run_id}.json"
        if not run_path.is_file():
            raise ValueError(f"{clip_id}: no saved run {run_id}; create it with ./scripts/dev demo")
        return json.loads(run_path.read_text(encoding="utf-8"))

    for entry in review["clips"]:
        clip_id = entry["clip_id"]
        row = rows.get(clip_id)
        if row is None:
            raise ValueError(f"{clip_id}: not in the development or demo manifest")
        run = saved_run(clip_id, entry["run_id"])
        _check_run(run, entry, row, manifest_sha256, model)
        comparison = None
        if compare_model is not None:
            comparison = saved_run(clip_id, entry[COMPARE_CLIP_FIELD])
            _check_run(comparison, entry, row, manifest_sha256, compare_model, entry[COMPARE_CLIP_FIELD])
        source = review["sources"].get(row["source_id"])
        if source is None:
            raise ValueError(f"{clip_id}: the release review has no attribution for {row['source_id']}")
        if review["audience"] == "public":
            if row["redistribution_status"] != "approved":
                raise ValueError(f"{clip_id}: redistribution is {row['redistribution_status']}, not approved")
            if entry["public_clearance"] is None:
                raise ValueError(f"{clip_id}: a public audience needs a documented public clearance")
        contents = resolve_file(root, row["audio_relpath"]).read_bytes()
        if hashlib.sha256(contents).hexdigest() != row["sha256"]:
            raise ValueError(f"{clip_id}: audio checksum changed")
        clips.append(_project(run, entry, row, source, comparison))
        audio[clip_id] = contents

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".replay-", dir=output_dir.parent))
    try:
        (staging / "data").mkdir()
        (staging / "audio").mkdir()
        for clip_id, contents in audio.items():
            (staging / "audio" / f"{clip_id}.wav").write_bytes(contents)
        catalog = {"schema_version": 1, "clips": clips}
        (staging / "data/clips.json").write_text(
            json.dumps(catalog, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        staging.rename(output_dir)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return output_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m atc_release.replay", description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--manifest", required=True, help="development or demo manifest, relative to the data root")
    parser.add_argument("--run-dir", type=Path, required=True, help="the saved recording-demo runs")
    parser.add_argument("--release-review", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True, help="a new folder for this export")
    args = parser.parse_args(argv)
    try:
        bundle = build_replay_catalog(args.data_root, args.manifest, args.run_dir, args.release_review,
                                      args.output_dir)
    except (ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    catalog = json.loads((bundle / "data/clips.json").read_text(encoding="utf-8"))
    print(json.dumps({
        "output_dir": str(bundle),
        "clips": len(catalog["clips"]),
        "statuses": dict(sorted(Counter(c["status"] for c in catalog["clips"]).items())),
        **({"comparison_statuses": dict(sorted(Counter(c["comparison"]["status"] for c in catalog["clips"]).items()))}
           if catalog["clips"] and "comparison" in catalog["clips"][0] else {}),
        "run_ids": {c["clip_id"]: c["run_id"] for c in catalog["clips"]},
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Build a versioned manifest from a source catalog: review, validate, split and write."""

import csv
import hashlib
import json
import shutil
import tempfile
from collections import Counter
from pathlib import Path

from atc_contracts import SPLITS, external_root, safe_token, sha256_file, validate_records, write_jsonl

from .audio import check_wav
from .review import check_review
from .splits import assign_splits

CATALOG_FIELDS = {
    "source_id", "source_version", "source_item_id", "session_id", "audio_relpath",
    "language", "context", "speaker_role", "staged", "script_family", "transcript",
}
LAYOUT = (
    "00_governance/source_terms", "00_governance/permissions",
    "01_source_downloads", "02_working/clips", "03_annotations", "04_splits",
    "05_model_cache", "06_pipeline_runs", "07_demo_release", "99_quarantine",
)


def initialize(root: Path) -> None:
    for name in LAYOUT:
        (external_root(root) / name).mkdir(parents=True, exist_ok=True)


def prepare(root: Path, catalog: Path, version: str, seed: str = "atc-v1",
            demo_sessions: set[str] | None = None) -> dict:
    root = external_root(root)
    safe_token(version)
    catalog = catalog.resolve()
    if not catalog.is_relative_to(root):
        raise ValueError("Keep the source catalog under ATC_DATA_ROOT")
    manifest_dest = root / "04_splits" / version
    references_dest = root / "03_annotations" / version
    if manifest_dest.exists() or references_dest.exists():
        raise ValueError("Version already exists; use a new manifest version")
    with catalog.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if set(reader.fieldnames or []) != CATALOG_FIELDS or len(reader.fieldnames) != len(CATALOG_FIELDS):
            raise ValueError("Catalog header differs from the documented CSV contract")
        rows = list(reader)
    if not rows:
        raise ValueError("Catalog is empty")
    records, references, families = [], [], []
    reviews: dict[tuple[str, str], tuple[dict, str]] = {}
    for row in rows:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("Catalog row has the wrong number of columns")
        source, revision = row["source_id"], row["source_version"]
        key = (source, revision)
        if key not in reviews:
            reviews[key] = check_review(root, source, revision)
        review, review_hash = reviews[key]
        if row["staged"] not in {"true", "false"}:
            raise ValueError("Catalog staged value must be true or false")
        staged = row["staged"] == "true"
        if staged and not row["script_family"].strip():
            raise ValueError("Staged clips need a script_family for split grouping")
        digest, duration, rate, channels = check_wav(root, row["audio_relpath"])
        identity = json.dumps([source, revision, row["source_item_id"]])
        clip = "clip_" + hashlib.sha256(identity.encode()).hexdigest()[:24]
        records.append({
            **{field: row[field] for field in (
                "source_id", "source_version", "source_item_id", "session_id",
                "audio_relpath", "language", "context", "speaker_role")},
            "clip_id": clip, "group_id": "pending", "sha256": digest,
            "duration_s": duration, "sample_rate_hz": rate, "channels": channels,
            "role_source": "unknown" if row["speaker_role"] == "unknown" else "curated",
            "split": "development", "permission_status": "approved",
            "redistribution_status": review["redistribution"],
            "external_processing_status": review["external_processing"],
            "staged": staged, "manifest_version": version,
            "source_review_sha256": review_hash,
        })
        families.append(row["script_family"])
        references.append({"clip_id": clip, "transcript_reference": row["transcript"] or None,
                           "annotation_status": "unreviewed", "manifest_version": version})
    assign_splits(records, families, seed, demo_sessions or set())
    validate_records(records)
    counts = dict(sorted(Counter(r["split"] for r in records).items()))
    summary = {
        "manifest_version": version, "seed": seed, "catalog_sha256": sha256_file(catalog),
        "input_count": len(records), "split_counts": counts,
        "group_count": len({r["group_id"] for r in records}),
        "source_reviews": {f"{k[0]}@{k[1]}": v[1] for k, v in reviews.items()},
        "split_policy": "session + exact-audio duplicates + staged script family",
        "warning": "Split counts are approximate. Freeze only after group coverage review.",
    }
    initialize(root)
    _write_version(root, version, records, references, summary)
    return summary


def _write_version(root: Path, version: str, records: list[dict], references: list[dict],
                   summary: dict) -> None:
    manifest_dest = root / "04_splits" / version
    references_dest = root / "03_annotations" / version
    # Validate everything before creating output; never replace an existing version.
    with tempfile.TemporaryDirectory(prefix=".intake-", dir=root) as temp:
        temp = Path(temp)
        inputs, gold = temp / "inputs", temp / "references"
        inputs.mkdir(mode=0o700)
        gold.mkdir(mode=0o700)
        for split in sorted(SPLITS):
            write_jsonl(inputs / f"{split}.jsonl", [r for r in records if r["split"] == split])
            write_jsonl(gold / f"{split}.jsonl", [ref for ref, r in zip(references, records) if r["split"] == split])
        (inputs / "intake.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        gold.rename(references_dest)
        try:
            inputs.rename(manifest_dest)
        except OSError:
            shutil.rmtree(references_dest)
            raise

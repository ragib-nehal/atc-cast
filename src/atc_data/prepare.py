"""Validate local WAV files and write versioned inputs and separate references."""

import csv
import hashlib
import json
import re
import shutil
import tempfile
import wave
from collections import Counter
from datetime import date
from pathlib import Path

from atc_input.manifest import PERMISSIONS, SPLITS, resolve_file, sha256_file, validate_records

REPO_ROOT = Path(__file__).resolve().parents[2]
CATALOG_FIELDS = {
    "source_id", "source_version", "source_item_id", "session_id", "audio_relpath",
    "language", "context", "speaker_role", "staged", "script_family", "transcript",
}
LAYOUT = (
    "00_governance/source_terms", "00_governance/permissions",
    "01_source_downloads", "02_working/clips", "03_annotations", "04_splits",
    "05_model_cache", "06_pipeline_runs", "07_demo_release", "99_quarantine",
)


def external_root(root: Path) -> Path:
    # REPO_ROOT is only this checkout when running from source or an editable
    # install; after `pip install .` it points into site-packages. Also refuse any
    # git working tree so an installed CLI cannot write data into a repository.
    root = root.expanduser().resolve()
    if root.is_relative_to(REPO_ROOT) or any((p / ".git").exists() for p in (root, *root.parents)):
        raise ValueError("Keep data and generated files outside the repository")
    return root


def initialize(root: Path) -> None:
    for name in LAYOUT:
        (external_root(root) / name).mkdir(parents=True, exist_ok=True)


def _token(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value) or value in {".", ".."}:
        raise ValueError(f"Invalid source or version identifier: {value}")
    return value


def _review(root: Path, source: str, revision: str) -> tuple[dict, str]:
    path = resolve_file(root, f"00_governance/permissions/{_token(source)}.json")
    review = json.loads(path.read_text(encoding="utf-8"))
    if review.get("source_id") != source or review.get("source_version") != revision:
        raise ValueError(f"{source}: review does not match the exact source revision")
    if review.get("local_research") != "approved":
        raise ValueError(f"{source}: local research permission is not approved")
    for field in ("redistribution", "external_processing", "team_sharing"):
        if review.get(field) not in PERMISSIONS:
            raise ValueError(f"{source}: missing permission finding for {field}")
    for field in ("reviewed_by", "attribution", "model_overlap"):
        if not isinstance(review.get(field), str) or not review[field].strip():
            raise ValueError(f"{source}: missing {field}")
    date.fromisoformat(review["reviewed_at"])
    evidence = resolve_file(root, review["evidence_relpath"])
    terms_root = (root / "00_governance/source_terms").resolve()
    if not evidence.is_relative_to(terms_root) or not evidence.stat().st_size:
        raise ValueError(f"{source}: retain nonempty evidence under source_terms")
    if sha256_file(evidence) != review.get("evidence_sha256"):
        raise ValueError(f"{source}: terms evidence checksum does not match")
    return review, sha256_file(path)


def _audio(root: Path, relative: str) -> tuple[str, float, int, int]:
    path = resolve_file(root, relative)
    with wave.open(str(path), "rb") as audio:
        if audio.getcomptype() != "NONE" or audio.getnchannels() != 1:
            raise ValueError(f"Expected uncompressed mono WAV: {relative}")
        rate, frames = audio.getframerate(), audio.getnframes()
        if rate <= 0 or frames <= 0:
            raise ValueError(f"Empty WAV: {relative}")
        expected = frames * audio.getnchannels() * audio.getsampwidth()
        remaining = frames
        actual = 0
        while remaining:
            chunk = audio.readframes(min(remaining, 65536))
            if not chunk:
                break
            actual += len(chunk)
            remaining -= len(chunk) // audio.getsampwidth()
        if actual != expected:
            raise ValueError(f"Truncated WAV: {relative}")
    return sha256_file(path), frames / rate, rate, 1


def _assign(records: list[dict], families: list[str], seed: str, demo_sessions: set[str]) -> None:
    # Connected components keep duplicate audio and shared script families together,
    # including when they link two otherwise separate recording sessions.
    parents = list(range(len(records)))

    def find(i: int) -> int:
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    seen: dict[tuple, int] = {}
    for i, record in enumerate(records):
        keys = [("session", record["source_id"], record["session_id"]), ("audio", record["sha256"])]
        if families[i]:
            keys.append(("script", families[i]))
        for key in keys:
            if key in seen:
                parents[find(i)] = find(seen[key])
            seen[key] = i
    groups: dict[int, list[dict]] = {}
    for i, record in enumerate(records):
        groups.setdefault(find(i), []).append(record)
    available = {f"{r['source_id']}:{r['session_id']}" for r in records}
    if not demo_sessions <= available:
        raise ValueError("Requested demo session is absent from the catalog")
    for members in groups.values():
        identity = json.dumps(sorted({(r["source_id"], r["session_id"]) for r in members}))
        group = hashlib.sha256(identity.encode()).hexdigest()
        draw = int(hashlib.sha256(f"{seed}:{group}".encode()).hexdigest(), 16) / 2**256
        split = "development" if draw < 0.5 else "validation" if draw < 2/3 else "test"
        if any(f"{r['source_id']}:{r['session_id']}" in demo_sessions for r in members):
            split = "demo"
        for record in members:
            record.update(group_id=group, split=split)


def _jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    path.chmod(0o600)


def prepare(root: Path, catalog: Path, version: str, seed: str = "atc-v1",
            demo_sessions: set[str] | None = None) -> dict:
    root = external_root(root)
    _token(version)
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
            reviews[key] = _review(root, source, revision)
        review, review_hash = reviews[key]
        if row["staged"] not in {"true", "false"}:
            raise ValueError("Catalog staged value must be true or false")
        staged = row["staged"] == "true"
        if staged and not row["script_family"].strip():
            raise ValueError("Staged clips need a script_family for split grouping")
        digest, duration, rate, channels = _audio(root, row["audio_relpath"])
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
    _assign(records, families, seed, demo_sessions or set())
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
    # Validate everything before creating output; never replace an existing version.
    with tempfile.TemporaryDirectory(prefix=".intake-", dir=root) as temp:
        temp = Path(temp)
        inputs, gold = temp / "inputs", temp / "references"
        inputs.mkdir(mode=0o700)
        gold.mkdir(mode=0o700)
        for split in sorted(SPLITS):
            _jsonl(inputs / f"{split}.jsonl", [r for r in records if r["split"] == split])
            _jsonl(gold / f"{split}.jsonl", [ref for ref, r in zip(references, records) if r["split"] == split])
        (inputs / "intake.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        gold.rename(references_dest)
        try:
            inputs.rename(manifest_dest)
        except OSError:
            shutil.rmtree(references_dest)
            raise
    return summary

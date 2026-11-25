"""Read the audio manifest without accepting reference fields."""

import hashlib
import json
import math
from pathlib import Path, PurePosixPath

FIELDS = {
    "clip_id", "source_id", "source_version", "source_item_id", "session_id",
    "group_id", "audio_relpath", "sha256", "duration_s", "sample_rate_hz",
    "channels", "language", "context", "speaker_role", "role_source", "split",
    "permission_status", "redistribution_status", "external_processing_status",
    "staged", "manifest_version", "source_review_sha256",
}
SPLITS = {"development", "validation", "test", "demo"}
ROLES = {"controller", "pilot", "mixed", "other", "unknown"}
PERMISSIONS = {"approved", "not_approved", "unknown"}


def resolve_file(root: Path, relpath: str) -> Path:
    """Reject absolute paths, traversal, and symlinks that leave the data root."""
    if not isinstance(relpath, str) or not relpath or "\\" in relpath:
        raise ValueError("Use a nonempty relative path with forward slashes")
    relative = PurePosixPath(relpath)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"Path must stay inside the data root: {relpath}")
    root = root.resolve()
    path = (root / relpath).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Not a file inside the data root: {relpath}")
    return path


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _hash(value: object) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


def validate_records(records: list[dict], root: Path | None = None) -> None:
    """Check the whole collection; checking each split alone misses leakage."""
    ids = set()
    groups: dict[tuple, str] = {}
    for record in records:
        if not isinstance(record, dict) or set(record) != FIELDS:
            raise ValueError("Manifest fields differ from the inference contract")
        clip = record["clip_id"]
        if not isinstance(clip, str) or not clip or clip in ids:
            raise ValueError(f"Missing or duplicate clip ID: {clip}")
        ids.add(clip)
        for field in FIELDS - {"duration_s", "sample_rate_hz", "channels", "staged"}:
            if not isinstance(record[field], str) or not record[field].strip():
                raise ValueError(f"{clip}: missing {field}")
        if record["split"] not in SPLITS or record["speaker_role"] not in ROLES:
            raise ValueError(f"{clip}: invalid split or speaker role")
        if record["role_source"] not in {"curated", "unknown"}:
            raise ValueError(f"{clip}: role_source must disclose curated metadata")
        if record["speaker_role"] != "unknown" and record["role_source"] != "curated":
            raise ValueError(f"{clip}: known role needs a curated source")
        if record["permission_status"] != "approved":
            raise ValueError(f"{clip}: local research permission is not approved")
        for field in ("redistribution_status", "external_processing_status"):
            if record[field] not in PERMISSIONS:
                raise ValueError(f"{clip}: invalid {field}")
        if type(record["staged"]) is not bool:
            raise ValueError(f"{clip}: staged must be a boolean")
        duration = record["duration_s"]
        if type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0:
            raise ValueError(f"{clip}: invalid duration")
        for field in ("sample_rate_hz", "channels"):
            if type(record[field]) is not int or record[field] <= 0:
                raise ValueError(f"{clip}: invalid {field}")
        if record["channels"] != 1:
            raise ValueError(f"{clip}: inference inputs must be mono")
        if not _hash(record["sha256"]) or not _hash(record["source_review_sha256"]):
            raise ValueError(f"{clip}: invalid SHA-256")
        for key in (
            ("session", record["source_id"], record["session_id"]),
            ("audio", record["sha256"]),
            ("group", record["group_id"]),
        ):
            if key in groups and groups[key] != record["split"]:
                raise ValueError(f"{clip}: related audio crosses splits")
            groups[key] = record["split"]
        if root is not None:
            path = resolve_file(root, record["audio_relpath"])
            if sha256_file(path) != record["sha256"]:
                raise ValueError(f"{clip}: audio checksum changed")


def load_manifest(path: Path, root: Path, *, allowed_splits: set[str]) -> list[dict]:
    """Require the caller to choose its split; development cannot opt in to test by accident."""
    if not allowed_splits or not allowed_splits <= SPLITS:
        raise ValueError("Choose explicit allowed splits")
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if any(isinstance(record, dict) and isinstance(record.get("split"), str)
           and record["split"] in SPLITS - allowed_splits for record in records):
        raise ValueError("Manifest contains a split the caller did not request")
    validate_records(records, root)
    return records

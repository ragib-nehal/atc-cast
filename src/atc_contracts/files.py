"""Path, checksum and record-writing helpers shared by every package."""

import hashlib
import json
import re
from pathlib import Path, PurePosixPath

# This checkout when running from source or an editable install. After
# `pip install .` it points into site-packages.
REPO_ROOT = Path(__file__).resolve().parents[2]


def external_root(root: Path) -> Path:
    """Resolve the data root and refuse anything inside a git working tree.

    The REPO_ROOT check alone misses installed copies, so any `.git` above the
    root also counts. Data and generated files must stay out of repositories.
    """
    root = root.expanduser().resolve()
    if root.is_relative_to(REPO_ROOT) or any((p / ".git").exists() for p in (root, *root.parents)):
        raise ValueError("Keep data and generated files outside the repository")
    return root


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
    """Return the hex SHA-256 of a file's bytes."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_token(value: str) -> str:
    """Return a source or version identifier that is safe to use as one path segment."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value) or value in {".", ".."}:
        raise ValueError(f"Invalid source or version identifier: {value}")
    return value


def write_jsonl(path: Path, rows: list[dict]) -> None:
    """Write rows to a new owner-only JSON Lines file; refuse to overwrite."""
    with path.open("x", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    path.chmod(0o600)

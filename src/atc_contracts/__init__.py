"""Contracts shared by data preparation, inference and training.

This package holds the audio-manifest schema, safe path resolution and
checksums. It never imports data preparation and never reads reference or gold
fields, so the inference path can depend on it.
"""

from .files import REPO_ROOT, external_root, resolve_file, safe_token, sha256_file, write_jsonl
from .manifest import FIELDS, PERMISSIONS, ROLES, SPLITS, load_manifest, validate_records

__all__ = [
    "FIELDS", "PERMISSIONS", "REPO_ROOT", "ROLES", "SPLITS", "external_root", "load_manifest",
    "resolve_file", "safe_token", "sha256_file", "validate_records", "write_jsonl",
]

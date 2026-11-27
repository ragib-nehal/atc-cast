"""Compatibility re-exports; import from atc_contracts instead.

Kept for one step of the repo audit (issue #18) and removed in a later step.
"""

from atc_contracts.files import resolve_file, sha256_file
from atc_contracts.manifest import FIELDS, PERMISSIONS, ROLES, SPLITS, load_manifest, validate_records

__all__ = ["FIELDS", "PERMISSIONS", "ROLES", "SPLITS", "load_manifest", "resolve_file",
           "sha256_file", "validate_records"]

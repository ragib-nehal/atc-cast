"""Inference inputs. This package does not read transcripts or gold labels."""

from atc_contracts import load_manifest, resolve_file, validate_records

__all__ = ["load_manifest", "resolve_file", "validate_records"]

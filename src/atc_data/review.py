"""Check a source's permission review before any of its audio is used."""

import json
from datetime import date
from pathlib import Path

from atc_contracts import PERMISSIONS, resolve_file, safe_token, sha256_file

# Matches data/schemas/source_review.schema.json, which allows no other fields.
REVIEW_FIELDS = {
    "source_id", "source_version", "reviewed_by", "reviewed_at", "attribution", "model_overlap",
    "evidence_relpath", "evidence_sha256", "local_research", "team_sharing", "redistribution",
    "external_processing",
}

def check_review(root: Path, source: str, revision: str) -> tuple[dict, str]:
    """Return the review for this exact source revision and the review file's SHA-256."""
    path = resolve_file(root, f"00_governance/permissions/{safe_token(source)}.json")
    review = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(review, dict) or set(review) != REVIEW_FIELDS:
        raise ValueError(f"{source}: review fields differ from the source review contract")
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

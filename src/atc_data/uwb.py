"""Convert a local UWB-ATCC JSONL export to the shared catalog format."""

import csv
import json
import re
from pathlib import Path

from atc_contracts import external_root, resolve_file

from .prepare import CATALOG_FIELDS

IDENTIFIER = re.compile(r"uwb-atcc_(.+)_(\d+)_(\d+)_(PIAT|PI|AT)")
ROLES = {"PI": "pilot", "AT": "controller", "PIAT": "mixed"}


def catalog_uwb(root: Path, export: Path, output: Path, revision: str) -> int:
    root = external_root(root)
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Use the exact 40-character Hugging Face dataset commit SHA")
    if not export.resolve().is_relative_to(root) or not output.resolve().is_relative_to(root):
        raise ValueError("Keep source exports and catalogs under ATC_DATA_ROOT")
    rows = []
    for line in export.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        match = IDENTIFIER.fullmatch(item["id"])
        if not match:
            raise ValueError(f"Cannot recover original UWB recording from ID: {item['id']}")
        audio = item["audio"]
        relative = audio["path"] if isinstance(audio, dict) else audio
        resolve_file(root, relative)
        if not isinstance(item["text"], str):
            raise ValueError("UWB transcript must be text")
        rows.append({
            "source_id": "uwb_atcc", "source_version": revision,
            "source_item_id": item["id"], "session_id": match[1],
            "audio_relpath": relative, "language": "en",
            "context": "Czech airspace; UWB-ATCC", "speaker_role": ROLES[match[4]],
            "staged": "false", "script_family": "", "transcript": item["text"],
        })
    if not rows:
        raise ValueError("UWB export is empty")
    with output.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=sorted(CATALOG_FIELDS))
        writer.writeheader()
        writer.writerows(rows)
    output.chmod(0o600)
    return len(rows)

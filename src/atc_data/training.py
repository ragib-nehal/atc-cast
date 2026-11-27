"""Build supervised ASR pairs and a reference-free development clip list."""

import hashlib
import json
import tempfile
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from atc_contracts import external_root, load_manifest, resolve_file, safe_token, validate_records, write_jsonl

EXPORT_SPLITS = {"development": "train", "validation": "validation"}


def _references(path: Path, version: str) -> dict:
    references = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            clip = row["clip_id"]
            if row["manifest_version"] != version or clip in references:
                raise ValueError(f"Wrong reference version or duplicate clip ID: {clip}")
            references[clip] = row["transcript_reference"]
    return references


def _clean_pairs(records: list[dict], references: dict) -> tuple[list[dict], list[dict]]:
    if {row["clip_id"] for row in records} != references.keys():
        raise ValueError("References do not match the audio manifest")
    by_audio = defaultdict(list)
    for row in records:
        raw = references[row["clip_id"]]
        if raw is not None and not isinstance(raw, str):
            raise ValueError(f"Invalid reference text: {row['clip_id']}")
        text = " ".join(unicodedata.normalize("NFC", raw or "").split())
        by_audio[row["sha256"]].append((row, text))
    pairs, exclusions = [], []
    for group in by_audio.values():
        eligible_text = {text for _, text in group if any(c.isalnum() for c in text)}
        chosen = False
        for row, text in sorted(group, key=lambda entry: entry[0]["clip_id"]):
            reason = None
            if len(eligible_text) > 1:
                reason = "conflicting_transcripts_for_same_audio"
            elif text not in eligible_text:
                reason = "missing_transcript"
            elif chosen:
                reason = "duplicate_audio"
            if reason:
                exclusions.append({"clip_id": row["clip_id"], "reason": reason})
                continue
            chosen = True
            pairs.append({
                "clip_id": row["clip_id"], "audio": row["audio_relpath"], "text": text,
                "audio_sha256": row["sha256"], "sample_rate_hz": row["sample_rate_hz"],
                "duration_s": row["duration_s"], "group_id": row["group_id"],
                "manifest_version": row["manifest_version"], "speaker_role": row["speaker_role"],
            })
    return sorted(pairs, key=lambda row: row["clip_id"]), exclusions


def _pilot(records: list[dict], eligible_ids: set[str]) -> list[dict]:
    candidates = [row for row in records if row["speaker_role"] == "controller"
                  and row["clip_id"] in eligible_ids]
    candidates.sort(key=lambda row: hashlib.sha256(row["clip_id"].encode()).hexdigest())
    groups = set()
    sample = []
    for row in candidates:
        if row["group_id"] in groups:
            continue
        groups.add(row["group_id"])
        sample.append(row)
        if len(sample) == 30:
            break
    return sample


def export_training(root: Path, version: str) -> dict:
    root = external_root(root)
    safe_token(version)
    destination = root / "02_working" / "exports" / version
    if not destination.resolve().is_relative_to(root):
        raise ValueError("Keep the training export inside ATC_DATA_ROOT")
    if destination.exists():
        raise ValueError("Training export already exists; keep it or use a new version")

    manifests = {}
    for split in EXPORT_SPLITS:
        manifest = resolve_file(root, f"04_splits/{version}/{split}.jsonl")
        manifests[split] = load_manifest(manifest, root, allowed_splits={split})
        if any(row["manifest_version"] != version for row in manifests[split]):
            raise ValueError(f"Wrong manifest version in the {split} split")
    validate_records(manifests["development"] + manifests["validation"])

    summary = {"manifest_version": version, "splits": {}}
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".training-", dir=destination.parent) as temp:
        stage = Path(temp) / "export"
        stage.mkdir(mode=0o700)
        for subdir in ("asr", "app", "annotation"):
            (stage / subdir).mkdir(mode=0o700)
        for split, name in EXPORT_SPLITS.items():
            path = resolve_file(root, f"03_annotations/{version}/{split}.jsonl")
            refs = _references(path, version)
            pairs, exclusions = _clean_pairs(manifests[split], refs)
            if not pairs:
                raise ValueError(f"No supervised pairs after cleaning the {split} split")
            write_jsonl(stage / "asr" / f"{name}.jsonl", pairs)
            write_jsonl(stage / "asr" / f"{name}-excluded.jsonl", exclusions)
            summary["splits"][split] = {
                "input": len(manifests[split]), "pairs": len(pairs),
                "groups": len({row["group_id"] for row in pairs}),
                "hours": round(sum(row["duration_s"] for row in pairs) / 3600, 3),
                "excluded_by_reason": dict(sorted(Counter(row["reason"] for row in exclusions).items())),
            }
            if split == "development":
                sample = _pilot(manifests[split], {row["clip_id"] for row in pairs})
                write_jsonl(stage / "app" / "development.jsonl", sample)
                write_jsonl(stage / "annotation" / "pilot.jsonl", [
                    {"clip_id": row["clip_id"], "manifest_version": version,
                     "transcript_reference": refs[row["clip_id"]], "annotation_status": "unreviewed"}
                    for row in sample
                ])
                summary["app_pilot_clips"] = len(sample)
        (stage / "export.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        stage.rename(destination)
    return summary

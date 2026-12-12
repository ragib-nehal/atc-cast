"""Process recorded clips for the demo: transcribe, explain and save results."""

import hashlib
import json
import math
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Callable

from atc_contracts import load_manifest, resolve_file, sha256_file

from .explain import explain
from .understand import combine, direction, understand
from .local_asr import DECODING, DEMO_MODEL, DEMO_REVISION

UI_FIELDS = ("clip_id", "duration_s", "sample_rate_hz", "context", "speaker_role",
             "role_source", "source_id", "source_version", "manifest_version")


def _valid_json(value):
    if isinstance(value, dict):
        return {key: _valid_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_valid_json(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


class RecordingDemo:
    """Run the demo pipeline on manifest clips; independent of any web server."""

    def __init__(self, root: Path, manifest: str, recognize: Callable[[Path], dict],
                 clip_ids: list[str] | None = None, alternates: dict[str, Callable[[Path], dict]] | None = None,
                 run_dir: Path | None = None, remember: bool = False):
        self.root = root.resolve(strict=True)
        path = resolve_file(self.root, manifest)
        records = load_manifest(path, self.root, allowed_splits={"development", "demo"})
        all_clips = {row["clip_id"]: row for row in records}
        if clip_ids and any(clip_id not in all_clips for clip_id in clip_ids):
            raise ValueError("A requested clip is missing from the manifest")
        self.clips = {clip_id: all_clips[clip_id] for clip_id in (clip_ids or list(all_clips))}
        if not self.clips:
            raise ValueError("The manifest contains no playable clips")
        self.manifest_sha256 = sha256_file(path)
        self.recognize = recognize
        # Extra loaded recognizers the listener may compare against, keyed by registry name.
        self.alternates = dict(alternates or {})
        self.inference_lock = threading.Lock()
        if run_dir is None:
            self.run_dir = self.root / "06_pipeline_runs" / "recording-demo"
            if not self.run_dir.resolve().is_relative_to(self.root):
                raise ValueError("Run output must stay inside the data root")
        else:
            # The hosted server keeps its data root read-only and writes run records elsewhere.
            self.run_dir = run_dir
        # With remember=True (the hosted server), a clip already processed by a model is answered
        # from memory instead of being transcribed again. The saved run record is the original.
        self.remember = remember
        self.remembered: dict[tuple[str, str | None], dict] = {}

    def warm_up(self) -> None:
        """Transcribe the first clip once without saving, so the first visible request is fast."""
        row = next(iter(self.clips.values()))
        with self.inference_lock:
            for recognize in (self.recognize, *self.alternates.values()):
                recognize(resolve_file(self.root, row["audio_relpath"]))

    def recognizer(self, name: str | None) -> Callable[[Path], dict]:
        if name is None or name == getattr(self.recognize, "name", None):
            return self.recognize
        if name not in self.alternates:
            raise KeyError(name)
        return self.alternates[name]

    def model_info(self) -> dict:
        def describe(recognize):
            return {"name": getattr(recognize, "name", None), "model": getattr(recognize, "model", DEMO_MODEL),
                    "revision": getattr(recognize, "revision", DEMO_REVISION),
                    "label": getattr(recognize, "label", None)}
        return {**describe(self.recognize), "alternates": [describe(r) for r in self.alternates.values()]}

    def external_processing_approved(self, clip_id: str) -> bool:
        """True when this clip's source allows sending its text to an outside service.

        The manifest records the status at intake. A later source review can approve it;
        that review counts only for the same source revision and with intact evidence.
        """
        row = self.clips[clip_id]
        if row.get("external_processing_status") == "approved":
            return True
        try:
            path = resolve_file(self.root, f"00_governance/permissions/{row['source_id']}.json")
            review = json.loads(path.read_text(encoding="utf-8"))
            evidence = resolve_file(self.root, review["evidence_relpath"])
        except (OSError, ValueError, KeyError, TypeError):
            return False
        return (review.get("source_id") == row["source_id"] and review.get("source_version") == row["source_version"]
                and review.get("external_processing") == "approved"
                and evidence.is_relative_to(self.root / "00_governance" / "source_terms")
                and sha256_file(evidence) == review.get("evidence_sha256"))

    def list_clips(self) -> list[dict]:
        return [{key: row[key] for key in UI_FIELDS} for row in self.clips.values()]

    def audio(self, clip_id: str) -> bytes:
        row = self.clips[clip_id]
        path = resolve_file(self.root, row["audio_relpath"])
        contents = path.read_bytes()
        if hashlib.sha256(contents).hexdigest() != row["sha256"]:
            raise ValueError("Audio checksum changed")
        return contents

    def process(self, clip_id: str, model: str | None = None) -> dict:
        """Transcribe and explain one clip, save the run record and return the result."""
        row = self.clips[clip_id]
        recognize = self.recognizer(model)
        key = (clip_id, getattr(recognize, "name", None))
        if self.remember and key in self.remembered:
            return {**self.remembered[key], "output_origin": "cached"}
        raw, asr_seconds = self._transcribe(row, recognize)
        started = perf_counter()
        analysis = explain(raw["text"], row["speaker_role"], raw.get("segments", []))
        analysis = combine(analysis, understand(raw["text"], row["speaker_role"]), row["speaker_role"])
        analysis["direction"] = {**direction(analysis["understanding"]), "speaker": row["speaker_role"],
                                 "rule": "curated_dataset_label"}
        result = {
            "pipeline_revision": "recording-demo-v1",
            "run_id": uuid.uuid4().hex,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "output_origin": "fresh",
            "clip": {key: row[key] for key in (*UI_FIELDS, "source_item_id", "session_id", "split", "source_review_sha256")},
            "audio_sha256": row["sha256"],
            "manifest_sha256": self.manifest_sha256,
            "transcript_raw": raw["text"],
            "model": getattr(recognize, "model", DEMO_MODEL),
            "model_revision": getattr(recognize, "revision", DEMO_REVISION),
            "decoding": DECODING,
            "timings_s": {"transcription": asr_seconds, "explanation": round(perf_counter() - started, 3)},
            **analysis,
        }
        self._save(result, raw)
        if self.remember:
            self.remembered[key] = result
        return result

    def remembered_result(self, clip_id: str, model: str | None = None) -> bool:
        """True when process(clip_id, model) would answer from memory."""
        try:
            recognize = self.recognizer(model)
        except KeyError:
            return False
        return self.remember and (clip_id, getattr(recognize, "name", None)) in self.remembered

    def prepare_all(self, log: Callable[[str], None] = print) -> None:
        """Process every clip once with the default model, so visitors get answers without waiting."""
        for clip_id in self.clips:
            try:
                self.process(clip_id)
            except (OSError, RuntimeError, ValueError) as error:
                log(f"Recording {clip_id} could not be prepared: {error}")
        log(f"Prepared {len(self.clips)} recordings")

    def _transcribe(self, row: dict, recognize: Callable[[Path], dict]) -> tuple[dict, float]:
        with self.inference_lock:
            path = resolve_file(self.root, row["audio_relpath"])
            if sha256_file(path) != row["sha256"]:
                raise ValueError("Audio checksum changed")
            started = perf_counter()
            raw = recognize(path)
            asr_seconds = round(perf_counter() - started, 3)
            if sha256_file(path) != row["sha256"]:
                raise ValueError("Audio changed during transcription")
        return raw, asr_seconds

    def _save(self, result: dict, raw: dict) -> None:
        """Write the result with the raw ASR output; never replace an existing record."""
        self.run_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".recording-", dir=self.run_dir) as tmp:
            staged = Path(tmp) / "result.json"
            staged.write_text(json.dumps({**result, "raw_asr": _valid_json(raw)}, ensure_ascii=False,
                                         allow_nan=False, indent=2) + "\n", encoding="utf-8")
            staged.chmod(0o600)
            staged.rename(self.run_dir / f"{result['run_id']}.json")

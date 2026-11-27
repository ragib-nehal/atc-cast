"""Run the ten-clip development pilot with a verified local Whisper model."""

import argparse
import hashlib
import json
import os
import platform
import re
import tempfile
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Callable

from atc_contracts import load_manifest, resolve_file, sha256_file


MODEL = "mlx-community/whisper-tiny.en-mlx"
REVISION = "5f4dafbb28e62a53c1b10426ff7eed36ca733bf7"
FILES = {
    "config.json": "452e616242261333a661bc86db762b3720d6cc7e2eccd3d8e19a631871c26dd9",
    "weights.npz": "4627203f0807d6496dda0d200e893b04ff24c98e73aa51c485c06203a0330b17",
}
DEMO_MODEL = "mlx-community/whisper-large-v3-turbo-4bit"
DEMO_REVISION = "0f058d38170d183f9fdee07908f5b515d91793a8"
DEMO_FILES = {
    "config.json": "538e24557b8f9bc504700add5e7bbe32087c2353001ff563e64772ad4398671a",
    "weights.safetensors": "e2d6146b49644c13ed7467060d3c43c402bbdfca1f01f1c21f6fbeda23b6567e",
}
DECODING = {
    "language": "en", "task": "transcribe", "temperature": 0.0,
    "condition_on_previous_text": False, "fp16": True,
}


def _digest(values) -> str:
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def load_local_recognizer(model_dir: Path, checksums: dict[str, str]) -> Callable[[Path], dict]:
    model_dir = model_dir.resolve(strict=True)
    for name, checksum in checksums.items():
        if sha256_file(model_dir / name) != checksum:
            raise ValueError(f"Local model checksum changed: {name}")
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        import mlx_whisper
    except ImportError as error:
        raise ValueError("Install the [local-asr] extra on Apple Silicon") from error

    def recognize(audio: Path) -> dict:
        return mlx_whisper.transcribe(str(audio), path_or_hf_repo=str(model_dir), **DECODING)

    return recognize


def run_pilot(root: Path, manifest: str, model_dir: Path, run_id: str) -> dict:
    root = root.resolve(strict=True)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", run_id):
        raise ValueError("Use a simple run ID with letters, numbers, dots, underscores or hyphens")
    destination = root / "06_pipeline_runs" / run_id
    if not destination.resolve().is_relative_to(root) or destination.exists():
        raise ValueError("Choose a fresh run ID inside the data root")
    manifest_path = resolve_file(root, manifest)
    clips = load_manifest(manifest_path, root, allowed_splits={"development"})[:10]
    versions = {row["manifest_version"] for row in clips}
    if len(clips) != 10 or len(versions) != 1:
        raise ValueError("The pilot needs ten development clips from one manifest version")
    recognize = load_local_recognizer(model_dir, FILES)

    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    decoding_hash = _digest(DECODING)
    states = {"transcribed": 0, "empty": 0, "failed": 0}
    with tempfile.TemporaryDirectory(prefix=".asr-", dir=destination.parent) as temp:
        stage = Path(temp) / "pilot"
        stage.mkdir(mode=0o700)
        with (stage / "raw_asr.jsonl").open("x", encoding="utf-8") as stream:
            for clip in clips:
                audio = resolve_file(root, clip["audio_relpath"])
                row = {
                    "clip_id": clip["clip_id"], "audio_sha256": clip["sha256"],
                    "model": MODEL, "model_revision": REVISION, "decoding_config_sha256": decoding_hash,
                    "cache_key": _digest([clip["sha256"], MODEL, REVISION, decoding_hash]),
                }
                started = perf_counter()
                try:
                    output = recognize(audio)
                    row["status"] = "transcribed" if output["text"].strip() else "empty"
                    row["raw_output"] = output
                except (OSError, RuntimeError, ValueError) as error:
                    row.update(status="failed", error_type=type(error).__name__)
                row["seconds"] = round(perf_counter() - started, 3)
                states[row["status"]] += 1
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        summary = {
            "run_id": run_id, "manifest_version": versions.pop(), "manifest_sha256": sha256_file(manifest_path),
            "model": MODEL, "model_revision": REVISION, "decoding": DECODING,
            "mlx_whisper": version("mlx-whisper"), "mlx": version("mlx"),
            "system": platform.platform(), "clips": len(clips), "results": states,
        }
        (stage / "run.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        stage.rename(destination)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--manifest", required=True, help="Development manifest path relative to the data root")
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    try:
        summary = run_pilot(args.data_root, args.manifest, args.model_dir, args.run_id)
    except (OSError, ValueError) as error:
        parser.exit(2, f"ASR pilot failed: {error}\n")
    print(json.dumps(summary, indent=2))
    if summary["results"]["failed"]:
        parser.exit(1, "One or more ASR runs failed. See raw_asr.jsonl.\n")


if __name__ == "__main__":
    main()

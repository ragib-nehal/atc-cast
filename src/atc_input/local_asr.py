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
from concurrent.futures import ThreadPoolExecutor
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
# One thread owns every MLX call; see load_local_recognizer.
MLX_THREAD = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")

# Named app recognizers. Directories are relative to 05_model_cache in the data root.
# Each entry pins the files the app loads; checksums are verified before loading.
# "backend" is "mlx" (Apple Silicon, the default) or "ctranslate2" (faster-whisper, Linux/Windows,
# the hosted server). A CTranslate2 entry is added only after scripts/convert_ct2_whisper.py has
# produced the files and their receipt: never with placeholder checksums.
# Files every CTranslate2 conversion of whisper-large-v3-turbo shares (same config and tokenizer).
CT2_SHARED_FILES = {
    "config.json": "b0253ea6c0d3bea6b1e19e91a02acfd3b53f4467362efcb5a3e6b16c9b3a9b7e",
    "preprocessor_config.json": "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711",
    "tokenizer.json": "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd",
    "vocabulary.json": "c69260f2ab26d659b7c398f9a2b2b48ed0df16c3b47d7326782fd9cba71690c1",
}
RECOGNIZERS = {
    "base-4bit": {
        "label": "Whisper large-v3-turbo, 4-bit (untuned)",
        "model": DEMO_MODEL, "revision": DEMO_REVISION,
        "dir": f"whisper-large-v3-turbo-4bit/{DEMO_REVISION}", "files": DEMO_FILES,
    },
    "uwb-lora-fp16": {
        "label": "Whisper large-v3-turbo + UWB-ATCC LoRA, fp16",
        "model": "whisper-large-v3-turbo-uwb-v0.1-lora-mlx-fp16",
        # Adapter SHA-256 from docs/reports/whisper-turbo-uwb-v0.1.md, merged into the pinned base.
        "revision": "adapter-91a112fe9250c7af",
        "dir": "whisper-large-v3-turbo-uwb-v0.1-lora-mlx-fp16",
        "files": {
            "config.json": "b34fc29e4e11e0a25e812775dd67f4dd16fc2c8eb43d28ae25ff7d660ecb6379",
            "weights.safetensors": "084198c6da2885317d0d5b67abb9f406763db73db9204d2944480c0c39130ebb",
        },
    },
    # Quantized from uwb-lora-fp16 with scripts/quantize_mlx_whisper.py (group size 64).
    "uwb-lora-q8": {
        "label": "Whisper large-v3-turbo + UWB-ATCC LoRA, 8-bit",
        "model": "whisper-large-v3-turbo-uwb-v0.1-lora-mlx-q8",
        "revision": "adapter-91a112fe9250c7af-q8",
        "dir": "whisper-large-v3-turbo-uwb-v0.1-lora-mlx-q8",
        "files": {
            "config.json": "4f44fdfd29e82c8a7f9beefee061ecd5bff2bb78097539794c71626e3e757d65",
            "weights.safetensors": "66e44ee894702eaa2f76ccd7355fba6b76e6db893c997c577a0412c09463a8b0",
        },
    },
    "us-atc-v3-fp16": {
        # MIT-licensed LoRA by Thomas Eibner, trained on 1,216 human-transcribed US ATC clips
        # (KMSP terminal and satellite fields, own VHF receivers). Merged in MLX by
        # scripts/merge_lora_mlx.py onto mlx-community/whisper-large-v3-turbo@a4aaeec0.
        "label": "Whisper large-v3-turbo + US ATC LoRA v3 (Eibner, MIT)",
        "model": "whisper-large-v3-turbo-us-atc-v3-mlx-fp16",
        "revision": "adapter-d1ec48290647-base-a4aaeec0",
        "dir": "whisper-large-v3-turbo-us-atc-v3-mlx-fp16",
        "files": {
            "config.json": "b34fc29e4e11e0a25e812775dd67f4dd16fc2c8eb43d28ae25ff7d660ecb6379",
            "weights.safetensors": "0b2cc87d29a369b4cd3ab4b94994d3518bde23911cb364f1d6b5b910cc495e8e",
        },
    },
    "uwb-lora-q4": {
        "label": "Whisper large-v3-turbo + UWB-ATCC LoRA, 4-bit",
        "model": "whisper-large-v3-turbo-uwb-v0.1-lora-mlx-q4",
        "revision": "adapter-91a112fe9250c7af-q4",
        "dir": "whisper-large-v3-turbo-uwb-v0.1-lora-mlx-q4",
        "files": {
            "config.json": "e34eaed24a07f09194994877f02d2dae3aefe833c1b9efa1b2e8c950c31698b3",
            "weights.safetensors": "f5146559cfec487a41d491a5891ec3d0c0fd29cc2ab29a2287925e1a56f7a650",
        },
    },
    # CTranslate2 int8 conversions for the team's server, made by scripts/convert_ct2_whisper.py from
    # openai/whisper-large-v3-turbo@41f01f3f (receipt.json in each folder). Conversion and int8 change
    # the numbers: these are not the MLX models above, and need their own evaluation.
    "us-atc-v3-ct2-int8": {
        "label": "Whisper large-v3-turbo + US ATC LoRA v3 (Eibner, MIT), int8",
        "model": "whisper-large-v3-turbo-us-atc-v3-ct2-int8",
        "revision": "adapter-d1ec48290647-base-41f01f3f-int8",
        "dir": "whisper-large-v3-turbo-us-atc-v3-ct2-int8",
        "backend": "ctranslate2", "compute_type": "int8",
        "files": {**CT2_SHARED_FILES,
                  "model.bin": "bc1511aa3222970bb26af95775e6c079d0b62dfc366a0a90112ae5c3d4125555"},
    },
    "uwb-ct2-int8": {
        "label": "Whisper large-v3-turbo + UWB-ATCC LoRA, int8",
        "model": "whisper-large-v3-turbo-uwb-v0.1-ct2-int8",
        "revision": "adapter-91a112fe9250c7af-base-41f01f3f-int8",
        "dir": "whisper-large-v3-turbo-uwb-v0.1-ct2-int8",
        "backend": "ctranslate2", "compute_type": "int8",
        "files": {**CT2_SHARED_FILES,
                  "model.bin": "fb066cc9802fad9ca5d970630c9e1f118646bca5496c70ea04fcd821f6035f7f"},
    },
    "base-ct2-int8": {
        "label": "Whisper large-v3-turbo, int8 (untuned)",
        "model": "whisper-large-v3-turbo-ct2-int8",
        "revision": "base-41f01f3f-int8",
        "dir": "whisper-large-v3-turbo-ct2-int8",
        "backend": "ctranslate2", "compute_type": "int8",
        "files": {**CT2_SHARED_FILES,
                  "model.bin": "7482f978f9493b93b3d0bf68a148a1a62ca02547e8ee981358ff8ef2de8a9418"},
    },
}
DECODING = {
    "language": "en", "task": "transcribe", "temperature": 0.0,
    "condition_on_previous_text": False, "fp16": True,
}
# Live audio only: Whisper's standard fallback. A window whose text compresses too well
# (a loop such as "32 right, 32 right, ...") or has low confidence is decoded again at a
# higher temperature. Recordings keep greedy DECODING so frozen comparisons stay reproducible.
LIVE_DECODING = {**DECODING, "temperature": (0.0, 0.2, 0.4, 0.6), "compression_ratio_threshold": 2.4,
                 "logprob_threshold": -1.0, "no_speech_threshold": 0.6}


def _digest(values) -> str:
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


class Recognizer:
    """A verified local model. Calling it transcribes one audio file; it also names itself for records."""

    def __init__(self, name: str, model: str, revision: str, transcribe: Callable[[Path], dict], label: str = ""):
        self.name, self.model, self.revision, self.label = name, model, revision, label
        self._transcribe = transcribe

    def __call__(self, audio: Path, prompt: str | None = None, decoding: dict | None = None) -> dict:
        if decoding:
            return self._transcribe(audio, prompt, decoding)
        return self._transcribe(audio, prompt) if prompt else self._transcribe(audio)


def changed_files(directory: Path, checksums: dict[str, str]) -> list[str]:
    """Files missing from the folder or differing from their pinned checksums."""
    return [name for name, digest in checksums.items()
            if not (directory / name).is_file() or sha256_file(directory / name) != digest]


def override_problem(data_root: Path, name: str, model_dir: Path) -> str | None:
    """Why a --model-dir (ATC_DEMO_MODEL_DIR) override cannot serve this recognizer, or None if it can.

    The override replaces the registered folder, so one left over from another model fails every
    checksum. Say which setting to clear instead of only naming the file that differs.
    """
    entry = RECOGNIZERS[name]
    changed = changed_files(model_dir, entry["files"])
    if not changed:
        return None
    return (f"ATC_DEMO_MODEL_DIR is set to {model_dir}, which does not hold model {name} "
            f"({', '.join(changed)} missing or different). Leave ATC_DEMO_MODEL_DIR empty in .env "
            f"to use {data_root / '05_model_cache' / entry['dir']}.")


def load_named_recognizer(data_root: Path, name: str, model_dir: Path | None = None,
                          device: str = "cpu", compute_type: str | None = None, device_index: int = 0) -> Recognizer:
    """Load a registered recognizer from the data root's model cache after checking every file.

    device and compute_type apply to CTranslate2 models only: a GPU server runs the same files on
    "cuda", with the compute type its cards support (older cards offer only "float32").
    """
    if name not in RECOGNIZERS:
        raise ValueError(f"Unknown recognizer {name!r}; choose one of {', '.join(RECOGNIZERS)}")
    entry = RECOGNIZERS[name]
    if not entry.get("files"):
        raise ValueError(f"Recognizer {name!r} has no pinned files yet")
    if model_dir is not None and (problem := override_problem(data_root, name, model_dir)):
        raise ValueError(problem)
    directory = model_dir or data_root / "05_model_cache" / entry["dir"]
    backend = entry.get("backend", "mlx")
    if backend == "mlx":
        transcribe = load_local_recognizer(directory, entry["files"])
    elif backend == "ctranslate2":
        transcribe = load_ct2_recognizer(directory, entry["files"], compute_type or entry.get("compute_type", "int8"),
                                         device=device, device_index=device_index)
    else:
        raise ValueError(f"Recognizer {name!r} has an unknown backend {backend!r}")
    return Recognizer(name, entry["model"], entry["revision"], transcribe, entry["label"])


def verify_model_files(model_dir: Path, checksums: dict[str, str]) -> Path:
    model_dir = model_dir.resolve(strict=True)
    for name, checksum in checksums.items():
        if sha256_file(model_dir / name) != checksum:
            raise ValueError(f"Local model checksum changed: {name}")
    return model_dir


# mlx-whisper option names → faster-whisper's. "fp16" has no equivalent (compute_type is fixed at load).
CT2_KEYS = {"language": "language", "task": "task", "temperature": "temperature",
            "condition_on_previous_text": "condition_on_previous_text",
            "compression_ratio_threshold": "compression_ratio_threshold", "logprob_threshold": "log_prob_threshold",
            "no_speech_threshold": "no_speech_threshold", "sample_len": "max_new_tokens"}


def ct2_options(decoding: dict, prompt: str | None) -> dict:
    """faster-whisper arguments that decode like mlx-whisper does with the same options.

    mlx-whisper decodes greedily (one candidate, also when it falls back to a higher temperature),
    with timestamps and without VAD; faster-whisper's own defaults differ (beam 5, best of 5), so
    they are set explicitly.
    """
    unknown = set(decoding) - set(CT2_KEYS) - {"fp16"}
    if unknown:
        raise ValueError(f"No faster-whisper equivalent for {sorted(unknown)}")
    options = {CT2_KEYS[key]: value for key, value in decoding.items() if key in CT2_KEYS}
    if isinstance(options.get("temperature"), tuple):
        options["temperature"] = list(options["temperature"])
    return {**options, "initial_prompt": prompt, "beam_size": 1, "best_of": 1, "vad_filter": False,
            "without_timestamps": False, "word_timestamps": False}


def ct2_result(segments, info) -> dict:
    """The mlx-whisper result shape the pipeline reads (explain uses avg_logprob and no_speech_prob)."""
    rows = [{"id": s.id, "start": s.start, "end": s.end, "text": s.text, "avg_logprob": s.avg_logprob,
             "no_speech_prob": s.no_speech_prob, "compression_ratio": s.compression_ratio,
             "temperature": s.temperature, "tokens": list(s.tokens)} for s in segments]
    return {"text": "".join(row["text"] for row in rows), "segments": rows, "language": info.language}


def load_ct2_recognizer(model_dir: Path, checksums: dict[str, str], compute_type: str = "int8",
                        factory: Callable | None = None, device: str = "cpu",
                        device_index: int = 0) -> Callable[[Path], dict]:
    """A CTranslate2 Whisper model run by faster-whisper (on the CPU by default), after checking every file."""
    model_dir = verify_model_files(model_dir, checksums)
    os.environ["HF_HUB_OFFLINE"] = "1"
    if factory is None:
        try:
            from faster_whisper import WhisperModel as factory
        except ImportError as error:
            raise ValueError("Install the [server] extra for CTranslate2 models") from error
    options = {"device_index": device_index} if device != "cpu" else {}
    model = factory(str(model_dir), device=device, compute_type=compute_type, **options)

    def recognize(audio: Path, prompt: str | None = None, decoding: dict | None = None) -> dict:
        segments, info = model.transcribe(str(audio), **ct2_options(decoding or DECODING, prompt))
        return ct2_result(list(segments), info)

    return recognize


def load_local_recognizer(model_dir: Path, checksums: dict[str, str]) -> Callable[[Path], dict]:
    model_dir = verify_model_files(model_dir, checksums)
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        import mlx_whisper
    except ImportError as error:
        raise ValueError("Install the [local-asr] extra on Apple Silicon") from error

    import mlx.core as mx
    from mlx_whisper.load_models import load_model
    from mlx_whisper.transcribe import ModelHolder

    # MLX binds GPU streams to the thread that created them, so a model loaded on one
    # thread fails on another ("There is no Stream(gpu, N) in current thread"). Every
    # MLX call therefore runs on the one shared inference thread.
    # mlx-whisper 0.4.3 also keeps a single model in ModelHolder and reloads on every
    # switch, so each recognizer holds its own model and installs it before each call.
    loaded = MLX_THREAD.submit(load_model, str(model_dir),
                               dtype=mx.float16 if DECODING.get("fp16", True) else mx.float32).result()

    def run(audio: Path, prompt: str | None, decoding: dict | None) -> dict:
        ModelHolder.model, ModelHolder.model_path = loaded, str(model_dir)
        return mlx_whisper.transcribe(str(audio), path_or_hf_repo=str(model_dir), initial_prompt=prompt,
                                      **(decoding or DECODING))

    def recognize(audio: Path, prompt: str | None = None, decoding: dict | None = None) -> dict:
        return MLX_THREAD.submit(run, audio, prompt, decoding).result()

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

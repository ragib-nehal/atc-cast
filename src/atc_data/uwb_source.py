"""Fetch and unpack the pinned UWB-ATCC training shards without a dataset loader."""

import hashlib
import io
import json
import tempfile
import wave
from collections import Counter
from pathlib import Path
from urllib.request import urlopen

from atc_input.manifest import sha256_file

from .prepare import external_root
from .uwb import IDENTIFIER

REVISION = "1e8270beb8c1643c8735dddb7229fffb0e399f74"
SOURCE = "https://huggingface.co/datasets/Jzuluaga/uwb_atcc"
TRAIN_SHARDS = {
    "train-00000-of-00002-4a9602acfde9f517.parquet":
        "0dcb6fbecc22116d74c8e079e367a379225b517874f5de803373389a9b0aa2b3",
    "train-00001-of-00002-91082fb03180a296.parquet":
        "ca9535c5ccf2d8a318b4835a9dfece6e00026d69b664e5002b16e8e83d0f5829",
}


def _source_dir(root: Path) -> Path:
    return root / "01_source_downloads" / "uwb_atcc" / REVISION


def fetch_uwb(root: Path) -> dict:
    root = external_root(root)
    directory = _source_dir(root)
    if not directory.resolve().is_relative_to(root):
        raise ValueError("Keep UWB shards inside ATC_DATA_ROOT")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, expected in TRAIN_SHARDS.items():
        path = directory / name
        if path.exists():
            if sha256_file(path) != expected:
                raise ValueError(f"Existing source shard has the wrong SHA-256: {name}")
            continue
        url = f"{SOURCE}/resolve/{REVISION}/data/{name}?download=true"
        with tempfile.TemporaryDirectory(prefix=".download-", dir=directory) as temp:
            staged = Path(temp) / name
            checksum = hashlib.sha256()
            with urlopen(url, timeout=45) as response, staged.open("xb") as stream:
                while chunk := response.read(1024 * 1024):
                    checksum.update(chunk)
                    stream.write(chunk)
            if checksum.hexdigest() != expected:
                raise ValueError(f"Downloaded source shard has the wrong SHA-256: {name}")
            staged.chmod(0o600)
            staged.replace(path)
    return {"revision": REVISION, "training_shards": TRAIN_SHARDS}


def _row_issue(item: dict, seen: set[str]) -> str | None:
    item_id = item["id"]
    if not isinstance(item_id, str) or not IDENTIFIER.fullmatch(item_id):
        return "invalid_recording_id"
    if item_id in seen:
        return "duplicate_recording_id"
    if not isinstance(item["text"], str) or not any(c.isalnum() for c in item["text"]):
        return "missing_transcript"
    audio = item["audio"]
    if not isinstance(audio, dict) or not isinstance(audio.get("bytes"), bytes):
        return "missing_audio"
    try:
        with wave.open(io.BytesIO(audio["bytes"]), "rb") as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 8000):
                return "unexpected_wav_format"
            frames = wav.getnframes()
            samples = wav.readframes(frames)
    except (EOFError, wave.Error):
        return "invalid_wav"
    if not frames or len(samples) != frames * 2:
        return "empty_or_truncated_audio"
    if samples == samples[:2] * frames:
        return "constant_audio"
    return None


def import_uwb(root: Path) -> dict:
    try:
        from pyarrow.parquet import ParquetFile
    except ImportError as error:
        raise ValueError("Install the [uwb] extra to import Parquet shards") from error

    root = external_root(root)
    source = _source_dir(root)
    destination = root / "02_working" / "uwb_atcc" / REVISION
    if not all(path.resolve().is_relative_to(root) for path in (source, destination)):
        raise ValueError("Keep UWB shards and their export inside ATC_DATA_ROOT")
    if destination.exists():
        raise ValueError("UWB export already exists; keep it or choose a fresh data root")
    for name, expected in TRAIN_SHARDS.items():
        if sha256_file(source / name) != expected:
            raise ValueError(f"Source shard has the wrong SHA-256: {name}")

    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    seen: set[str] = set()
    reasons: Counter[str] = Counter()
    with tempfile.TemporaryDirectory(prefix=".uwb-", dir=destination.parent) as temp:
        stage = Path(temp) / "export"
        (stage / "audio").mkdir(mode=0o700, parents=True)
        stage.chmod(0o700)
        with (stage / "clips.jsonl").open("x", encoding="utf-8") as accepted, \
                (stage / "excluded.jsonl").open("x", encoding="utf-8") as excluded:
            for name in TRAIN_SHARDS:
                shard = ParquetFile(source / name)
                try:
                    for batch in shard.iter_batches(batch_size=128, columns=["id", "text", "audio"]):
                        for item in batch.to_pylist():
                            item_id = item["id"]
                            reason = _row_issue(item, seen)
                            if reason:
                                reasons[reason] += 1
                                excluded.write(json.dumps({"shard": name, "id": item_id,
                                                           "reason": reason}) + "\n")
                                continue
                            seen.add(item_id)
                            filename = hashlib.sha256(item_id.encode()).hexdigest() + ".wav"
                            (stage / "audio" / filename).write_bytes(item["audio"]["bytes"])
                            relative = (destination / "audio" / filename).relative_to(root).as_posix()
                            row = {"id": item_id, "audio": {"path": relative}, "text": item["text"]}
                            accepted.write(json.dumps(row, ensure_ascii=False) + "\n")
                finally:
                    shard.close()
        if not seen:
            raise ValueError("No usable UWB recordings found in the pinned training shards")
        summary = {
            "source": SOURCE, "revision": REVISION, "training_shards": TRAIN_SHARDS,
            "input_rows": len(seen) + sum(reasons.values()), "accepted": len(seen),
            "excluded_by_reason": dict(sorted(reasons.items())),
            "audio": "Original mono 8 kHz PCM16 WAV",
        }
        (stage / "import.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        stage.rename(destination)
    return summary

"""Read the frozen UWB training release and check its audio before training."""

import hashlib
import io
import json
import math
import re
import wave
from dataclasses import dataclass
from pathlib import Path

from atc_data.prepare import external_root
from atc_input.manifest import resolve_file

RELEASE = "uwb-v0.1"
DEFAULT_PAIRS_DIR = f"02_working/exports/{RELEASE}/asr"
SPLITS = {
    "train": (5593, "3f0e059b41b26325c4e57d53020da51dafb10f8fdd9c4ef212aa71a1e99cf266"),
    "validation": (1835, "b8ce217f67e80593d6c37091c4704f6a0222ab28970db08ddd5ac7e9dd26ca40"),
}
# The 30-clip review set and the three app examples share one clip.
RESERVED_CLIPS = {
    "clip_02d5aabf06aa7d17d9b17068",
    "clip_032ce2aeddfa41e04e67ca1c",
    "clip_10bf2bb4856beecdfd21c596",
    "clip_11185bb2aa87fc3f3405d80e",
    "clip_114dd25ef59fbca8366b35d9",
    "clip_1caf69e4632b4fb3368fce45",
    "clip_224395338ea89e7ebfdc3cf5",
    "clip_29103587224de67b0c871395",
    "clip_39be6db7b49db50b3402ae90",
    "clip_3d9b89d4622c156c35fdbc46",
    "clip_5c3725844dd2cfbf644ee2e4",
    "clip_6269f94e779f4b8735c79269",
    "clip_7119276e7f9005053d433769",
    "clip_766ba84fbd522d0dcb6c10ef",
    "clip_79e9013474a5c2cbecdd83f2",
    "clip_80b400c59ff01996b2beda5e",
    "clip_870cc9150d5872f33807651d",
    "clip_892bad3b9eaf602fb1598165",
    "clip_91b57634da687edecab1bdd1",
    "clip_995d08393022b98d172e43ff",
    "clip_a1053d903287454464af19f7",
    "clip_a92c1201f0027b5345684619",
    "clip_b12242e95ad0befb51c35392",
    "clip_c322e19af15f29332df698eb",
    "clip_c563bdfee586ea41b59f4cff",
    "clip_c5dcb087a029980b9d968a9e",
    "clip_c6fbedc26d0ba64773291f9f",
    "clip_c8d562e45a8b9657b6d6f273",
    "clip_d724589d5886793c5270bb1f",
    "clip_ea174e5ab0311d3967afd127",
    "clip_ee3be9c3d86d5c0cc402b0d3",
    "clip_efa21b1678df56d632fd2698",
}


@dataclass(frozen=True)
class Pair:
    clip_id: str
    group_id: str
    audio: Path
    sha256: str
    text: str
    sample_rate_hz: int
    duration_s: float


@dataclass
class Release:
    train: list[Pair]
    validation: list[Pair]
    report: dict


def read_pcm(pair: Pair) -> bytes:
    """Verify the same WAV bytes that will be passed to the feature extractor."""
    waveform = pair.audio.read_bytes()
    if hashlib.sha256(waveform).hexdigest() != pair.sha256:
        raise ValueError(f"Audio checksum changed: {pair.clip_id}")
    try:
        with wave.open(io.BytesIO(waveform), "rb") as audio:
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, pair.sample_rate_hz):
                raise ValueError(f"Unexpected WAV format: {pair.clip_id}")
            frames = audio.getnframes()
            pcm = audio.readframes(frames)
    except (EOFError, wave.Error) as error:
        raise ValueError(f"Invalid WAV: {pair.clip_id}") from error
    if not pcm or len(pcm) != frames * 2:
        raise ValueError(f"Empty or truncated audio: {pair.clip_id}")
    if not math.isclose(frames / pair.sample_rate_hz, pair.duration_s, abs_tol=1e-6):
        raise ValueError(f"Audio duration differs from the export: {pair.clip_id}")
    return pcm


def _paths(directory: Path, split: str) -> list[Path]:
    whole = directory / f"{split}.jsonl"
    shards = sorted(path for path in directory.iterdir()
                    if re.fullmatch(rf"{split}-[0-9]{{2}}\.jsonl", path.name))
    if whole.exists() and shards:
        raise ValueError(f"Use either {split}.jsonl or its numbered shards in the same directory")
    if whole.exists():
        return [whole]
    if shards and [path.name for path in shards] == [
        f"{split}-{n:02d}.jsonl" for n in range(1, len(shards) + 1)
    ]:
        return shards
    raise ValueError(f"Missing or incomplete {split} manifests")


def _load_split(root: Path, directory: Path, split: str) -> list[Pair]:
    expected_count, expected_checksum = SPLITS[split]
    digest = hashlib.sha256()
    blocks = []
    for entry in _paths(directory, split):
        path = resolve_file(root, entry.relative_to(root).as_posix())
        block = path.read_bytes()
        digest.update(block)
        blocks.append(block)
    if digest.hexdigest() != expected_checksum:
        raise ValueError(f"{split} manifests differ from the frozen {RELEASE} release. "
                         "Check that all archive parts were extracted or rebuild the original export.")
    pairs = []
    for line in b"".join(blocks).splitlines():
        row = json.loads(line)
        if (row["manifest_version"] != RELEASE or type(row["sample_rate_hz"]) is not int
                or row["sample_rate_hz"] != 8000 or not 0 < row["duration_s"] <= 30
                or not any(char.isalnum() for char in row["text"])):
            raise ValueError(f"Malformed {split} pair {row['clip_id']}")
        pairs.append(Pair(
            clip_id=row["clip_id"], group_id=row["group_id"],
            audio=resolve_file(root, row["audio"]), sha256=row["audio_sha256"], text=row["text"],
            sample_rate_hz=row["sample_rate_hz"], duration_s=row["duration_s"],
        ))
    if len(pairs) != expected_count:
        raise ValueError(f"Incorrect number of {split} pairs: {len(pairs)}")
    return pairs


def _check_split_boundaries(train: list[Pair], validation: list[Pair]) -> None:
    for field in ("clip_id", "sha256"):
        a = {getattr(pair, field) for pair in train}
        b = {getattr(pair, field) for pair in validation}
        if len(a) != len(train) or len(b) != len(validation) or a & b:
            raise ValueError(f"Duplicate or overlapping {field} in training and validation")
    if {pair.group_id for pair in train} & {pair.group_id for pair in validation}:
        raise ValueError("A recording group crosses training and validation")


def verify_release(root: Path, pairs_dir: str = DEFAULT_PAIRS_DIR) -> Release:
    root = external_root(root)
    path = (root / pairs_dir).resolve(strict=True)
    if Path(pairs_dir).is_absolute() or not path.is_relative_to(root) or not path.is_dir():
        raise ValueError("Use a pair manifests directory relative to ATC_DATA_ROOT")
    train = _load_split(root, path, "train")
    validation = _load_split(root, path, "validation")
    _check_split_boundaries(train, validation)
    if not RESERVED_CLIPS <= {pair.clip_id for pair in train}:
        raise ValueError("The release is missing reserved app or annotation clips")
    reserved_groups = {pair.group_id for pair in train if pair.clip_id in RESERVED_CLIPS}
    for pair in (*train, *validation):
        read_pcm(pair)
    eligible = [pair for pair in train if pair.group_id not in reserved_groups]
    return Release(eligible, validation, {
        "manifest_version": RELEASE,
        "input_pairs": {"train": len(train), "validation": len(validation)},
        "manifest_sha256": {name: details[1] for name, details in SPLITS.items()},
        "reserved_development_pairs": len(train) - len(eligible),
        "reserved_recording_groups": len(reserved_groups),
        "trainable_pairs": len(eligible),
        "validation_pairs": len(validation),
        "training_audio_hours": round(sum(pair.duration_s for pair in eligible) / 3600, 3),
        "validation_audio_hours": round(sum(pair.duration_s for pair in validation) / 3600, 3),
    })

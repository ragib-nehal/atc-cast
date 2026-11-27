"""Validate local WAV files read during intake."""

import wave
from pathlib import Path

from atc_contracts import resolve_file, sha256_file


def check_wav(root: Path, relative: str) -> tuple[str, float, int, int]:
    """Return SHA-256, duration, sample rate and channel count for an uncompressed mono WAV."""
    path = resolve_file(root, relative)
    with wave.open(str(path), "rb") as audio:
        if audio.getcomptype() != "NONE" or audio.getnchannels() != 1:
            raise ValueError(f"Expected uncompressed mono WAV: {relative}")
        rate, frames = audio.getframerate(), audio.getnframes()
        if rate <= 0 or frames <= 0:
            raise ValueError(f"Empty WAV: {relative}")
        expected = frames * audio.getnchannels() * audio.getsampwidth()
        remaining = frames
        actual = 0
        while remaining:
            chunk = audio.readframes(min(remaining, 65536))
            if not chunk:
                break
            actual += len(chunk)
            remaining -= len(chunk) // audio.getsampwidth()
        if actual != expected:
            raise ValueError(f"Truncated WAV: {relative}")
    return sha256_file(path), frames / rate, rate, 1

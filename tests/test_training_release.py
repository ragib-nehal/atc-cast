import hashlib
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from atc_train import data


class TrainingReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.asr = self.root / "asr"
        self.asr.mkdir()
        self.rows = [self.row(i, group) for i, group in enumerate(("demo", "demo", "train", "validation"))]

    def row(self, index, group):
        path = self.root / f"{index}.wav"
        with wave.open(str(path), "wb") as audio:
            audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            audio.writeframes(bytes([index + 1, 0]) * 800)
        return {
            "clip_id": f"clip_{index}", "group_id": group, "text": "invented test text",
            "audio": path.name, "audio_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "manifest_version": data.RELEASE, "sample_rate_hz": 8000, "duration_s": 0.1,
        }

    def layout(self, sharded=False):
        def encode(rows):
            return b"".join((json.dumps(row) + "\n").encode() for row in rows)

        train = encode(self.rows[:3])
        validation = encode(self.rows[3:])
        if sharded:
            first, rest = train.split(b"\n", 1)
            (self.asr / "train-01.jsonl").write_bytes(first + b"\n")
            (self.asr / "train-02.jsonl").write_bytes(rest)
        else:
            (self.asr / "train.jsonl").write_bytes(train)
        (self.asr / "validation.jsonl").write_bytes(validation)
        (self.asr / "test.jsonl").write_text("The training workflow must never open this file.")
        return {
            "train": (3, hashlib.sha256(train).hexdigest()),
            "validation": (1, hashlib.sha256(validation).hexdigest()),
        }

    def test_excludes_whole_reserved_group_from_sharded_release(self):
        with patch.object(data, "SPLITS", self.layout(sharded=True)), patch.object(data, "RESERVED_CLIPS", {"clip_0"}):
            release = data.verify_release(self.root, "asr")
        self.assertEqual([pair.clip_id for pair in release.train], ["clip_2"])
        self.assertEqual([pair.clip_id for pair in release.validation], ["clip_3"])
        self.assertEqual(release.report["reserved_development_pairs"], 2)

    def test_manifest_checksum_rejects_incomplete_shards(self):
        with patch.object(data, "SPLITS", self.layout(sharded=True)):
            (self.asr / "train-02.jsonl").unlink()
            with self.assertRaisesRegex(ValueError, "differ from the frozen"):
                data.verify_release(self.root, "asr")

    def test_audio_checksum_rejects_changes(self):
        with patch.object(data, "SPLITS", self.layout()), patch.object(data, "RESERVED_CLIPS", {"clip_0"}):
            (self.root / self.rows[2]["audio"]).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Audio checksum changed"):
                data.verify_release(self.root, "asr")

    def test_recording_group_cannot_cross_splits(self):
        self.rows[3]["group_id"] = "train"
        with patch.object(data, "SPLITS", self.layout()), patch.object(data, "RESERVED_CLIPS", {"clip_0"}):
            with self.assertRaisesRegex(ValueError, "group crosses"):
                data.verify_release(self.root, "asr")


class ReleaseManifestTests(unittest.TestCase):
    def test_module_values_come_from_the_pinned_manifest(self):
        manifest = json.loads(data.RELEASE_MANIFEST.read_text())
        self.assertEqual(data.RELEASE, manifest["release"])
        self.assertEqual(data.DEFAULT_PAIRS_DIR, f"02_working/exports/{manifest['release']}/asr")
        self.assertEqual(data.SPLITS, {name: (split["pairs"], split["sha256"])
                                       for name, split in manifest["splits"].items()})
        self.assertEqual(data.RESERVED_CLIPS, frozenset(manifest["reserved_clips"]))
        self.assertEqual((data.SPLITS["train"][0], data.SPLITS["validation"][0], len(data.RESERVED_CLIPS)),
                         (5593, 1835, 32))

    def test_edited_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            manifest = json.loads(data.RELEASE_MANIFEST.read_text())
            manifest["reserved_clips"].pop()
            edited = Path(temp) / "uwb-v0.1.json"
            edited.write_text(json.dumps(manifest, indent=2) + "\n")
            with self.assertRaisesRegex(ValueError, "Release manifest changed"):
                data.load_release_manifest(edited)

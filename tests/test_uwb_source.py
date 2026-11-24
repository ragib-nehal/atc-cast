import hashlib
import importlib.util
import io
import json
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from atc_data import uwb_source


def wav_bytes(samples, rate=8000):
    stream = io.BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return stream.getvalue()


class UwbSourceTests(unittest.TestCase):
    def test_rejects_bad_or_constant_audio(self):
        row = {"id": "uwb-atcc_abc_0_10_AT", "text": "heading one eight zero"}
        for audio, reason in [
            (b"bad", "invalid_wav"),
            (wav_bytes([0, 0]), "constant_audio"),
            (wav_bytes([0, 1])[:-2], "empty_or_truncated_audio"),
            (wav_bytes([0, 1], 16000), "unexpected_wav_format"),
        ]:
            with self.subTest(reason=reason):
                self.assertEqual(uwb_source._row_issue({**row, "audio": {"bytes": audio}}, set()),
                                 reason)

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "requires the uwb extra")
    def test_import_checks_shards_preserves_bytes_and_reports_exclusions(self):
        from pyarrow import Table
        from pyarrow.parquet import write_table

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = uwb_source._source_dir(root)
            folder.mkdir(parents=True)
            shard = folder / "train-00000.parquet"
            source_id = "uwb-atcc_abc_0_10_AT"
            wav = wav_bytes([0, 100, -100])
            row = {"id": source_id, "text": " heading ONE EIGHT ZERO ",
                   "audio": {"bytes": wav, "path": "../../ignore-me.wav"}}
            write_table(Table.from_pylist([row, row, {**row, "id": "invalid"}]), shard)
            with patch.dict(uwb_source.TRAIN_SHARDS, {shard.name: "incorrect"}, clear=True):
                with self.assertRaisesRegex(ValueError, "wrong SHA-256"):
                    uwb_source.import_uwb(root)
            digest = hashlib.sha256(shard.read_bytes()).hexdigest()
            with patch.dict(uwb_source.TRAIN_SHARDS, {shard.name: digest}, clear=True):
                result = uwb_source.import_uwb(root)
                self.assertEqual(result["accepted"], 1)
                self.assertEqual(result["excluded_by_reason"],
                                 {"duplicate_recording_id": 1, "invalid_recording_id": 1})
                dest = root / "02_working" / "uwb_atcc" / uwb_source.REVISION
                item = json.loads((dest / "clips.jsonl").read_text())
                self.assertEqual(item["text"], row["text"])
                self.assertEqual((root / item["audio"]["path"]).read_bytes(), wav)
                with self.assertRaisesRegex(ValueError, "already exists"):
                    uwb_source.import_uwb(root)

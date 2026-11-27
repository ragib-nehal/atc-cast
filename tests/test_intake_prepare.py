"""Intake stages: source review, WAV checks, versioning and UWB conversion. Synthetic files only."""

import csv
import json
import unittest
import wave

from atc_data.training import _clean_pairs
from atc_data.uwb import catalog_uwb
from intake_fixture import IntakeCase


class PrepareTests(IntakeCase):
    def test_unknown_permission_stops_before_output(self):
        self.review["local_research"] = "unknown"
        self.write_review()
        with self.assertRaisesRegex(ValueError, "not approved"):
            self.build()
        self.assertFalse((self.root / "04_splits/v0.1").exists())

    def test_missing_review_is_rejected(self):
        self.review_path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.build()

    def test_source_revision_must_match_review(self):
        self.review["source_version"] = "another-revision"
        self.write_review()
        with self.assertRaisesRegex(ValueError, "exact source revision"):
            self.build()

    def test_terms_evidence_must_match_hash(self):
        (self.root / self.review["evidence_relpath"]).write_text("Changed evidence")
        with self.assertRaisesRegex(ValueError, "evidence checksum"):
            self.build()

    def test_missing_reviewer_is_rejected(self):
        self.review["reviewed_by"] = ""
        self.write_review()
        with self.assertRaisesRegex(ValueError, "reviewed_by"):
            self.build()

    def test_truncated_audio_and_empty_audio_fail(self):
        audio = self.root / self.rows[0]["audio_relpath"]
        original = audio.read_bytes()
        for payload in (original[:-40], original[:44]):
            audio.write_bytes(payload)
            with self.assertRaisesRegex(ValueError, "Truncated WAV"):
                self.build()

    def test_stereo_audio_is_rejected(self):
        with wave.open(str(self.root / self.rows[0]["audio_relpath"]), "wb") as audio:
            audio.setparams((2, 2, 8000, 0, "NONE", "not compressed"))
            audio.writeframes(b"\0" * 3200)
        with self.assertRaisesRegex(ValueError, "mono WAV"):
            self.build()

    def test_staged_script_family_is_required(self):
        self.rows[0]["script_family"] = ""
        self.write_catalog()
        with self.assertRaisesRegex(ValueError, "script_family"):
            self.build()

    def test_existing_version_is_not_overwritten(self):
        self.build()
        before = (self.root / "04_splits/v0.1/intake.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.build()
        self.assertEqual(before, (self.root / "04_splits/v0.1/intake.json").read_bytes())

    def test_duplicate_source_item_is_rejected(self):
        self.rows[1]["source_item_id"] = self.rows[0]["source_item_id"]
        self.write_catalog()
        with self.assertRaisesRegex(ValueError, "duplicate clip ID"):
            self.build()

    def test_training_text_keeps_values_and_drops_duplicate_or_conflicting_audio(self):
        _, records = self.build()
        first, duplicate, conflict, conflicting_copy, incomplete = records[:5]
        duplicate["sha256"] = first["sha256"]
        conflicting_copy["sha256"] = conflict["sha256"]
        texts = {
            first["clip_id"]: " KLM  045\tturn RIGHT heading 090. ",
            duplicate["clip_id"]: "KLM 045 turn RIGHT heading 090.",
            conflict["clip_id"]: "maintain 4000",
            conflicting_copy["clip_id"]: "maintain 5000",
            incomplete["clip_id"]: "...",
        }
        pairs, excluded = _clean_pairs(records[:5], texts)
        self.assertEqual([row["text"] for row in pairs], ["KLM 045 turn RIGHT heading 090."])
        self.assertCountEqual([row["reason"] for row in excluded],
                              ["duplicate_audio", "conflicting_transcripts_for_same_audio",
                               "conflicting_transcripts_for_same_audio", "missing_transcript"])

    def test_uwb_recovers_sessions_roles_and_exact_text(self):
        export = self.root / "02_working/uwb.jsonl"
        text = "test airline one two climb flight level three zero zero"
        ids = [f"uwb-atcc_ACCU-example_000000_000395_{role}" for role in ("AT", "PI", "PIAT")]
        export.write_text("\n".join(json.dumps({"id": i, "text": text,
                          "audio": {"path": self.rows[0]["audio_relpath"]}}) for i in ids))
        output = self.root / "02_working/uwb.csv"
        self.assertEqual(catalog_uwb(self.root, export, output, "a" * 40), 3)
        with output.open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual({r["session_id"] for r in rows}, {"ACCU-example"})
        self.assertEqual([r["speaker_role"] for r in rows], ["controller", "pilot", "mixed"])
        self.assertTrue(all(r["transcript"] == text for r in rows))
        with self.assertRaisesRegex(ValueError, "commit SHA"):
            catalog_uwb(self.root, export, output, "main")


if __name__ == "__main__":
    unittest.main()

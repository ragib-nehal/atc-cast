"""The recording demo's application layer. Synthetic files only."""

import json
import unittest

from atc_contracts import sha256_file
from atc_input.demo import RecordingDemo
from intake_fixture import IntakeCase


class RecordingDemoTests(IntakeCase):
    def test_demo_runs_from_audio_without_references_and_records_evidence(self):
        self.build()
        (self.root / "03_annotations/v0.1/development.jsonl").unlink()
        calls = []

        def recognize(path):
            calls.append(path)
            return {"text": "DAL 412 descend to 4,000 feet.",
                    "segments": [{"avg_logprob": -0.2, "no_speech_prob": 0.01}]}

        manifest = "04_splits/v0.1/development.jsonl"
        demo = RecordingDemo(self.root, manifest, recognize)
        clip = demo.list_clips()[0]
        result = demo.process(clip["clip_id"])
        self.assertTrue(demo.audio(clip["clip_id"]).startswith(b"RIFF"))
        self.assertEqual(len(calls), 1)
        self.assertEqual(result["status"], "explained")
        self.assertEqual(result["output_origin"], "fresh")
        artifact = demo.run_dir / f"{result['run_id']}.json"
        recorded = json.loads(artifact.read_text())
        self.assertEqual(recorded["raw_asr"]["text"], result["transcript_raw"])
        self.assertEqual(recorded["audio_sha256"], sha256_file(calls[0]))
        self.assertNotIn("transcript_reference", recorded)


    def test_a_compared_model_is_recorded_and_unknown_models_are_refused(self):
        self.build()
        from atc_input.local_asr import Recognizer

        def fake(name, text):
            return Recognizer(name, f"model-{name}", f"rev-{name}",
                              lambda path: {"text": text, "segments": [{"avg_logprob": -0.2, "no_speech_prob": 0.01}]})

        demo = RecordingDemo(self.root, "04_splits/v0.1/development.jsonl",
                             fake("tuned", "csa eight two seven descend to flight level one two zero"),
                             alternates={"base": fake("base", "to see a two seven")})
        clip = demo.list_clips()[0]["clip_id"]
        tuned, base = demo.process(clip), demo.process(clip, "base")
        self.assertEqual((tuned["model"], tuned["status"]), ("model-tuned", "explained"))
        self.assertEqual(base["model_revision"], "rev-base")
        self.assertNotEqual(base["status"], "explained")
        with self.assertRaises(KeyError):
            demo.process(clip, "unknown")
        self.assertEqual([m["name"] for m in demo.model_info()["alternates"]], ["base"])

    def test_a_later_source_review_can_approve_external_processing_with_intact_evidence(self):
        self.build()
        demo = RecordingDemo(self.root, "04_splits/v0.1/development.jsonl", lambda path: {"text": "", "segments": []})
        clip = demo.list_clips()[0]["clip_id"]
        self.assertFalse(demo.external_processing_approved(clip))
        self.review["external_processing"] = "approved"
        self.write_review()
        self.assertTrue(demo.external_processing_approved(clip))
        (self.root / self.review["evidence_relpath"]).write_text("changed after review")
        self.assertFalse(demo.external_processing_approved(clip))
        self.review["source_version"] = "other"
        self.write_review()
        self.assertFalse(demo.external_processing_approved(clip))

if __name__ == "__main__":
    unittest.main()

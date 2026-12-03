"""Each JSON schema in data/schemas agrees with the records the code writes and reads."""

import copy
import json
import unittest

import schema_check
from atc_contracts import FIELDS, REPO_ROOT
from atc_data.review import REVIEW_FIELDS
from atc_input.demo import RecordingDemo
from intake_fixture import IntakeCase

SPEECH = [{"avg_logprob": -0.3, "no_speech_prob": 0.01}]
TRANSCRIPTS = {
    "explained": ["CSA 827 descend to flight level one two zero.",
                  "DAL412, turn left heading zero niner zero.",
                  "DAL 412 descend and maintain 4,000 feet.",
                  # Clause-level understanding (December 3 scope decision): contact instructions explain.
                  "DAL 412 contact tower.",
                  "csa two nine six climb flight level three three zero contact praha one two seven decimal one two five"],
    "uncertain": ["DAL 412 descend to 4000.", ""],
    "unsupported": ["DAL 412 negative, turn left heading 090.", "DAL 412 contact tower, expect delays, mayday."],
}


class SchemaCheckerTests(unittest.TestCase):
    def test_checker_rejects_violations_and_unknown_keywords(self):
        schema = schema_check.load("reference.schema.json")
        record = {"clip_id": "clip_1", "transcript_reference": None,
                  "annotation_status": "unreviewed", "manifest_version": "v0.1"}
        self.assertEqual(schema_check.errors(record, schema), [])
        for change in ({"annotation_status": "reviewed"}, {"clip_id": ""}, {"extra": 1},
                       {"transcript_reference": 3}):
            with self.subTest(change=change):
                self.assertTrue(schema_check.errors({**record, **change}, schema))
        with self.assertRaisesRegex(ValueError, "Unsupported schema keywords"):
            schema_check.errors({}, {"oneOf": []})


class SchemaParityTests(IntakeCase):
    def assertValid(self, instance, schema):
        self.assertEqual(schema_check.errors(instance, schema), [])

    def test_manifest_schema_matches_the_reader(self):
        schema = json.loads((REPO_ROOT / "data/schemas/clip_manifest.schema.json").read_text())
        self.assertEqual(set(schema["required"]), FIELDS)
        self.assertEqual(set(schema["properties"]), FIELDS)
        self.assertFalse(schema["additionalProperties"])

    def test_prepared_manifest_rows_match_the_clip_schema(self):
        _, records = self.build(demo_sessions={"synthetic:session-0"})
        schema = schema_check.load("clip_manifest.schema.json")
        self.assertEqual({r["split"] for r in records}, {"demo", "development", "test", "validation"})
        for record in records:
            self.assertValid(record, schema)

    def test_prepared_references_match_the_reference_schema(self):
        self.rows[0]["transcript"] = ""
        self.write_catalog()
        self.build()
        schema = schema_check.load("reference.schema.json")
        references = [json.loads(line) for path in sorted((self.root / "03_annotations/v0.1").glob("*.jsonl"))
                      for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(references), 36)
        self.assertIn(None, [r["transcript_reference"] for r in references])
        for reference in references:
            self.assertValid(reference, schema)
        self.assertEqual(set(schema["properties"]) & FIELDS, {"clip_id", "manifest_version"})

    def test_source_review_schema_matches_the_review_check(self):
        schema = schema_check.load("source_review.schema.json")
        self.assertValid(self.review, schema)
        self.assertEqual(set(schema["required"]), REVIEW_FIELDS)
        self.assertEqual(set(schema["properties"]), REVIEW_FIELDS)
        self.assertFalse(schema["additionalProperties"])
        # Intake refuses a review missing a required field or carrying an extra one.
        original = copy.deepcopy(self.review)
        changes = [{k: v for k, v in original.items() if k != field} for field in schema["required"]]
        changes.append({**original, "unexpected_note": "not part of the review contract"})
        for index, review in enumerate(changes):
            self.review = review
            self.write_review()
            with self.subTest(fields=sorted(set(original) ^ set(review))):
                with self.assertRaisesRegex(ValueError, "review fields differ"):
                    self.build(f"v{index}")
                self.assertTrue(schema_check.errors(review, schema))
        self.review = original
        self.write_review()
        self.assertEqual(self.build()[0]["input_count"], 36)

    def test_demo_results_and_run_records_match_the_result_schema(self):
        self.build()
        schema = schema_check.load("demo_result.schema.json")
        clip = None
        for status, transcripts in TRANSCRIPTS.items():
            for transcript in transcripts:
                demo = RecordingDemo(self.root, "04_splits/v0.1/development.jsonl",
                                     lambda path, text=transcript: {"text": text, "segments": SPEECH})
                clip = clip or demo.list_clips()[0]["clip_id"]
                result = demo.process(clip)
                with self.subTest(transcript=transcript):
                    self.assertEqual(result["status"], status)
                    self.assertValid(result, schema)
                    saved = json.loads((demo.run_dir / f"{result['run_id']}.json").read_text())
                    self.assertValid(saved, schema)

    def test_result_schema_rejects_an_explanation_without_evidence(self):
        self.build()
        schema = schema_check.load("demo_result.schema.json")
        demo = RecordingDemo(self.root, "04_splits/v0.1/development.jsonl",
                             lambda path: {"text": TRANSCRIPTS["explained"][0], "segments": SPEECH})
        result = demo.process(demo.list_clips()[0]["clip_id"])
        incomplete = {**result["understanding"], "complete": False}
        for change in ({"commands": [], "understanding": incomplete}, {"callsign": None}, {"reason": "guess"},
                       {"status": "uncertain"}, {"clip": {**result["clip"], "split": "test"}}):
            with self.subTest(change=change):
                self.assertTrue(schema_check.errors({**result, **change}, schema))


if __name__ == "__main__":
    unittest.main()

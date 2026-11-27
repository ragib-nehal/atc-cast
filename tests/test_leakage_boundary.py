"""Gold/inference boundary and locked-holdout protections (issue #12). Synthetic files only."""

import ast
import copy
import json
import unittest

from atc_contracts import REPO_ROOT, load_manifest, validate_records
from atc_data.training import export_training
from atc_input.local_asr import run_pilot
from intake_fixture import IntakeCase


class LeakageBoundaryTests(IntakeCase):
    def test_prepare_separates_references_and_validates_audio(self):
        summary, records = self.build()
        self.assertEqual(summary["input_count"], 36)
        self.assertEqual(records[0]["duration_s"], 0.1)
        validate_records(records, self.root)
        for path in (self.root / "04_splits/v0.1").glob("*.jsonl"):
            self.assertNotIn("Invented reference", path.read_text())
            self.assertNotIn("transcript", path.read_text())
        gold = self.root / "03_annotations/v0.1/test.jsonl"
        self.assertIn("Invented reference", gold.read_text())
        self.assertEqual(gold.stat().st_mode & 0o777, 0o600)
        self.assertEqual(gold.parent.stat().st_mode & 0o777, 0o700)
        self.assertTrue(all(r["external_processing_status"] == "not_approved" for r in records))

    def test_export_works_without_holdout_references_and_keeps_app_inputs_clean(self):
        _, records = self.build()
        (self.root / "03_annotations/v0.1/test.jsonl").unlink()
        summary = export_training(self.root, "v0.1")
        export = self.root / "02_working/exports/v0.1"
        self.assertEqual(summary["splits"]["development"]["pairs"],
                         sum(row["split"] == "development" for row in records))
        self.assertGreater(summary["app_pilot_clips"], 0)
        pilot = load_manifest(export / "app/development.jsonl", self.root,
                              allowed_splits={"development"})
        self.assertEqual(len(pilot), len({row["group_id"] for row in pilot}))
        self.assertNotIn("transcript", (export / "app/development.jsonl").read_text())
        train = [json.loads(line) for line in (export / "asr/train.jsonl").read_text().splitlines()]
        self.assertEqual({row["clip_id"] for row in train},
                         {row["clip_id"] for row in records if row["split"] == "development"})
        with self.assertRaisesRegex(ValueError, "already exists"):
            export_training(self.root, "v0.1")

    def test_local_asr_rejects_holdout_before_loading_model(self):
        self.build()
        with self.assertRaisesRegex(ValueError, "split the caller did not request"):
            run_pilot(self.root, "04_splits/v0.1/test.jsonl", self.root / "missing-model", "test")
        self.assertFalse((self.root / "06_pipeline_runs/test").exists())

    def test_gold_field_injection_is_rejected(self):
        _, records = self.build()
        for field in ("transcript_reference", "gold_commands", "transcript"):
            changed = copy.deepcopy(records)
            changed[0][field] = "private reference"
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "inference contract"):
                validate_records(changed)

    def test_cross_split_session_and_duplicate_audio_are_rejected(self):
        _, records = self.build()
        first = records[0]
        sibling = next(r for r in records[1:] if r["session_id"] == first["session_id"])
        sibling["split"] = "test" if first["split"] != "test" else "development"
        with self.assertRaisesRegex(ValueError, "crosses splits"):
            validate_records(records)
        sibling["session_id"] = "different-session"
        sibling["group_id"] = "different-group"
        sibling["sha256"] = first["sha256"]
        with self.assertRaisesRegex(ValueError, "crosses splits"):
            validate_records(records)

    def test_inference_package_does_not_import_data_prep(self):
        for path in (REPO_ROOT / "src/atc_input").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.ImportFrom):
                    self.assertFalse((node.module or "").startswith("atc_data"))
                elif isinstance(node, ast.Import):
                    self.assertFalse(any(n.name.startswith("atc_data") for n in node.names))

    def test_pilot_refuses_test_inputs(self):
        self.build()
        result = self.cli("pilot", "--manifest", str(self.root / "04_splits/v0.1/test.jsonl"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("did not request", result.stderr)

    def test_reference_file_cannot_be_loaded_as_inference(self):
        self.build()
        with self.assertRaisesRegex(ValueError, "inference contract"):
            load_manifest(self.root / "03_annotations/v0.1/development.jsonl",
                          self.root, allowed_splits={"development"})

    def test_split_is_repeatable_when_catalog_order_changes(self):
        _, first = self.build()
        self.rows.reverse()
        self.write_catalog()
        _, second = self.build("v0.2")
        assignment = lambda rows: {r["clip_id"]: (r["split"], r["group_id"]) for r in rows}
        self.assertEqual(assignment(first), assignment(second))

    def test_duplicates_link_sessions_transitively(self):
        self.rows[2]["audio_relpath"] = self.rows[0]["audio_relpath"]
        self.rows[4]["script_family"] = self.rows[2]["script_family"]
        self.write_catalog()
        _, records = self.build(demo_sessions={"synthetic:session-0"})
        by_item = {r["source_item_id"]: r for r in records}
        for i in range(6):
            self.assertEqual(by_item[f"item-{i}"]["split"], "demo")
        self.assertEqual(len({by_item[f"item-{i}"]["group_id"] for i in range(6)}), 1)


if __name__ == "__main__":
    unittest.main()

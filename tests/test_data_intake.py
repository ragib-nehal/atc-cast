"""Synthetic files only. These tests do not measure ATC model quality."""

import ast
import copy
import csv
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

from atc_data.prepare import CATALOG_FIELDS, REPO_ROOT, initialize, prepare
from atc_data.training import _clean_pairs, export_training
from atc_data.uwb import catalog_uwb
from atc_input import load_manifest, resolve_file, validate_records
from atc_input.demo import RecordingDemo
from atc_input.local_asr import run_pilot
from atc_input.manifest import sha256_file


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        initialize(self.root)
        evidence = self.root / "00_governance/source_terms/synthetic.txt"
        evidence.write_text("Generated tone and invented text for software tests only.\n")
        self.review = {
            "source_id": "synthetic", "source_version": "test-v1",
            "local_research": "approved", "team_sharing": "approved",
            "redistribution": "approved", "external_processing": "not_approved",
            "reviewed_by": "test fixture", "reviewed_at": "2026-11-08",
            "attribution": "Synthetic software fixture", "model_overlap": "not applicable",
            "evidence_relpath": "00_governance/source_terms/synthetic.txt",
            "evidence_sha256": sha256_file(evidence),
        }
        self.review_path = self.root / "00_governance/permissions/synthetic.json"
        self.write_review()
        self.rows = [self.row(i) for i in range(36)]
        self.catalog = self.root / "02_working/catalog.csv"
        self.write_catalog()

    def tearDown(self):
        self.temp.cleanup()

    def write_review(self):
        self.review_path.write_text(json.dumps(self.review))

    def row(self, i):
        relative = f"02_working/clips/tone_{i}.wav"
        with wave.open(str(self.root / relative), "wb") as audio:
            audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            audio.writeframes(struct.pack("<h", i + 1) * 800)
        return {
            "source_id": "synthetic", "source_version": "test-v1",
            "source_item_id": f"item-{i}", "session_id": f"session-{i // 2}",
            "audio_relpath": relative, "language": "en", "context": "synthetic test",
            "speaker_role": "controller", "staged": "true",
            "script_family": f"family-{i // 2}",
            "transcript": f"Invented reference text {i}",
        }

    def write_catalog(self):
        with self.catalog.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=sorted(CATALOG_FIELDS))
            writer.writeheader()
            writer.writerows(self.rows)

    def build(self, version="v0.1", **kwargs):
        summary = prepare(self.root, self.catalog, version, **kwargs)
        records = []
        for split in ("development", "validation", "test", "demo"):
            records.extend(load_manifest(self.root / f"04_splits/{version}/{split}.jsonl",
                                         self.root, allowed_splits={split}))
        return summary, records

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

    def test_local_asr_rejects_holdout_before_loading_model(self):
        self.build()
        with self.assertRaisesRegex(ValueError, "split the caller did not request"):
            run_pilot(self.root, "04_splits/v0.1/test.jsonl", self.root / "missing-model", "test")
        self.assertFalse((self.root / "06_pipeline_runs/test").exists())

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

    def test_paths_and_symlinks_cannot_escape(self):
        for bad in ("../outside.wav", "/etc/hosts", "x\\y.wav"):
            with self.subTest(path=bad), self.assertRaises(ValueError):
                resolve_file(self.root, bad)
        (self.root / "escape").symlink_to(REPO_ROOT / "README.md")
        with self.assertRaises(ValueError):
            resolve_file(self.root, "escape")

    def test_changed_audio_fails_readback(self):
        _, records = self.build()
        path = self.root / records[0]["audio_relpath"]
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "checksum changed"):
            validate_records(records, self.root)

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

    def test_invalid_wav_cli_fails_without_traceback(self):
        (self.root / self.rows[0]["audio_relpath"]).write_bytes(b"not a wave file")
        result = self.cli("prepare", "--catalog", str(self.catalog), "--version", "v0.1")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Data intake failed:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_manifest_schema_matches_the_reader(self):
        from atc_input.manifest import FIELDS
        schema = json.loads((REPO_ROOT / "data/schemas/clip_manifest.schema.json").read_text())
        self.assertEqual(set(schema["required"]), FIELDS)
        self.assertEqual(set(schema["properties"]), FIELDS)
        self.assertFalse(schema["additionalProperties"])

    def test_nonfinite_duration_boolean_and_stereo_metadata_fail(self):
        _, records = self.build()
        for field, value in (("duration_s", float("nan")), ("duration_s", True),
                             ("staged", "false"), ("channels", 2)):
            changed = copy.deepcopy(records)
            changed[0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                validate_records(changed)

    def test_cli_prepare_validate_and_pilot(self):
        build = self.cli("prepare", "--catalog", str(self.catalog), "--version", "v0.1")
        self.assertEqual(build.returncode, 0, build.stderr)
        check = self.cli("validate", "--manifest-dir", str(self.root / "04_splits/v0.1"))
        self.assertEqual(check.returncode, 0, check.stderr)
        pilot = self.cli("pilot", "--manifest", str(self.root / "04_splits/v0.1/development.jsonl"), "--count", "10")
        self.assertEqual(pilot.returncode, 0, pilot.stderr)
        payload = json.loads(pilot.stdout)
        self.assertGreater(payload["selected"], 0)
        self.assertLessEqual(payload["selected"], 10)

    def cli(self, *arguments, python_flags=()):
        return subprocess.run([sys.executable, *python_flags, "-m", "atc_data",
                               "--data-root", str(self.root), *arguments],
                              capture_output=True, text=True, encoding="utf-8", check=False)

    def test_data_root_inside_any_git_tree_is_rejected(self):
        # An installed package cannot locate this checkout, so any git tree is refused.
        with tempfile.TemporaryDirectory() as other:
            (Path(other) / ".git").mkdir()
            for root in (Path(other), Path(other) / "data", REPO_ROOT, REPO_ROOT / "data"):
                with self.subTest(root=root), self.assertRaisesRegex(ValueError, "outside the repository"):
                    initialize(root)
            self.assertFalse((Path(other) / "data").exists())

    def test_text_is_read_as_utf8_on_any_platform(self):
        # EncodingWarning flags any read or write that depends on the platform locale,
        # which on Windows (cp1252) would corrupt Czech diacritics.
        strict = ("-X", "warn_default_encoding", "-W", "error::EncodingWarning")
        text = "Dobrý den, Ruzyně věž, climb flight level three zero zero"
        export = self.root / "02_working/uwb.jsonl"
        export.write_text(json.dumps({"id": "uwb-atcc_ACCU-ex_000000_000395_AT", "text": text,
                                      "audio": {"path": self.rows[0]["audio_relpath"]}},
                                     ensure_ascii=False) + "\n", encoding="utf-8")
        output = self.root / "02_working/uwb.csv"
        made = self.cli("catalog-uwb", "--export", str(export), "--output", str(output),
                        "--revision", "a" * 40, python_flags=strict)
        self.assertEqual(made.returncode, 0, made.stderr)
        with output.open(newline="", encoding="utf-8") as stream:
            self.assertEqual(next(csv.DictReader(stream))["transcript"], text)
        self.rows[0]["transcript"] = text
        self.write_catalog()
        build = self.cli("prepare", "--catalog", str(self.catalog), "--version", "v0.1",
                         python_flags=strict)
        self.assertEqual(build.returncode, 0, build.stderr)
        check = self.cli("validate", "--manifest-dir", str(self.root / "04_splits/v0.1"),
                         python_flags=strict)
        self.assertEqual(check.returncode, 0, check.stderr)
        references = "".join(p.read_text(encoding="utf-8")
                             for p in (self.root / "03_annotations/v0.1").glob("*.jsonl"))
        self.assertIn(text, references)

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

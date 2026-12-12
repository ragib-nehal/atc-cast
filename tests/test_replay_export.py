"""The APP1 replay exporter: saved runs become a public-facing clips.json and audio. Synthetic files only."""

import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import schema_check
from atc_contracts import REPO_ROOT, sha256_file
from atc_input.demo import RecordingDemo
from atc_release.prepare_runs import prepare
from atc_release.replay import REVIEW_CLIP_FIELDS, REVIEW_FIELDS, build_replay_catalog, main
from intake_fixture import IntakeCase

MANIFEST = "04_splits/v0.1/development.jsonl"
SPEECH = [{"avg_logprob": -0.3, "no_speech_prob": 0.01}]
TRANSCRIPTS = {
    "explained": "DAL 412 descend and maintain 4,000 feet.",
    "uncertain": "DAL 412 descend to 4000.",
    "unsupported": "DAL 412 negative, turn left heading 090.",
    # Clause-level understanding (December 3 scope decision): a frequency change explains with no
    # altitude or heading command, because every clause is understood.
    "contact": "DAL 412 contact tower.",
}
MODEL = "mlx-community/whisper-large-v3-turbo-4bit"
REVISION = "0f058d38170d183f9fdee07908f5b515d91793a8"
COMPARE_MODEL = "whisper-large-v3-turbo-ct2-int8"
COMPARE_REVISION = "base-41f01f3f-int8"


class ReplayExportTests(IntakeCase):
    def setUp(self):
        super().setUp()
        self.out_parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.out_parent, ignore_errors=True)
        self.output = self.out_parent / "replay-1"

    def save_runs(self, statuses=("explained", "uncertain", "unsupported")):
        """Save one demo run per status, each on its own development clip."""
        self.build()
        clips = RecordingDemo(self.root, MANIFEST, lambda path: {}).list_clips()
        runs = []
        for clip, status in zip(clips, statuses):
            demo = RecordingDemo(self.root, MANIFEST,
                                 lambda path, text=TRANSCRIPTS[status]: {"text": text, "segments": SPEECH})
            runs.append(demo.process(clip["clip_id"]))
        self.run_dir = demo.run_dir
        return runs

    def write_release_review(self, runs, audience="team", **clip_changes):
        entries = [{"clip_id": run["clip"]["clip_id"], "run_id": run["run_id"], "airport_id": None,
                    "airport_ident": None, "airport_evidence": None, "public_clearance": None}
                   for run in runs]
        entries[0].update(clip_changes)
        review = {
            "schema_version": 1, "audience": audience, "reviewed_by": "test fixture",
            "reviewed_at": "2026-11-27", "model": MODEL, "model_revision": REVISION,
            "sources": {"synthetic": {"attribution": "Synthetic software fixture",
                                      "license_url": "https://example.org/synthetic-license"}},
            "clips": entries,
        }
        path = self.root / "00_governance/releases/replay-review.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(review))
        self.assertEqual(schema_check.errors(review, schema_check.load("release_review.schema.json")), [])
        return path

    def export(self, review):
        return build_replay_catalog(self.root, MANIFEST, self.run_dir, review, self.output)

    def assertNoOutput(self):
        self.assertFalse(self.output.exists())
        self.assertEqual([p.name for p in self.out_parent.iterdir()], [])

    def test_exports_three_states_and_wav_bytes(self):
        runs = self.save_runs()
        bundle = self.export(self.write_release_review(runs, airport_id="3622", airport_ident="KJFK",
                                                       airport_evidence="Source metadata names the airport"))
        catalog = json.loads((bundle / "data/clips.json").read_text(encoding="utf-8"))
        self.assertEqual(schema_check.errors(catalog, schema_check.load("replay_catalog.schema.json")), [])
        self.assertEqual([c["status"] for c in catalog["clips"]], ["explained", "uncertain", "unsupported"])
        for clip, run in zip(catalog["clips"], runs):
            with self.subTest(status=clip["status"]):
                self.assertEqual(clip["run_id"], run["run_id"])
                self.assertEqual(clip["output_origin"], "cached")
                self.assertEqual(clip["transcript_raw"], run["transcript_raw"])
                self.assertEqual(clip["explanation"], run["explanation"])
                self.assertEqual(clip["audio_url"], f"audio/{clip['clip_id']}.wav")
                self.assertEqual((clip["context"], clip["manifest_version"]),
                                 (run["clip"]["context"], run["clip"]["manifest_version"]))
                wav = bundle / clip["audio_url"]
                self.assertEqual(sha256_file(wav), run["audio_sha256"])
                self.assertEqual(clip["audio_sha256"], run["audio_sha256"])
        self.assertIsNone(catalog["clips"][1]["explanation"])
        self.assertIsNone(catalog["clips"][2]["explanation"])
        self.assertEqual(catalog["clips"][0]["airport_id"], "3622")
        self.assertEqual(catalog["clips"][0]["attribution"], "Synthetic software fixture")
        # The original runs are untouched.
        saved = json.loads((self.run_dir / f"{runs[0]['run_id']}.json").read_text())
        self.assertEqual(saved["output_origin"], "fresh")

    def test_exports_the_clause_reading_and_a_contact_only_explanation(self):
        runs = self.save_runs(("contact", "uncertain"))
        self.assertEqual((runs[0]["status"], runs[0]["commands"]), ("explained", []))
        catalog = json.loads((self.export(self.write_release_review(runs)) / "data/clips.json").read_text())
        self.assertEqual(schema_check.errors(catalog, schema_check.load("replay_catalog.schema.json")), [])
        contact = catalog["clips"][0]
        self.assertEqual(contact["status"], "explained")
        self.assertIs(contact["understanding"]["complete"], True)
        self.assertEqual([c["words"] for c in contact["understanding"]["clauses"]],
                         [c["words"] for c in runs[0]["understanding"]["clauses"]])
        self.assertEqual(contact["callsign"], runs[0]["callsign"])

    def test_refuses_an_explanation_whose_reading_is_incomplete(self):
        runs = self.save_runs(("contact",))
        path = self.run_dir / f"{runs[0]['run_id']}.json"
        run = json.loads(path.read_text())
        run["understanding"]["complete"] = False
        path.write_text(json.dumps(run))
        with self.assertRaisesRegex(ValueError, "withholding"):
            self.export(self.write_release_review(runs))
        self.assertNoOutput()

    def test_refuses_a_run_saved_before_the_clause_reading(self):
        runs = self.save_runs(("explained",))
        path = self.run_dir / f"{runs[0]['run_id']}.json"
        run = json.loads(path.read_text())
        del run["understanding"]
        path.write_text(json.dumps(run))
        with self.assertRaisesRegex(ValueError, "fresh run"):
            self.export(self.write_release_review(runs))
        self.assertNoOutput()

    def test_refuses_stale_hash_and_test_split(self):
        runs = self.save_runs()
        review = self.write_release_review(runs)
        wav = next(p for p in (self.root / "02_working/clips").glob("*.wav")
                   if sha256_file(p) == runs[0]["audio_sha256"])
        original = wav.read_bytes()
        wav.write_bytes(original[:-2] + b"\x00\x01")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.export(review)
        self.assertNoOutput()
        wav.write_bytes(original)
        with self.assertRaisesRegex(ValueError, "split"):
            build_replay_catalog(self.root, "04_splits/v0.1/test.jsonl", self.run_dir, review, self.output)
        self.assertNoOutput()

    def test_refuses_missing_or_ambiguous_run(self):
        runs = self.save_runs()
        missing = self.write_release_review(runs, run_id="0" * 32)
        with self.assertRaisesRegex(ValueError, "no saved run"):
            self.export(missing)
        self.assertNoOutput()
        twice = self.write_release_review(runs + [runs[0]])
        with self.assertRaisesRegex(ValueError, "more than once"):
            self.export(twice)
        self.assertNoOutput()
        mismatched = self.write_release_review(runs, run_id=runs[1]["run_id"])
        with self.assertRaisesRegex(ValueError, "belongs to another clip"):
            self.export(mismatched)
        self.assertNoOutput()

    def test_refuses_a_run_from_another_model(self):
        runs = self.save_runs()
        review = self.write_release_review(runs)
        data = json.loads(review.read_text())
        data["model_revision"] = "a" * 40
        review.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "model"):
            self.export(review)
        self.assertNoOutput()

    def test_public_export_requires_explicit_clearance(self):
        self.review["redistribution"] = "unknown"
        self.write_review()
        runs = self.save_runs()
        uncleared = self.write_release_review(runs, audience="public", public_clearance="Cleared by the team")
        with self.assertRaisesRegex(ValueError, "redistribution"):
            self.export(uncleared)
        self.assertNoOutput()
        # The same runs export for the team audience.
        self.assertTrue((self.export(self.write_release_review(runs)) / "data/clips.json").exists())

    def test_public_export_needs_a_clearance_per_clip(self):
        runs = self.save_runs()
        review = self.write_release_review(runs, audience="public", public_clearance="Cleared on 2026-11-27")
        with self.assertRaisesRegex(ValueError, "public clearance"):
            self.export(review)
        self.assertNoOutput()

    def test_excludes_raw_diagnostics_reference_and_paths(self):
        runs = self.save_runs()
        bundle = self.export(self.write_release_review(runs))
        text = (bundle / "data/clips.json").read_text(encoding="utf-8")
        for private in ("raw_asr", "decoding", "timings_s", "session_id", "source_item_id", "split",
                        "audio_relpath", "02_working", "Invented reference text", str(self.root),
                        "no_speech_prob", "created_at"):
            with self.subTest(private=private):
                self.assertNotIn(private, text)
        self.assertEqual(sorted(p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file()),
                         sorted(["data/clips.json"] + [f"audio/{r['clip']['clip_id']}.wav" for r in runs]))

    def save_pairs(self, statuses=("explained", "unsupported")):
        """Save a fine-tuned and an untuned run per clip, as the hosted Recordings page shows them."""
        self.build()
        clips = RecordingDemo(self.root, MANIFEST, lambda path: {}).list_clips()

        def recognizer(text, name, model, revision):
            def recognize(path):
                return {"text": text, "segments": SPEECH}
            recognize.name, recognize.model, recognize.revision = name, model, revision
            return recognize

        pairs = []
        for clip, status in zip(clips, statuses):
            tuned = recognizer(TRANSCRIPTS[status], "tuned", MODEL, REVISION)
            untuned = recognizer(TRANSCRIPTS["uncertain"], "untuned", COMPARE_MODEL, COMPARE_REVISION)
            demo = RecordingDemo(self.root, MANIFEST, tuned, alternates={"untuned": untuned})
            pairs.append((demo.process(clip["clip_id"]), demo.process(clip["clip_id"], "untuned")))
        self.run_dir = demo.run_dir
        return pairs

    def write_comparison_review(self, pairs, **changes):
        path = self.write_release_review([tuned for tuned, _ in pairs])
        review = json.loads(path.read_text())
        review.update(compare_model=COMPARE_MODEL, compare_model_revision=COMPARE_REVISION)
        for entry, (_, untuned) in zip(review["clips"], pairs):
            entry["compare_run_id"] = untuned["run_id"]
        review.update(changes)
        path.write_text(json.dumps(review))
        return path

    def test_exports_the_untuned_comparison_beside_each_clip(self):
        pairs = self.save_pairs()
        review = self.write_comparison_review(pairs)
        self.assertEqual(schema_check.errors(json.loads(review.read_text()),
                                             schema_check.load("release_review.schema.json")), [])
        catalog = json.loads((self.export(review) / "data/clips.json").read_text(encoding="utf-8"))
        self.assertEqual(schema_check.errors(catalog, schema_check.load("replay_catalog.schema.json")), [])
        for clip, (tuned, untuned) in zip(catalog["clips"], pairs):
            with self.subTest(clip=clip["clip_id"]):
                self.assertEqual((clip["run_id"], clip["model"]), (tuned["run_id"], MODEL))
                comparison = clip["comparison"]
                self.assertEqual((comparison["run_id"], comparison["model"], comparison["model_revision"]),
                                 (untuned["run_id"], COMPARE_MODEL, COMPARE_REVISION))
                self.assertEqual(comparison["transcript_raw"], untuned["transcript_raw"])
                self.assertEqual((comparison["status"], comparison["output_origin"]), ("uncertain", "cached"))
                self.assertNotIn("decoding", comparison)

    def test_a_catalog_without_comparisons_has_no_comparison_field(self):
        catalog = json.loads((self.export(self.write_release_review(self.save_runs())) / "data/clips.json").read_text())
        self.assertFalse(any("comparison" in clip for clip in catalog["clips"]))

    def test_refuses_a_comparison_that_does_not_match_the_review(self):
        pairs = self.save_pairs()
        cases = {
            "model differs": {"compare_model_revision": "b" * 40},
            "itself": {"compare_model": MODEL, "compare_model_revision": REVISION},
        }
        for pattern, changes in cases.items():
            with self.subTest(pattern=pattern):
                with self.assertRaisesRegex(ValueError, pattern):
                    self.export(self.write_comparison_review(pairs, **changes))
                self.assertNoOutput()
        swapped = self.write_comparison_review(pairs)
        review = json.loads(swapped.read_text())
        review["clips"][0]["compare_run_id"] = pairs[1][1]["run_id"]
        swapped.write_text(json.dumps(review))
        with self.assertRaisesRegex(ValueError, "belongs to another clip"):
            self.export(swapped)
        self.assertNoOutput()
        missing = self.write_comparison_review(pairs)
        review = json.loads(missing.read_text())
        del review["clips"][1]["compare_run_id"]
        missing.write_text(json.dumps(review))
        with self.assertRaisesRegex(ValueError, "compare_run_id"):
            self.export(missing)
        self.assertNoOutput()

    def test_refuses_a_comparison_that_breaks_the_withholding_rules(self):
        pairs = self.save_pairs()
        path = self.run_dir / f"{pairs[0][1]['run_id']}.json"
        run = json.loads(path.read_text())
        run["explanation"] = "Invented explanation for a withheld reading"
        path.write_text(json.dumps(run))
        with self.assertRaisesRegex(ValueError, "withholding"):
            self.export(self.write_comparison_review(pairs))
        self.assertNoOutput()

    def test_a_prepared_draft_exports_once_a_person_completes_it(self):
        self.build()

        def recognizer(text, name, model, revision):
            def recognize(path):
                return {"text": text, "segments": SPEECH}
            recognize.name, recognize.model, recognize.revision = name, model, revision
            return recognize

        demo = RecordingDemo(self.root, MANIFEST, recognizer(TRANSCRIPTS["explained"], "tuned", MODEL, REVISION),
                             alternates={"untuned": recognizer(TRANSCRIPTS["uncertain"], "untuned",
                                                               COMPARE_MODEL, COMPARE_REVISION)})
        draft = prepare(demo, "untuned", log=lambda line: None)
        self.assertEqual(draft["audience"], "public")
        self.run_dir = demo.run_dir
        self.assertEqual(len(draft["clips"]), len(demo.clips))
        self.assertEqual((draft["model"], draft["compare_model"]), (MODEL, COMPARE_MODEL))
        path = self.root / "00_governance/releases/draft.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(draft))
        with self.assertRaisesRegex(ValueError, "reviewed_by"):
            self.export(path)
        self.assertNoOutput()
        draft["reviewed_by"] = "test fixture"
        draft["sources"] = {source: {"attribution": "Synthetic software fixture",
                                     "license_url": "https://example.org/synthetic-license"}
                            for source in draft["sources"]}
        path.write_text(json.dumps(draft))
        with self.assertRaisesRegex(ValueError, "public clearance"):
            self.export(path)
        self.assertNoOutput()
        for entry in draft["clips"]:
            entry["public_clearance"] = "Cleared under the December 12 replay release decision"
        path.write_text(json.dumps(draft))
        catalog = json.loads((self.export(path) / "data/clips.json").read_text())
        self.assertEqual({clip["comparison"]["status"] for clip in catalog["clips"]}, {"uncertain"})

    def test_never_overwrites_an_earlier_export(self):
        runs = self.save_runs()
        review = self.write_release_review(runs)
        self.export(review)
        before = (self.output / "data/clips.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.export(review)
        self.assertEqual((self.output / "data/clips.json").read_bytes(), before)

    def test_creates_a_missing_parent_folder(self):
        runs = self.save_runs()
        self.output = self.out_parent / "replay" / "2026-11-27"
        self.assertTrue((self.export(self.write_release_review(runs)) / "data/clips.json").exists())

    def test_review_schema_matches_the_exporter(self):
        schema = schema_check.load("release_review.schema.json")
        self.assertEqual(set(schema["required"]), REVIEW_FIELDS)
        self.assertEqual(set(schema["properties"]["clips"]["items"]["required"]), REVIEW_CLIP_FIELDS)
        example = json.loads((REPO_ROOT / "data/samples/app/release_review.example.json").read_text())
        self.assertEqual(schema_check.errors(example, schema), [])
        mapped = {**example["clips"][0], "airport_id": "3622", "airport_ident": None}
        self.assertTrue(schema_check.errors({**example, "clips": [mapped]}, schema))

    def test_cli_exports_and_reports(self):
        runs = self.save_runs()
        review = self.write_release_review(runs)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main(["--data-root", str(self.root), "--manifest", MANIFEST, "--run-dir", str(self.run_dir),
                         "--release-review", str(review), "--output-dir", str(self.output)])
        self.assertEqual(code, 0)
        report = json.loads(stdout.getvalue())
        self.assertEqual(report["clips"], 3)
        self.assertEqual(report["statuses"], {"explained": 1, "uncertain": 1, "unsupported": 1})
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = main(["--data-root", str(self.root), "--manifest", MANIFEST, "--run-dir", str(self.run_dir),
                         "--release-review", str(review), "--output-dir", str(self.output)])
        self.assertEqual(code, 1)
        self.assertIn("already exists", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()

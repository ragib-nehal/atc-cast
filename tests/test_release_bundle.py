"""The APP5 release bundler: a verified static bundle and its receipt. Synthetic files only."""

import contextlib
import hashlib
import io
import json
import shutil
import struct
import tempfile
import unittest
from pathlib import Path

import schema_check
from atc_contracts import REPO_ROOT
from atc_release.bundle import build_release_bundle, main

SAMPLES = REPO_ROOT / "data/samples/app"


def wav(seed: int) -> bytes:
    """A tiny valid PCM WAV whose bytes differ per seed."""
    data = bytes([seed]) * 64
    return (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt "
            + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16) + b"data" + struct.pack("<I", len(data)) + data)


def write_json(path: Path, value) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")
    return path


class ReleaseBundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # A stand-in Vite build.
        self.dist = self.tmp / "dist"
        (self.dist / "assets").mkdir(parents=True)
        (self.dist / "index.html").write_text('<!doctype html><script src="./assets/index-a1.js"></script>')
        (self.dist / "assets/index-a1.js").write_text("console.log('app')")
        (self.dist / "assets/index-b2.css").write_text("body{}")
        (self.dist / "assets/font-c3.woff2").write_bytes(b"wOF2")
        # What the app copies from public/: the favicon, a photograph, a font and its licence.
        for name, body in (("favicon.svg", b"<svg/>"), ("img/wing-1200.jpg", b"\xff\xd8"),
                           ("fonts/Figtree.woff2", b"wOF2"), ("fonts/OFL-Figtree.txt", b"OFL")):
            (self.dist / name).parent.mkdir(parents=True, exist_ok=True)
            (self.dist / name).write_bytes(body)
        # An APP1 export: clips.json plus one WAV per clip, with matching hashes.
        self.replay = self.tmp / "replay"
        self.clips = json.loads((SAMPLES / "clips.json").read_text())
        (self.replay / "audio").mkdir(parents=True)
        for seed, clip in enumerate(self.clips["clips"], start=1):
            audio = wav(seed)
            (self.replay / clip["audio_url"]).write_bytes(audio)
            clip["audio_sha256"] = hashlib.sha256(audio).hexdigest()
        write_json(self.replay / "data/clips.json", self.clips)
        self.airports = self.tmp / "airports.geojson"
        shutil.copy(SAMPLES / "airports.geojson", self.airports)
        self.context = self.tmp / "context.json"
        shutil.copy(SAMPLES / "context.json", self.context)
        self.review = self.tmp / "release-review.json"
        shutil.copy(SAMPLES / "release_review.example.json", self.review)
        self.output = self.tmp / "releases/release-1"
        self.receipt = self.tmp / "receipts/release-1.json"

    def build(self, output=None, receipt=None):
        return build_release_bundle(self.dist, self.replay, self.airports, self.context, self.review,
                                    output or self.output, receipt or self.receipt)

    def assertRefused(self, pattern):
        with self.assertRaisesRegex(ValueError, pattern):
            self.build()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.receipt.exists())
        self.assertEqual([p.name for p in self.output.parent.glob(".bundle-*")], [])

    def test_every_audio_url_resolves_to_its_exported_clip(self):
        bundle = self.build()
        catalog = json.loads((bundle / "data/clips.json").read_text())
        for clip in catalog["clips"]:
            with self.subTest(clip=clip["clip_id"]):
                self.assertEqual((bundle / clip["audio_url"]).read_bytes(),
                                 (self.replay / clip["audio_url"]).read_bytes())
        for name in ("airports.geojson", "context.json"):
            self.assertEqual((bundle / "data" / name).read_bytes(), (SAMPLES / name).read_bytes())
        self.assertEqual((bundle / "index.html").read_bytes(), (self.dist / "index.html").read_bytes())
        for name in ("favicon.svg", "img/wing-1200.jpg", "fonts/Figtree.woff2", "fonts/OFL-Figtree.txt"):
            self.assertEqual((bundle / name).read_bytes(), (self.dist / name).read_bytes())

    def test_fails_on_unreferenced_wav_and_missing_clip(self):
        (self.replay / "audio/extra_clip.wav").write_bytes(wav(9))
        self.assertRefused("extra_clip.wav")
        (self.replay / "audio/extra_clip.wav").unlink()
        (self.replay / "audio/synthetic_uncertain_01.wav").unlink()
        self.assertRefused("synthetic_uncertain_01")

    def test_fails_on_hash_mismatch_and_private_files(self):
        (self.replay / "audio/synthetic_explained_01.wav").write_bytes(wav(7))
        self.assertRefused("checksum")
        (self.replay / "audio/synthetic_explained_01.wav").write_bytes(wav(1))
        for private in (self.replay / "runs/ea3abc92f12cc183b51f796a8bb0ef18.json", self.dist / ".env",
                        self.dist / "assets/index-a1.js.map", self.dist / "data/clips.json",
                        self.dist / "img/notes.md", self.dist / "fonts/font.ttf.map", self.dist / "img/sub/x.jpg"):
            with self.subTest(private=str(private.relative_to(self.tmp))):
                private.parent.mkdir(parents=True, exist_ok=True)
                private.write_text("{}")
                self.assertRefused("not allowed in a release")
                private.unlink()

    def test_fails_on_audio_that_is_not_wav_and_a_different_model(self):
        mp3 = b"ID3" + bytes(40)
        (self.replay / "audio/synthetic_explained_01.wav").write_bytes(mp3)
        self.clips["clips"][0]["audio_sha256"] = hashlib.sha256(mp3).hexdigest()
        write_json(self.replay / "data/clips.json", self.clips)
        self.assertRefused("not a WAV")
        self.setUp()
        review = json.loads(self.review.read_text())
        review["model_revision"] = "another-revision"
        write_json(self.review, review)
        self.assertRefused("model")

    def test_fails_on_unknown_airport_id(self):
        self.clips["clips"][1]["airport_id"] = "999999"
        write_json(self.replay / "data/clips.json", self.clips)
        self.assertRefused("999999")
        write_json(self.replay / "data/clips.json", {**self.clips, "clips": [
            {**c, "airport_id": "900001" if i == 0 else None} for i, c in enumerate(self.clips["clips"])]})
        context = json.loads(self.context.read_text())
        context["weather"]["items"][0]["airport_id"] = "888888"
        write_json(self.context, context)
        self.assertRefused("888888")

    def test_fails_on_an_artifact_that_breaks_its_schema(self):
        context = json.loads(self.context.read_text())
        context["advisories"]["items"][0]["starts_at"] = "2026-11-27 13:30"
        write_json(self.context, context)
        self.assertRefused("context.json")

    def test_refuses_clips_that_differ_from_the_release_review(self):
        review = json.loads(self.review.read_text())
        review["clips"][2]["run_id"] = "f" * 32
        write_json(self.review, review)
        self.assertRefused("synthetic_unsupported_01")
        review["clips"] = review["clips"][:2]
        review["clips"][1]["run_id"] = "65bc64379f6ca019c25ba24499ead246"
        write_json(self.review, review)
        self.assertRefused("synthetic_unsupported_01")

    def test_checks_each_comparison_against_the_release_review(self):
        comparison_fields = ("run_id", "model", "model_revision", "pipeline_revision", "output_origin",
                             "transcript_raw", "status", "reason_code", "reason", "explanation", "callsign",
                             "commands", "glossary", "understanding")
        for index, clip in enumerate(self.clips["clips"]):
            clip["comparison"] = {**{key: clip[key] for key in comparison_fields},
                                  "run_id": f"{index + 1:032x}", "model": "untuned-model", "model_revision": "r1"}
        write_json(self.replay / "data/clips.json", self.clips)
        self.assertRefused("comparison the release review does not name")
        review = json.loads(self.review.read_text())
        review.update(compare_model="untuned-model", compare_model_revision="r1")
        for index, entry in enumerate(review["clips"]):
            entry["compare_run_id"] = f"{index + 1:032x}"
        write_json(self.review, review)
        self.assertTrue((self.build() / "data/clips.json").is_file())
        shutil.rmtree(self.output)
        self.receipt.unlink()
        review["clips"][0]["compare_run_id"] = "e" * 32
        write_json(self.review, review)
        self.assertRefused("exported comparison differs")

    def test_receipt_covers_exact_output(self):
        bundle = self.build()
        receipt = json.loads(self.receipt.read_text())
        self.assertEqual(schema_check.errors(receipt, schema_check.load("release_receipt.schema.json")), [])
        on_disk = {p.relative_to(bundle).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in bundle.rglob("*") if p.is_file()}
        self.assertEqual(receipt["files"], on_disk)
        self.assertEqual(receipt["audience"], "team")
        self.assertEqual(receipt["airports"]["source_revision"], "synthetic-fixture-v1")
        self.assertEqual({c["clip_id"]: c["run_id"] for c in receipt["clips"]},
                         {c["clip_id"]: c["run_id"] for c in self.clips["clips"]})
        self.assertEqual(receipt["context"]["advisories"]["is_illustrative"], True)
        self.assertIn({"name": "OurAirports", "url": "https://ourairports.com/"}, receipt["attribution"])
        self.assertIn({"name": self.clips["clips"][0]["attribution"], "url": self.clips["clips"][0]["license_url"]},
                      receipt["attribution"])
        # The receipt stays outside the published directory.
        self.assertNotIn("receipt", " ".join(on_disk))

    def test_same_inputs_give_the_same_release(self):
        first = json.loads((self.build(), self.receipt.read_text())[1])
        second_receipt = self.tmp / "receipts/release-2.json"
        self.build(self.tmp / "releases/release-2", second_receipt)
        second = json.loads(second_receipt.read_text())
        self.assertEqual(first, second)
        self.assertRegex(first["release_id"], r"^rel-[0-9a-f]{16}$")

    def test_never_overwrites_an_output_or_receipt_and_keeps_the_receipt_outside(self):
        self.build()
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.build()
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.build(output=self.tmp / "releases/release-3")
        with self.assertRaisesRegex(ValueError, "outside"):
            self.build(output=self.tmp / "releases/release-4", receipt=self.tmp / "releases/release-4/receipt.json")
        self.assertFalse((self.tmp / "releases/release-3").exists())

    def test_cli_builds_and_reports(self):
        arguments = ["--web-dist", str(self.dist), "--replay-dir", str(self.replay), "--airports", str(self.airports),
                     "--context", str(self.context), "--release-review", str(self.review),
                     "--output-dir", str(self.output), "--receipt", str(self.receipt)]
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            self.assertEqual(main(arguments), 0)
        report = json.loads(stdout.getvalue())
        self.assertEqual(report["release_id"], json.loads(self.receipt.read_text())["release_id"])
        self.assertEqual(report["clips"], 3)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(main(arguments), 1)
        self.assertIn("already exists", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()

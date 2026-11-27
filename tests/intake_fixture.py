"""Shared synthetic intake fixture. Synthetic files only; no model quality is measured."""

import csv
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

from atc_contracts import load_manifest, sha256_file
from atc_data.prepare import CATALOG_FIELDS, initialize, prepare


class IntakeCase(unittest.TestCase):
    """Builds a temporary data root with 36 synthetic tones and one approved review."""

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

    def cli(self, *arguments, python_flags=()):
        return subprocess.run([sys.executable, *python_flags, "-m", "atc_data",
                               "--data-root", str(self.root), *arguments],
                              capture_output=True, text=True, encoding="utf-8", check=False)

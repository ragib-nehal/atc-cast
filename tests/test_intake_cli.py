"""The atc-data command line. Synthetic files only."""

import csv
import json
import unittest

from intake_fixture import IntakeCase


class CommandLineTests(IntakeCase):
    def test_invalid_wav_cli_fails_without_traceback(self):
        (self.root / self.rows[0]["audio_relpath"]).write_bytes(b"not a wave file")
        result = self.cli("prepare", "--catalog", str(self.catalog), "--version", "v0.1")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Data intake failed:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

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


if __name__ == "__main__":
    unittest.main()

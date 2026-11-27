"""The inference manifest contract: paths, checksums and field types. Synthetic files only."""

import copy
import tempfile
import unittest
from pathlib import Path

from atc_contracts import REPO_ROOT, resolve_file, validate_records
from atc_data.prepare import initialize
from intake_fixture import IntakeCase


class ManifestTests(IntakeCase):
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

    def test_nonfinite_duration_boolean_and_stereo_metadata_fail(self):
        _, records = self.build()
        for field, value in (("duration_s", float("nan")), ("duration_s", True),
                             ("staged", "false"), ("channels", 2)):
            changed = copy.deepcopy(records)
            changed[0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                validate_records(changed)

    def test_data_root_inside_any_git_tree_is_rejected(self):
        # An installed package cannot locate this checkout, so any git tree is refused.
        with tempfile.TemporaryDirectory() as other:
            (Path(other) / ".git").mkdir()
            for root in (Path(other), Path(other) / "data", REPO_ROOT, REPO_ROOT / "data"):
                with self.subTest(root=root), self.assertRaisesRegex(ValueError, "outside the repository"):
                    initialize(root)
            self.assertFalse((Path(other) / "data").exists())


if __name__ == "__main__":
    unittest.main()

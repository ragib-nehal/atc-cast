import tempfile
import unittest
from pathlib import Path

from atc_contracts import sha256_file
from atc_input import local_asr


class ModelDirOverrideTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.folder = self.root / "other-model"
        self.folder.mkdir()
        (self.folder / "config.json").write_text("{}")
        (self.folder / "weights.safetensors").write_bytes(b"weights")
        self.saved = dict(local_asr.RECOGNIZERS)
        local_asr.RECOGNIZERS["fixture"] = {
            "label": "Fixture", "model": "fixture", "revision": "r1", "dir": "fixture-model",
            "files": {"config.json": sha256_file(self.folder / "config.json"), "weights.safetensors": "0" * 64},
        }

    def tearDown(self):
        local_asr.RECOGNIZERS.clear()
        local_asr.RECOGNIZERS.update(self.saved)
        self.temp.cleanup()

    def test_a_leftover_override_names_the_setting_to_clear(self):
        problem = local_asr.override_problem(self.root, "fixture", self.folder)
        self.assertIn("ATC_DEMO_MODEL_DIR", problem)
        self.assertIn("weights.safetensors", problem)
        self.assertNotIn("config.json", problem)
        self.assertIn(str(self.root / "05_model_cache" / "fixture-model"), problem)

    def test_loading_with_a_leftover_override_fails_before_loading_the_model(self):
        with self.assertRaisesRegex(ValueError, "Leave ATC_DEMO_MODEL_DIR empty"):
            local_asr.load_named_recognizer(self.root, "fixture", self.folder)

    def test_a_matching_override_has_no_problem(self):
        local_asr.RECOGNIZERS["fixture"]["files"]["weights.safetensors"] = sha256_file(self.folder / "weights.safetensors")
        self.assertIsNone(local_asr.override_problem(self.root, "fixture", self.folder))

    def test_missing_files_count_as_changed(self):
        self.assertEqual(local_asr.changed_files(self.root, {"config.json": "0" * 64}), ["config.json"])


if __name__ == "__main__":
    unittest.main()

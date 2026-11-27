import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from atc_contracts import sha256_file
from atc_train import fit
from atc_train.fit import configure_decoder
from atc_train.profiles import PROFILES, Profile, precision_for, verified_model


class WhisperProfileTests(unittest.TestCase):
    def test_cuda_profile_uses_supported_precision_and_rejects_cpu(self):
        turbo = PROFILES["turbo"]
        self.assertEqual(precision_for(turbo, "auto", cuda=True, bf16=True), "bf16")
        self.assertEqual(precision_for(turbo, "auto", cuda=True, bf16=False), "fp16")
        with self.assertRaisesRegex(ValueError, "requires a CUDA"):
            precision_for(turbo, "auto", cuda=False, bf16=False)
        with self.assertRaisesRegex(ValueError, "does not support BF16"):
            precision_for(turbo, "bf16", cuda=True, bf16=False)
        self.assertEqual(precision_for(PROFILES["tiny-en"], "auto", cuda=False, bf16=False), "fp32")

    def test_profiles_enforce_model_file_checksums(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            weights = path / "model.safetensors"
            profile = Profile("example/model", "revision", {weights.name: hashlib.sha256(b"valid").hexdigest()})
            with self.assertRaisesRegex(ValueError, "Missing pinned model file"):
                verified_model(profile, path)
            weights.write_bytes(b"valid")
            self.assertEqual(verified_model(profile, path), path.resolve())
            weights.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "checksum changed"):
                verified_model(profile, path)

    def test_multilingual_decoder_uses_a_matching_english_prefix(self):
        tokenizer = Mock(bos_token_id=12)
        processor = SimpleNamespace(tokenizer=tokenizer)
        model = SimpleNamespace(config=SimpleNamespace(), generation_config=SimpleNamespace())
        configure_decoder(PROFILES["turbo"], processor, model)
        tokenizer.set_prefix_tokens.assert_called_once_with(language="en", task="transcribe")
        self.assertEqual(model.generation_config.language, "en")
        self.assertEqual(model.generation_config.task, "transcribe")
        self.assertIsNone(model.generation_config.forced_decoder_ids)
        self.assertEqual(model.config.bos_token_id, 12)


class ResumeReceiptTests(unittest.TestCase):
    def current(self):
        return {
            "dataset": {"trainable_pairs": 5}, "device": "mps", "runtime": {"torch": "2"},
            "training": {"recipe": fit.RECIPE, "profile": "tiny-en", "seed": 42, "precision": "fp32",
                         "gradient_checkpointing": False, "early_stopping_patience": fit.PATIENCE,
                         "minimum_wer_gain": fit.MIN_WER_GAIN},
            "implementation_sha256": {"data.py": "data", "fit.py": "new-fit", "profiles.py": "profiles",
                                      "selection.py": "selection"},
        }

    def legacy(self):
        receipt = self.current()
        receipt["training"] = {"recipe": "whisper-tiny-en-uwb-lora-v1", "seed": 42}
        receipt["implementation_sha256"] = {"data.py": "data", "fit.py": fit.LEGACY_RECIPES[
            "whisper-tiny-en-uwb-lora-v1"]}
        return receipt

    def test_identical_and_v1_tiny_receipts_resume(self):
        self.assertTrue(fit._resumable(self.current(), self.current()))
        self.assertTrue(fit._resumable(self.legacy(), self.current()))

    def test_v1_receipt_still_requires_matching_setup(self):
        for change in (
            lambda r: r["training"].update(seed=7),
            lambda r: r.update(device="cpu"),
            lambda r: r["implementation_sha256"].update({"fit.py": "edited-v1"}),
            lambda r: r["implementation_sha256"].update({"data.py": "other-data"}),
        ):
            saved = self.legacy()
            change(saved)
            self.assertFalse(fit._resumable(saved, self.current()))
        turbo = self.current()
        turbo["training"]["profile"] = "turbo"
        self.assertFalse(fit._resumable(self.legacy(), turbo))


    def test_v2_receipts_from_earlier_equivalent_code_resume(self):
        for old_data in fit.LEGACY_CODE["data.py"]:
            for old_fit in fit.LEGACY_CODE["fit.py"] | {fit.V2_FIT}:
                saved = self.current()
                saved["training"]["recipe"] = fit.V2_RECIPE
                del saved["training"]["early_stopping_patience"], saved["training"]["minimum_wer_gain"]
                del saved["implementation_sha256"]["selection.py"]
                saved["implementation_sha256"].update({"data.py": old_data, "fit.py": old_fit,
                                                       "profiles.py": min(fit.LEGACY_CODE["profiles.py"])})
                self.assertTrue(fit._resumable(saved, self.current()))
            v1 = self.legacy()
            v1["implementation_sha256"]["data.py"] = old_data
            self.assertTrue(fit._resumable(v1, self.current()))

    def test_initial_v3_run_can_resume_with_current_contracts(self):
        saved = self.current()
        saved["implementation_sha256"].update({"data.py": min(fit.LEGACY_CODE["data.py"]),
                                                "fit.py": fit.INITIAL_V3_FIT})
        self.assertTrue(fit._resumable(saved, self.current()))
        saved["implementation_sha256"]["selection.py"] = "edited-selection"
        self.assertFalse(fit._resumable(saved, self.current()))

    def test_legacy_list_excludes_the_current_files(self):
        for name, digests in fit.LEGACY_CODE.items():
            self.assertNotIn(sha256_file(Path(fit.__file__).with_name(name)), digests)

    def test_older_code_still_requires_matching_setup(self):
        old_data = min(fit.LEGACY_CODE["data.py"])
        saved = self.current()
        saved["implementation_sha256"]["data.py"] = old_data
        saved["training"]["seed"] = 7
        self.assertFalse(fit._resumable(saved, self.current()))
        saved = self.current()
        saved["implementation_sha256"]["profiles.py"] = "edited-profiles"
        self.assertFalse(fit._resumable(saved, self.current()))


class CommandLineTests(unittest.TestCase):
    def test_blank_data_root_counts_as_unset(self):
        source = Path(__file__).resolve().parents[1] / "src"
        result = subprocess.run(
            [sys.executable, "-m", "atc_train", "preflight"], capture_output=True, text=True,
            env={**os.environ, "ATC_DATA_ROOT": "", "PYTHONPATH": str(source)},
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Set ATC_DATA_ROOT or pass --data-root", result.stderr)

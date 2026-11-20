import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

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

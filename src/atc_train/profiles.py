"""Pinned Whisper base checkpoints used by the training workflow."""

from dataclasses import dataclass
from pathlib import Path

from atc_input.manifest import sha256_file


@dataclass(frozen=True)
class Profile:
    repo: str
    revision: str
    checksums: dict[str, str]
    cuda_only: bool = False
    language: str | None = None


PROFILES = {
    "tiny-en": Profile("openai/whisper-tiny.en", "87c7102498dcde7456f24cfd30239ca606ed9063", {
        "added_tokens.json": "560be47bea388757f8d4cc185c5d82067426cbb6361e38016dd90ddc01ab203a",
        "config.json": "b5366317df280f79e6cc366f259f379674f81a8721d458acf2e00680ccb10b1d",
        "generation_config.json": "38744c19d5cede6ff4dab5079c6d6ddc02ca726960bbef208fb602ad5a030eab",
        "merges.txt": "1ce1664773c50f3e0cc8842619a93edc4624525b728b188a9e0be33b7726adc5",
        "model.safetensors": "db59695928ded6043adaef491a53ef4e12da9611184d77c53baa691a60b958ad",
        "normalizer.json": "bf1c507dc8724ca9cf9903640dacfb69dae2f00edee4f21ceba106a7392f26dd",
        "preprocessor_config.json": "9b5cd03a36fbb8a627c64d98a5b5b126ead95a77720723944487311f0110b666",
        "special_tokens_map.json": "014f8f802366ed818919550be0ad9e35907327cb9e142e8aaa102420f460bda8",
        "tokenizer.json": "5eb60cec1e77aeeb6869a2bb5a8e01a84c3fe5d072d75369343021fe6f5310d0",
        "tokenizer_config.json": "14f84bdf4b9ecdbd4738ddc81c17a1baedfc02bb93c6e049c951e15a1b40b70d",
        "vocab.json": "3ba3c3109ff33976c4bd966589c11ee14fcaa1f4c9e5e154c2ed7f99d80709e7",
    }),
    "turbo": Profile("openai/whisper-large-v3-turbo", "41f01f3fe87f28c78e2fbf8b568835947dd65ed9", {
        "added_tokens.json": "3c51f66c4c21f9e126970078f11ae77a78c74aee8df606ee9daba86e467108e0",
        "config.json": "c5b526b3e3cd64cd8940dabb45e8ba726629e22d8ed389c29b552f9140daf04a",
        "generation_config.json": "cce11bfe3aaa6ae9e072ea2637caaec8795e68d9b67e655a5af16ee509681a4c",
        "merges.txt": "2df2990a395e35e8dfbc7511e08c12d56018d8d04691e0133e5d63b21e154dc6",
        "model.safetensors": "542566a422ae4f3fd23f1ba11add198fca01bbf82e66e6a2857b3f608b1eb9d1",
        "normalizer.json": "bf1c507dc8724ca9cf9903640dacfb69dae2f00edee4f21ceba106a7392f26dd",
        "preprocessor_config.json": "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711",
        "special_tokens_map.json": "baea4ea09372eb4fca86b4e4346139fd73cb807d5087e9de0948e971739c3e74",
        "tokenizer.json": "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd",
        "tokenizer_config.json": "844b642c73a91359722f47b35705f7174686df33d252695d8572cf9ac03a6389",
        "vocab.json": "e2aa043ef015641d363d8288e7c241c85e36a5c761fb303598e0710233344387",
    }, cuda_only=True, language="en"),
}


def verified_model(profile: Profile, directory: Path) -> Path:
    model = directory.expanduser().resolve(strict=True)
    for name, checksum in profile.checksums.items():
        if not (model / name).is_file():
            raise ValueError(f"Missing pinned model file: {name}. Run atc-train fetch-model first")
        if sha256_file(model / name) != checksum:
            raise ValueError(f"Pinned model checksum changed: {name}. Use a fresh model directory")
    return model


def fetch_model(profile: Profile, directory: Path) -> dict:
    directory = directory.expanduser().resolve()
    if not all((directory / name).is_file() for name in profile.checksums):
        try:
            from huggingface_hub import snapshot_download
        except ImportError as error:
            raise ValueError("Install this checkout with the [train] extra before downloading a model") from error
        snapshot_download(repo_id=profile.repo, revision=profile.revision,
                          allow_patterns=list(profile.checksums), local_dir=directory)
    verified_model(profile, directory)
    return {"base_model": profile.repo, "revision": profile.revision, "model_dir": str(directory),
            "verified_files": len(profile.checksums)}


def precision_for(profile: Profile, requested: str, *, cuda: bool, bf16: bool) -> str:
    if profile.cuda_only and not cuda:
        raise ValueError("The Turbo training profile requires a CUDA GPU")
    if requested == "auto":
        return ("bf16" if bf16 else "fp16") if profile.cuda_only else "fp32"
    if requested in {"bf16", "fp16"} and not cuda:
        raise ValueError("Mixed precision is supported only on CUDA in this workflow")
    if requested == "bf16" and not bf16:
        raise ValueError("This GPU does not support BF16; choose auto, fp16, or fp32")
    return requested

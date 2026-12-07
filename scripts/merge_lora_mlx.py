#!/usr/bin/env python3
"""Merge a PEFT LoRA adapter for Whisper into an fp16 MLX Whisper model, using MLX only.

    python scripts/merge_lora_mlx.py --base <mlx model dir> --adapter <peft adapter dir> --out <dir>

W' = W + (alpha / r) * B @ A for every adapted linear layer. Hugging Face names are mapped to
mlx-whisper names (the same mapping as the adapter author's to_mlx.py). Every adapter pair must
land on an existing tensor of the right shape, or nothing is written. A receipt records the
checksums of the inputs and the output, so the app's recognizer registry can verify the files.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import mlx.core as mx


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def mlx_key(hf: str) -> str:
    k = hf.removeprefix("base_model.model.").removeprefix("model.")
    k = re.sub(r"^(encoder|decoder)\.layers\.", r"\1.blocks.", k)
    k = k.replace(".encoder_attn.", ".cross_attn.").replace(".self_attn.", ".attn.")
    k = k.replace(".fc1.", ".mlp1.").replace(".fc2.", ".mlp2.")
    return (k.replace(".q_proj.", ".query.").replace(".k_proj.", ".key.")
             .replace(".v_proj.", ".value.").replace(".out_proj.", ".out."))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    # Merge on the CPU: the GPU's rounding differs, and only the CPU result reproduces the
    # checksum pinned in the recognizer registry (verified 2026-12-07 with MLX 0.32.4).
    mx.set_default_device(mx.cpu)

    config = json.loads((args.adapter / "adapter_config.json").read_text())
    scale = config["lora_alpha"] / config["r"]
    base_file, adapter_file = args.base / "weights.safetensors", args.adapter / "adapter_model.safetensors"
    weights = mx.load(str(base_file))
    adapter = mx.load(str(adapter_file))

    pairs: dict[str, dict[str, mx.array]] = {}
    for name, value in adapter.items():
        match = re.fullmatch(r"(.+)\.lora_([AB])\.weight", name)
        if not match:
            print(f"unexpected adapter tensor: {name}", file=sys.stderr)
            return 1
        pairs.setdefault(mlx_key(match[1] + ".weight"), {})[match[2]] = value

    problems = []
    for target, pair in pairs.items():
        if set(pair) != {"A", "B"}:
            problems.append(f"{target}: incomplete pair")
        elif target not in weights:
            problems.append(f"{target}: no such tensor in the base model")
        elif tuple(weights[target].shape) != (pair["B"].shape[0], pair["A"].shape[1]):
            problems.append(f"{target}: shape {weights[target].shape} vs {pair['B'].shape[0]}x{pair['A'].shape[1]}")
    if problems:
        print("\n".join(problems[:20]), file=sys.stderr)
        return 1

    for target, pair in pairs.items():
        base = weights[target]
        delta = scale * (pair["B"].astype(mx.float32) @ pair["A"].astype(mx.float32))
        weights[target] = (base.astype(mx.float32) + delta).astype(base.dtype)
    args.out.mkdir(parents=True, exist_ok=True)
    out_file = args.out / "weights.safetensors"
    mx.save_safetensors(str(out_file), weights)
    (args.out / "config.json").write_text((args.base / "config.json").read_text())
    receipt = {
        "method": "LoRA merge in MLX: W + (alpha/r) * B @ A, fp32 accumulate, cast to base dtype",
        "scale": scale, "adapted_tensors": len(pairs),
        "base": {"path": str(base_file), "sha256": sha256(base_file)},
        "adapter": {"path": str(adapter_file), "sha256": sha256(adapter_file), "config": config},
        "output": {"weights_sha256": sha256(out_file), "config_sha256": sha256(args.out / "config.json")},
    }
    (args.out / "merge_receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"merged {len(pairs)} tensors at scale {scale}; weights {receipt['output']['weights_sha256'][:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

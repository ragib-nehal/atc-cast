"""Quantize a verified MLX Whisper checkpoint for faster app inference.

    .venv/bin/python scripts/quantize_mlx_whisper.py SOURCE_DIR OUTPUT_DIR --bits 8

SOURCE_DIR holds config.json and weights.safetensors (for example the merged
UWB LoRA fp16 conversion). Linear and embedding layers are quantized with
MLX's affine group quantization, as mlx-whisper's loader expects. The output
gets a receipt with the source and output checksums. Measure the result with
scripts/compare_app_models.py before using it in the app.
"""

import argparse
import hashlib
import json
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
from mlx.utils import tree_flatten
from mlx_whisper.load_models import load_model


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bits", type=int, choices=(4, 8), required=True)
    parser.add_argument("--group-size", type=int, default=64)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit(f"{args.output} exists; choose a new directory")
    config = json.loads((args.source / "config.json").read_text())
    if "quantization" in config:
        raise SystemExit("The source is already quantized")

    model = load_model(str(args.source), dtype=mx.float16)
    nn.quantize(model, group_size=args.group_size, bits=args.bits,
                class_predicate=lambda _, m: isinstance(m, (nn.Linear, nn.Embedding))
                and m.weight.shape[-1] % args.group_size == 0)
    args.output.mkdir(parents=True)
    mx.save_safetensors(str(args.output / "weights.safetensors"), dict(tree_flatten(model.parameters())))
    config["quantization"] = {"group_size": args.group_size, "bits": args.bits}
    (args.output / "config.json").write_text(json.dumps(config, indent=4) + "\n")

    source_receipt = args.source / "receipt.json"
    receipt = {
        "model": args.output.name,
        "source": args.source.name,
        "source_files": {name: sha256(args.source / name) for name in ("config.json", "weights.safetensors")},
        "source_receipt": json.loads(source_receipt.read_text()) if source_receipt.is_file() else None,
        "quantization": config["quantization"],
        "software": {"mlx": mx.__version__},
        "files": {name: sha256(args.output / name) for name in ("config.json", "weights.safetensors")},
    }
    (args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt["files"], indent=2))


if __name__ == "__main__":
    main()

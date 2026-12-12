#!/usr/bin/env python3
"""Convert Whisper large-v3-turbo models for faster-whisper (CTranslate2), for the team's server.

    python scripts/convert_ct2_whisper.py --preset us-atc --out "$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-us-atc-v3-ct2-int8"
    python scripts/convert_ct2_whisper.py --preset uwb --adapter "$ATC_DATA_ROOT/05_model_cache/uwb-v0.1-lora-adapter" \\
        --out "$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-uwb-v0.1-ct2-int8"
    python scripts/convert_ct2_whisper.py --preset base --out "$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-ct2-int8"

Presets:
  us-atc  the public US ATC LoRA (Live), downloaded at its pinned revision;
  uwb     the team's Czech UWB-ATCC LoRA (Recordings), read from private project storage and
          checked against the sha256 recorded in docs/reports/whisper-turbo-uwb-v0.1.md;
  base    the untuned model (Recordings' comparison), no adapter.

Needs the [train] and [server] extras (torch, transformers, peft, huggingface-hub, ctranslate2).
Downloads the pinned base model, merges any adapter on the CPU in float32, converts with
ct2-transformers-converter, and writes receipt.json with the sha256 of every input and output
file. Copy the output checksums into the matching RECOGNIZERS entry in src/atc_input/local_asr.py;
the app refuses an entry without them.

Conversion and int8 change the numbers: check quality again on the evaluation clips before a
feed or the recordings page relies on a converted model.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

BASE = "openai/whisper-large-v3-turbo"
BASE_REVISION = "41f01f3fe87f28c78e2fbf8b568835947dd65ed9"
US_ATC = "thomaseibner/whisper-large-v3-turbo-us-atc-v3"
US_ATC_REVISION = "d1ec48290647ea6daf0602c48ef77c7d288d5983"
# The team's adapter (docs/reports/whisper-turbo-uwb-v0.1.md). It is private; only its checksum is public.
UWB_ADAPTER_SHA256 = "91a112fe9250c7afe689f24e2d9d402238077935adbe01f5a26ff9370190dc78"
PRESETS = ("us-atc", "uwb", "base")
# faster-whisper reads these next to model.bin: the tokenizer and the 128-bin mel settings.
COPY_FILES = ("tokenizer.json", "preprocessor_config.json")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--preset", choices=PRESETS, required=True)
    parser.add_argument("--adapter", type=Path, help="The uwb preset's adapter folder (private project storage)")
    parser.add_argument("--out", type=Path, required=True, help="New folder for the converted model")
    parser.add_argument("--quantization", default="int8", choices=["int8", "int8_float32", "float16", "float32"])
    args = parser.parse_args()
    if args.out.exists():
        print(f"{args.out} already exists; choose a new folder", file=sys.stderr)
        return 1
    converter = shutil.which("ct2-transformers-converter")
    if not converter:
        print("ct2-transformers-converter not found: install the [server] extra", file=sys.stderr)
        return 1
    if args.preset == "uwb":
        weights = args.adapter / "adapter_model.safetensors" if args.adapter else None
        if weights is None or not weights.is_file():
            print("The uwb preset needs --adapter, the folder holding adapter_model.safetensors", file=sys.stderr)
            return 1
        if sha256(weights) != UWB_ADAPTER_SHA256:
            print(f"{weights} does not match the recorded adapter checksum", file=sys.stderr)
            return 1

    import torch
    from huggingface_hub import snapshot_download
    from peft import PeftModel
    from transformers import WhisperForConditionalGeneration

    base_dir = Path(snapshot_download(BASE, revision=BASE_REVISION))
    inputs = {f"base/{p.name}": sha256(p) for p in sorted(base_dir.iterdir()) if p.is_file()}
    adapter = None
    if args.preset == "us-atc":
        adapter_dir = Path(snapshot_download(US_ATC, revision=US_ATC_REVISION))
        adapter = {"repo": US_ATC, "revision": US_ATC_REVISION, "license": "MIT"}
    elif args.preset == "uwb":
        adapter_dir = args.adapter
        adapter = {"name": "uwb-v0.1-lora", "source": "private project storage",
                   "report": "docs/reports/whisper-turbo-uwb-v0.1.md"}
    if adapter:
        inputs |= {f"adapter/{p.name}": sha256(p) for p in sorted(adapter_dir.iterdir()) if p.is_file()}

    with tempfile.TemporaryDirectory(prefix="ct2-merge-") as temp:
        model_dir = base_dir
        if adapter:
            model_dir = Path(temp) / "merged"
            model = WhisperForConditionalGeneration.from_pretrained(base_dir, torch_dtype=torch.float32)
            model = PeftModel.from_pretrained(model, adapter_dir).merge_and_unload()
            model.save_pretrained(model_dir, safe_serialization=True)
            for name in (*COPY_FILES, "generation_config.json"):
                if (base_dir / name).is_file():
                    shutil.copy2(base_dir / name, model_dir / name)
        subprocess.run([converter, "--model", str(model_dir), "--output_dir", str(args.out),
                        "--copy_files", *COPY_FILES, "--quantization", args.quantization], check=True)

    outputs = {p.name: sha256(p) for p in sorted(args.out.iterdir()) if p.is_file()}
    receipt = {
        "made_at": datetime.now(timezone.utc).isoformat(),
        "preset": args.preset,
        "base": {"repo": BASE, "revision": BASE_REVISION},
        "adapter": adapter,
        "merge": "peft merge_and_unload, float32, CPU" if adapter else None,
        "quantization": args.quantization,
        "versions": {name: version(name) for name in ("torch", "transformers", "peft", "ctranslate2")},
        "inputs_sha256": inputs,
        "outputs_sha256": outputs,
    }
    (args.out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"outputs_sha256": outputs}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

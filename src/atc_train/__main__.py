"""Verify the frozen training export and fine-tune Whisper locally."""

import argparse
import json
import os
from pathlib import Path

from .data import DEFAULT_PAIRS_DIR, verify_release
from .profiles import PROFILES, fetch_model


def positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Use a positive integer")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    # A blank value, as in .env.example, means the data root is not set.
    parser.add_argument("--data-root", type=Path, default=os.environ.get("ATC_DATA_ROOT") or None)
    parser.add_argument("--pairs-dir", default=DEFAULT_PAIRS_DIR)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight", help="Validate every source pair without loading a model")
    fetch = commands.add_parser("fetch-model", help="Download and verify only the pinned base model files")
    fit = commands.add_parser("fit", help="Train a Whisper LoRA adapter on this machine")
    for command in (fetch, fit):
        command.add_argument("--model", choices=tuple(PROFILES), default="tiny-en")
        command.add_argument("--model-dir", type=Path, required=True)
    fit.add_argument("--run-id", required=True)
    fit.add_argument("--smoke", action="store_true", help="Run two updates and validate on two clips")
    fit.add_argument("--resume", action="store_true", help="Resume this run from its latest checkpoint")
    fit.add_argument("--cpu", action="store_true", help="Use the CPU even if a GPU is available")
    fit.add_argument("--precision", choices=("auto", "fp32", "bf16", "fp16"), default="auto")
    fit.add_argument("--epochs", type=positive, help="Epoch limit (defaults to 3 for Turbo and 1 for tiny.en)")
    fit.add_argument("--batch-size", type=positive, default=1)
    fit.add_argument("--accumulate", type=positive, default=8)
    fit.add_argument("--save-steps", type=positive, default=50)
    fit.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.command != "fetch-model" and args.data_root is None:
        parser.error("Set ATC_DATA_ROOT or pass --data-root")
    if args.command == "fit" and not 0 <= args.seed < 2**32:
        parser.error("Use a seed from 0 through 2^32 - 1")
    try:
        if args.command == "preflight":
            print(json.dumps(verify_release(args.data_root, args.pairs_dir).report, indent=2))
        elif args.command == "fetch-model":
            print(json.dumps(fetch_model(PROFILES[args.model], args.model_dir), indent=2))
        else:
            from .fit import train

            train(args)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        parser.exit(2, f"Training setup failed: {error}\n")


if __name__ == "__main__":
    main()

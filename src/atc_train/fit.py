"""Train and evaluate an offline Whisper tiny.en adapter."""

import fcntl
import hashlib
import json
import math
import os
import random
import re
from importlib.metadata import version
from pathlib import Path

from atc_data.prepare import external_root
from atc_input.manifest import sha256_file

from .data import Pair, read_pcm, verify_release

BASE_MODEL = "openai/whisper-tiny.en"
MODEL_REVISION = "87c7102498dcde7456f24cfd30239ca606ed9063"
MODEL_CHECKSUMS = {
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
}
LEARNING_RATE = 1e-4
LORA = {"r": 8, "lora_alpha": 16, "lora_dropout": 0.05, "target_modules": ["q_proj", "v_proj"]}


def _verified_model(path: Path) -> Path:
    model = path.resolve(strict=True)
    for name, checksum in MODEL_CHECKSUMS.items():
        if sha256_file(model / name) != checksum:
            raise ValueError(f"Pinned model checksum changed: {name}")
    return model


def _write_json(path: Path, data: dict) -> None:
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    pending.chmod(0o600)
    pending.replace(path)


def _selection_digest(pairs: list[Pair]) -> str:
    return hashlib.sha256("\n".join(pair.clip_id for pair in pairs).encode()).hexdigest()


def _edits(ref: list[str], pred: list[str]) -> int:
    previous = list(range(len(pred) + 1))
    for i, expected in enumerate(ref, 1):
        current = [i]
        for j, actual in enumerate(pred, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (expected != actual)))
        previous = current
    return previous[-1]


def _metric(processor, result) -> dict:
    import numpy as np

    labels = np.where(result.label_ids == -100, processor.tokenizer.pad_token_id, result.label_ids)
    predictions = processor.batch_decode(result.predictions, skip_special_tokens=True)
    references = processor.batch_decode(labels, skip_special_tokens=True)
    words = edits = 0
    for reference, prediction in zip(references, predictions, strict=True):
        target = processor.tokenizer.normalize(reference).split()
        guess = processor.tokenizer.normalize(prediction).split()
        edits += _edits(target, guess)
        words += len(target)
    if not words:
        raise ValueError("The validation references produced no words after normalization")
    return {"wer": edits / words, "reference_words": words, "word_edits": edits}


class SpeechBatch:
    def __init__(self, processor, decoder_start_token: int, max_target_positions: int):
        self.processor = processor
        self.decoder_start_token = decoder_start_token
        self.max_target_positions = max_target_positions

    def __call__(self, pairs: list[Pair]) -> dict:
        import numpy as np
        from scipy.signal import resample_poly

        # The frozen release is mono 8 kHz PCM16. Resample only the model input.
        samples = [resample_poly(np.frombuffer(read_pcm(pair), dtype="<i2").astype(np.float32) / 32768, 2, 1)
                   for pair in pairs]
        features = self.processor.feature_extractor(
            samples, sampling_rate=16000, return_attention_mask=True, return_tensors="pt",
        )
        labels = self.processor.tokenizer([pair.text for pair in pairs], padding=True, return_tensors="pt")
        target = labels.input_ids.masked_fill(labels.attention_mask.ne(1), -100)
        if (target[:, 0] == self.decoder_start_token).all():
            target = target[:, 1:]
        if target.shape[1] > self.max_target_positions:
            raise ValueError("Transcript exceeds Whisper's decoder limit")
        return {"input_features": features.input_features, "attention_mask": features.attention_mask, "labels": target}


def _options(args) -> dict:
    return {
        "recipe": "whisper-tiny-en-uwb-lora-v1", "smoke": args.smoke, "seed": args.seed,
        "cpu": args.cpu, "epochs": 1 if args.smoke else args.epochs,
        "batch_size": 1 if args.smoke else args.batch_size,
        "accumulate": 2 if args.smoke else args.accumulate,
        "save_steps": 1 if args.smoke else args.save_steps,
        "max_steps": 2 if args.smoke else -1, "learning_rate": LEARNING_RATE,
        "generation_max_length": 96, "lora": LORA,
    }


def train(args) -> None:
    # Training opens local files only, including the pinned base model.
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
    try:
        from peft import LoraConfig, get_peft_model
        from transformers import Seq2SeqTrainer, Seq2SeqTrainingArguments, WhisperForConditionalGeneration, WhisperProcessor
        from transformers import set_seed
        from transformers.trainer_utils import get_last_checkpoint
    except ImportError as error:
        raise ValueError("Install this checkout with the [train] extra before fine-tuning") from error

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", args.run_id):
        raise ValueError("Use a run ID containing letters, numbers, dots, underscores or hyphens")
    root = external_root(args.data_root)
    run = root / "06_pipeline_runs" / "asr_training" / args.run_id
    if not run.resolve().is_relative_to(root):
        raise ValueError("Training output must stay inside ATC_DATA_ROOT")
    release = verify_release(root, args.pairs_dir)
    model_path = _verified_model(args.model_dir)
    options = _options(args)
    train_set, val_set = release.train, release.validation
    if args.smoke:
        rng = random.Random(args.seed)
        train_set, val_set = rng.sample(train_set, 4), rng.sample(val_set, 2)

    training_args = Seq2SeqTrainingArguments(
        output_dir=str(run / "checkpoints"), num_train_epochs=options["epochs"],
        per_device_train_batch_size=options["batch_size"], per_device_eval_batch_size=options["batch_size"],
        gradient_accumulation_steps=options["accumulate"], learning_rate=LEARNING_RATE,
        max_steps=options["max_steps"], seed=args.seed, data_seed=args.seed, use_cpu=args.cpu,
        save_strategy="steps", save_steps=options["save_steps"], save_total_limit=2,
        logging_steps=1 if args.smoke else 10, logging_first_step=True,
        eval_strategy="no", predict_with_generate=True, generation_max_length=options["generation_max_length"],
        remove_unused_columns=False, label_names=["labels"], dataloader_pin_memory=False,
        report_to=[], push_to_hub=False, dataloader_num_workers=0,
    )
    receipt = {
        "dataset": release.report, "training": options,
        "used_pairs": {"train": len(train_set), "validation": len(val_set)},
        "used_pair_ids_sha256": {"train": _selection_digest(train_set), "validation": _selection_digest(val_set)},
        "base_model": BASE_MODEL, "model_revision": MODEL_REVISION, "model_sha256": MODEL_CHECKSUMS,
        "device": str(training_args.device),
        "implementation_sha256": {name: sha256_file(Path(__file__).with_name(name))
                                  for name in ("data.py", "fit.py")},
        "runtime": {name: version(name) for name in ("torch", "transformers", "peft", "accelerate", "numpy", "scipy")},
    }
    if args.resume and not run.is_dir():
        raise ValueError("The requested run does not exist")
    run.mkdir(mode=0o700, parents=True, exist_ok=args.resume)
    with (run / ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("This run is already active") from error
        checkpoint = None
        if args.resume:
            if json.loads((run / "run.json").read_text()) != receipt:
                raise ValueError("Resume requires the original data, runtime, device and training settings")
            if (run / "metrics.json").exists():
                raise ValueError("This run already finished. Choose a new run ID for another experiment")
            checkpoint = get_last_checkpoint(str(run / "checkpoints"))
            if checkpoint is None:
                raise ValueError("This run has no checkpoint to resume. Choose a new run ID")
        else:
            _write_json(run / "run.json", receipt)

        set_seed(args.seed)
        processor = WhisperProcessor.from_pretrained(model_path, local_files_only=True)
        base = WhisperForConditionalGeneration.from_pretrained(model_path, local_files_only=True)
        # Whisper supplies its own decoder start token and adds the no-timestamps token.
        for config in (base.config, base.generation_config):
            config.bos_token_id = processor.tokenizer.bos_token_id
            config.forced_decoder_ids = None
        model = get_peft_model(base, LoraConfig(revision=MODEL_REVISION, **LORA))
        collate = SpeechBatch(processor, base.config.decoder_start_token_id, base.config.max_target_positions)
        trainer = Seq2SeqTrainer(
            model=model, args=training_args, train_dataset=train_set, eval_dataset=val_set,
            data_collator=collate, processing_class=processor,
            compute_metrics=lambda output: _metric(processor, output),
        )
        baseline_path = run / "baseline.json"
        if checkpoint is None:
            baseline = trainer.evaluate(metric_key_prefix="baseline")
            _write_json(baseline_path, baseline)
        else:
            baseline = json.loads(baseline_path.read_text())
        updates = trainer.train(resume_from_checkpoint=checkpoint)
        final = trainer.evaluate(metric_key_prefix="validation")
        # Trainer may report NaN loss on some device/library combinations.
        if not all(math.isfinite(value) for metrics in (updates.metrics, baseline, final)
                   for value in metrics.values() if type(value) in (float, int)):
            raise ValueError("Non-finite training or evaluation metric. Inspect the run before reusing this adapter")
        trainer.save_model(str(run / "adapter"))
        adapter_config = run / "adapter" / "adapter_config.json"
        portable = json.loads(adapter_config.read_text())
        portable["base_model_name_or_path"] = BASE_MODEL
        _write_json(adapter_config, portable)
        summary = {"optimizer_steps": updates.global_step, "baseline": baseline,
                   "training": updates.metrics, "validation": final}
        _write_json(run / "metrics.json", summary)
        print(json.dumps({"run": str(run), **summary}, indent=2), flush=True)

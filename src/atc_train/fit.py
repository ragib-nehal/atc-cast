"""Train and evaluate an offline Whisper adapter."""

import fcntl
import hashlib
import json
import math
import os
import random
import re
from importlib.metadata import version
from pathlib import Path

from atc_contracts import external_root, sha256_file

from .data import Pair, read_pcm, verify_release
from .profiles import PROFILES, Profile, precision_for, verified_model

LEARNING_RATE = 1e-4
LORA = {"r": 8, "lora_alpha": 16, "lora_dropout": 0.05, "target_modules": ["q_proj", "v_proj"]}
RECIPE = "whisper-uwb-lora-v2"
# Runs started by the v1 tiny.en recipe (fit.py at 61b420d) train identically
# under the tiny-en profile in fp32 without gradient checkpointing.
LEGACY_RECIPES = {"whisper-tiny-en-uwb-lora-v1": "d14a9acdd41d6969abd1eea22795c85ce385cc9b6d5ef4633a35e0c1b291c645"}
# Earlier files that train identically to the current ones:
# - data.py 13d8ac95 held the uwb-v0.1 values now in data/manifests/releases.
# - fit.py 6fae0729 (f4f52e9) and a41c53af (5fb439e) differed only in how
#   resume compares receipts.
# - data.py 4a800dca, fit.py 3699b641 and profiles.py 9922f539 (5f1e9f1)
#   imported the same helpers from atc_input and atc_data before atc_contracts.
LEGACY_CODE = {
    "data.py": {"13d8ac958fbf1fa26a233068738dad086b14092228af36a16484569e20155631",
                "4a800dcaa98f13e201ff1e26f35d5438cfcb4a0d66501b7f259904ec40cb562f"},
    "fit.py": {"6fae0729c1ecc2686a3cd18eb5fedfc690f43e7a245d1b03c3c86cbb80e3b9fb",
               "a41c53afd6af7d6f431303d58f4320d05a68dcd8e22499a4162823ba6ef25c0f",
               "3699b6415d8518cbf8b04ee69f74c70590b34e54bcb311ddf90cb3d1a1d7529a"},
    "profiles.py": {"9922f539d7a813ec7b36f4953f7d3a89ea10ba2d3fa8993d637d1b5cfc0ef54b"},
}


def _resumable(saved: dict, current: dict) -> bool:
    """Return whether a saved run receipt matches the current setup."""
    implementation = saved.get("implementation_sha256", {})
    saved = {**saved, "implementation_sha256": {
        name: current["implementation_sha256"].get(name, digest) if digest in LEGACY_CODE.get(name, ()) else digest
        for name, digest in implementation.items()}}
    if saved == current:
        return True
    training = saved.get("training", {})
    implementation = saved.get("implementation_sha256", {})
    legacy_fit = LEGACY_RECIPES.get(training.get("recipe"))
    if legacy_fit is None or set(implementation) != {"data.py", "fit.py"} or implementation["fit.py"] != legacy_fit:
        return False
    upgraded = {**saved, "implementation_sha256": {**implementation, **{
        name: current["implementation_sha256"][name] for name in ("fit.py", "profiles.py")}}}
    upgraded["training"] = {**training, "recipe": RECIPE, "profile": "tiny-en",
                            "precision": "fp32", "gradient_checkpointing": False}
    return upgraded == current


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


def configure_decoder(profile: Profile, processor, model) -> None:
    for config in (model.config, model.generation_config):
        config.bos_token_id = processor.tokenizer.bos_token_id
        config.forced_decoder_ids = None
    if profile.language is not None:
        processor.tokenizer.set_prefix_tokens(language=profile.language, task="transcribe")
        model.generation_config.language = profile.language
        model.generation_config.task = "transcribe"


def _evaluate(trainer, processor, pairs: list[Pair], run: Path, prefix: str) -> dict:
    result = trainer.predict(pairs, metric_key_prefix=prefix)
    hypotheses = processor.batch_decode(result.predictions, skip_special_tokens=True)
    path = run / f"{prefix}_predictions.jsonl"
    pending = path.with_suffix(".tmp")
    with pending.open("w", encoding="utf-8") as stream:
        for pair, hypothesis in zip(pairs, hypotheses, strict=True):
            stream.write(json.dumps({"clip_id": pair.clip_id, "transcript": hypothesis}, ensure_ascii=False) + "\n")
    pending.chmod(0o600)
    pending.replace(path)
    return result.metrics


def _options(args, precision: str, checkpointing: bool) -> dict:
    return {
        "recipe": RECIPE, "profile": args.model, "smoke": args.smoke, "seed": args.seed,
        "cpu": args.cpu, "epochs": 1 if args.smoke else args.epochs,
        "batch_size": 1 if args.smoke else args.batch_size,
        "accumulate": 2 if args.smoke else args.accumulate,
        "save_steps": 1 if args.smoke else args.save_steps,
        "max_steps": 2 if args.smoke else -1, "learning_rate": LEARNING_RATE,
        "generation_max_length": 96, "lora": LORA, "precision": precision,
        "gradient_checkpointing": checkpointing,
    }


def train(args) -> None:
    # Training opens local files only, including the pinned base model.
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
    try:
        import torch
        from peft import LoraConfig, get_peft_model
        from transformers import Seq2SeqTrainer, Seq2SeqTrainingArguments, WhisperForConditionalGeneration, WhisperProcessor
        from transformers import set_seed
        from transformers.trainer_utils import get_last_checkpoint
    except ImportError as error:
        raise ValueError("Install this checkout with the [train] extra before fine-tuning") from error

    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", args.run_id):
        raise ValueError("Use a run ID containing letters, numbers, dots, underscores or hyphens")
    profile = PROFILES[args.model]
    cuda = not args.cpu and torch.cuda.is_available()
    precision = precision_for(profile, args.precision, cuda=cuda,
                              bf16=cuda and torch.cuda.is_bf16_supported(including_emulation=False))
    if os.environ.get("WORLD_SIZE", "1") != "1" or (cuda and torch.cuda.device_count() != 1):
        raise ValueError("This runner uses one GPU. Set CUDA_VISIBLE_DEVICES to one GPU before launching")
    root = external_root(args.data_root)
    run = root / "06_pipeline_runs" / "asr_training" / args.run_id
    if not run.resolve().is_relative_to(root):
        raise ValueError("Training output must stay inside ATC_DATA_ROOT")
    release = verify_release(root, args.pairs_dir)
    model_path = verified_model(profile, args.model_dir)
    options = _options(args, precision, profile.cuda_only)
    train_set, val_set = release.train, release.validation
    if args.smoke:
        rng = random.Random(args.seed)
        train_set, val_set = rng.sample(train_set, 4), rng.sample(val_set, 2)

    training_args = Seq2SeqTrainingArguments(
        output_dir=str(run / "checkpoints"), num_train_epochs=options["epochs"],
        per_device_train_batch_size=options["batch_size"], per_device_eval_batch_size=options["batch_size"],
        gradient_accumulation_steps=options["accumulate"], learning_rate=LEARNING_RATE,
        max_steps=options["max_steps"], seed=args.seed, data_seed=args.seed, use_cpu=args.cpu,
        bf16=precision == "bf16", fp16=precision == "fp16",
        gradient_checkpointing=options["gradient_checkpointing"],
        gradient_checkpointing_kwargs={"use_reentrant": False} if options["gradient_checkpointing"] else None,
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
        "base_model": profile.repo, "model_revision": profile.revision, "model_sha256": profile.checksums,
        "device": str(training_args.device),
        "implementation_sha256": {name: sha256_file(Path(__file__).with_name(name))
                                  for name in ("data.py", "fit.py", "profiles.py")},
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
            saved = json.loads((run / "run.json").read_text())
            if not _resumable(saved, receipt):
                raise ValueError("Resume requires the original data, runtime, device and training settings")
            if saved != receipt:
                # Keep the original receipt and record the code that finished the run.
                _write_json(run / "resume.json", receipt)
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
        configure_decoder(profile, processor, base)
        if options["gradient_checkpointing"]:
            base.config.use_cache = False
        model = get_peft_model(base, LoraConfig(revision=profile.revision, **LORA))
        collate = SpeechBatch(processor, base.config.decoder_start_token_id, base.config.max_target_positions)
        trainer = Seq2SeqTrainer(
            model=model, args=training_args, train_dataset=train_set, eval_dataset=val_set,
            data_collator=collate, processing_class=processor,
            compute_metrics=lambda output: _metric(processor, output),
        )
        baseline_path = run / "baseline.json"
        if checkpoint is None:
            baseline = _evaluate(trainer, processor, val_set, run, "baseline")
            _write_json(baseline_path, baseline)
        else:
            baseline = json.loads(baseline_path.read_text())
        updates = trainer.train(resume_from_checkpoint=checkpoint)
        final = _evaluate(trainer, processor, val_set, run, "validation")
        # Trainer may report NaN loss on some device/library combinations.
        if not all(math.isfinite(value) for metrics in (updates.metrics, baseline, final)
                   for value in metrics.values() if type(value) in (float, int)):
            raise ValueError("Non-finite training or evaluation metric. Inspect the run before reusing this adapter")
        trainer.save_model(str(run / "adapter"))
        adapter_config = run / "adapter" / "adapter_config.json"
        portable = json.loads(adapter_config.read_text())
        portable["base_model_name_or_path"] = profile.repo
        _write_json(adapter_config, portable)
        summary = {"optimizer_steps": updates.global_step, "baseline": baseline,
                   "training": updates.metrics, "validation": final}
        _write_json(run / "metrics.json", summary)
        print(json.dumps({"run": str(run), **summary}, indent=2), flush=True)

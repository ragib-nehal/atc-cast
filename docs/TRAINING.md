# Fine-tune Whisper on the ATC recordings

Use the UWB-ATCC recordings and their existing source transcripts to fine-tune
speech recognition. The 30-clip listening review measures command extraction
and stays separate from training.

## What goes into training

- **5,218 training pairs**, approximately 4.871 hours of audio.
- **1,835 validation pairs**, approximately 1.755 hours of audio for the before-
  and after-training comparison.
- **375 reserved pairs** from the 32 recording groups represented by the
  annotation pilot and app examples. The final project holdout and upstream
  test data remain outside the training workflow.

The release's pair counts, export hashes and reserved clip IDs live in
[`data/manifests/releases/uwb-v0.1.json`](../data/manifests/releases/uwb-v0.1.json).
The trainer pins that file's checksum, so changing the release means
publishing a new version. The preflight checks the frozen export hashes, recording-group boundaries,
file checksums, WAV headers and durations. Either the local export or the
numbered manifests from the team Drive archives work. The loader resamples
the verified 8 kHz mono WAVs to 16 kHz as they are read. Source audio and
transcript text stay intact.

## Prepare a machine

On Apple Silicon, create an environment with native Python 3.11 or 3.12.
The smoke run used Apple's GPU. The trainer also has a `--cpu` option.

```sh
python3 -m venv .venv-train
. .venv-train/bin/activate
python -m pip install -e '.[train]'

export ATC_DATA_ROOT="/path/to/ATC data"
atc-train preflight
```

By default, preflight reads `02_working/exports/uwb-v0.1/asr` under the data
root. For the Drive copy, extract all four training and both validation
archives into a single directory, set that directory as `ATC_DATA_ROOT`,
and put `--pairs-dir asr` before the command name.

Download only the pinned [Whisper tiny.en checkpoint](https://huggingface.co/openai/whisper-tiny.en/tree/87c7102498dcde7456f24cfd30239ca606ed9063)
and its processor files. Its weight file is about 151 MB. The trainer verifies
every model file and works from local files after the download.

```sh
revision=87c7102498dcde7456f24cfd30239ca606ed9063
model_dir="$ATC_DATA_ROOT/05_model_cache/whisper-tiny.en/$revision"
hf download openai/whisper-tiny.en --revision "$revision" --local-dir "$model_dir" \
  added_tokens.json config.json generation_config.json merges.txt model.safetensors \
  normalizer.json preprocessor_config.json special_tokens_map.json tokenizer.json \
  tokenizer_config.json vocab.json

atc-train fit --model-dir "$model_dir" --run-id whisper-smoke --smoke
```

For the Drive export, use `atc-train --pairs-dir asr fit ...`. The smoke
profile takes two optimizer steps over four training clips and evaluates
two validation clips. It checks that the pipeline runs and saves a usable
adapter. The sample is too small for an accuracy claim.

For the server experiment targeting the app's Whisper Turbo model family,
use the [GPU training guide](GPU_TRAINING.md).

## Run the full experiment

```sh
atc-train fit --model-dir "$model_dir" --run-id whisper-uwb-01
```

The default trains a LoRA adapter for one epoch on tiny.en or up to three
epochs on Turbo, with batch size 1, eight gradient accumulation batches and a
learning rate of 0.0001. The trainer scores
the unadapted model and evaluates the same full validation set after each epoch.
Training stops after two consecutive epochs without a gain of at least 0.5
percentage points in word error rate. Each evaluated epoch retains its adapter
and transcripts. The run's final adapter comes from the epoch with the lowest
validation WER. Two recovery checkpoints are retained. If interrupted after
a checkpoint, run the same command with `--resume`. Use the same training
options, data, software and device. An interruption before the first
checkpoint requires a new run ID.

A tiny.en run started with the earlier `whisper-tiny-en-uwb-lora-v1` recipe
can also resume, because the `tiny-en` profile trains it the same way. Its
original `run.json` is kept, and `resume.json` records the code that
finished it. That run has no `baseline_predictions.jsonl`, because the v1
recipe did not save per-clip transcripts.

Runs started with verified v2 code can reuse their recovery checkpoints with
the original settings. The new selection rule uses validation measurements
from epochs evaluated by v3. Earlier versions recorded only the baseline and
final validation.

Each run writes to `06_pipeline_runs/asr_training/<run-id>/`. The run receipt
records the data and model checksums, software versions, device and training
parameters. The directory also contains the baseline, final validation
metrics, transcripts keyed by validation clip ID, resumable checkpoints
and a standalone LoRA adapter with its processor. The adapter loads with
the same pinned Whisper base checkpoint.

### Training choices

- **Learning rate 0.0001.** This is higher than the 0.00001 often used for
  Whisper because only the LoRA adapter (rank 8 on the attention query and
  value projections) is trained. Small adapters need a larger step than full
  fine-tuning. The base weights stay frozen.
- **Optimizer and loss.** The Hugging Face trainer's default AdamW and
  Whisper's cross-entropy loss on the transcript tokens.
- **Checkpoint selection.** The v3 recipe uses validation WER to compare
  epoch-end adapters. Keep the final holdout closed during selection.
- **GPU memory.** The tiny.en smoke run fits on an Apple Silicon Mac. The
  Turbo profile's GPU memory need is not yet measured; record the peak from
  the first CUDA smoke run on issue #13.

Compare baseline and trained word error rate on the same validation clips.
For app adoption, review errors on callsigns and critical numeric values
separately. The current app uses its existing local speech recognizer until
the experiment has been evaluated.

# Fine-tune Whisper Turbo on a GPU server

The app currently uses a quantized Whisper large-v3-turbo checkpoint. The GPU
recipe fine-tunes the pinned [OpenAI Turbo base checkpoint](https://huggingface.co/openai/whisper-large-v3-turbo/tree/41f01f3fe87f28c78e2fbf8b568835947dd65ed9)
with LoRA. It records the base and tuned transcriptions on the same validation
audio. The current app checkpoint is a separate comparison because it uses
quantized weights and a different runtime.

## Prepare the server

Use a private project machine with one visible NVIDIA CUDA GPU and Python
3.11 or 3.12. Check the GPU, driver, and available space before installing.
Select a CUDA build of PyTorch compatible with the server's driver using
the [PyTorch installation guide](https://pytorch.org/get-started/locally/).
The verified base weights are about 1.62 GB. Allow room for PyTorch, the
audio, and two training checkpoints as well.

For a Pascal GPU, choose a wheel that includes the card's architecture. The
[PyTorch 2.7.1 CUDA 11.8 build](https://pytorch.org/get-started/previous-versions/#v271)
is a starting point. Confirm the card can execute a small CUDA operation on
that wheel before downloading the checkpoint or launching the smoke test.
Start with `--precision fp32` on a TITAN X (Pascal).

```sh
nvidia-smi
df -h .
python3 -m venv .venv-train
. .venv-train/bin/activate
# Install the compatible CUDA build from the PyTorch guide in this environment first.
python -m pip install -e '.[train]'
python -c 'import torch; assert torch.cuda.is_available(), "PyTorch cannot see CUDA"; print(torch.cuda.get_device_name(0))'
```

For a server with several GPUs, select a free GPU by index using
`CUDA_VISIBLE_DEVICES`. Launch a single process on that GPU.

## Prepare the approved audio

Extract the four training and two validation archives from the restricted
team Drive into one private data directory outside the checkout. The
`asr/` folder should contain the numbered training and validation JSONL
files. The original WAV paths in the archives must remain relative to that
same directory. Keep the final holdout and upstream test on their existing
storage. The trainer excludes the 32 recording groups used by the app
examples and annotation pilot from optimization.

```sh
export ATC_DATA_ROOT="/path/to/private/atc-training-data"
atc-train --pairs-dir asr preflight

model_dir="$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo"
atc-train fetch-model --model turbo --model-dir "$model_dir"
```

If the server has the original local export layout, omit `--pairs-dir asr`.
The explicit model download fetches the base model and tokenizer only.
Training reads local audio and model files. Checkpoints and per-clip
transcripts are written within the private data root.

## Smoke test, then train

```sh
export CUDA_VISIBLE_DEVICES=0
atc-train --pairs-dir asr fit --model turbo --model-dir "$model_dir" \
  --run-id turbo-smoke-01 --smoke

atc-train --pairs-dir asr fit --model turbo --model-dir "$model_dir" \
  --run-id turbo-uwb-01 --epochs 3
```

The smoke test exercises baseline inference, two optimizer steps, final
inference, and checkpoint writing. Complete it on the actual GPU before
starting the full run. Watch `nvidia-smi` during the smoke test and record
the GPU model and peak memory on issue #13. The Turbo profile enables gradient checkpointing
and uses BF16 when supported, with FP16 as the fallback. Set
`--precision fp32` if diagnosing mixed-precision instability and the GPU
has room. The initial full run uses batch size 1 and eight accumulation
batches. Evaluation runs after each epoch. Training stops after two
consecutive epochs without a validation WER gain of at least 0.5 percentage
points, or at the configured epoch limit. Recovery checkpoints are saved
every 50 optimizer steps and at epoch boundaries. Every evaluated epoch
retains its own adapter and transcripts under `epochs/`. The exported adapter
uses the lowest validation WER. The critical-field review still determines
whether to promote it into the app. Resume after an interruption by repeating
the original command with `--resume`. The run receipt checks that the setup matches.

## Decide whether the model improved

See the [completed UWB-ATCC v0.1 validation report](../reports/whisper-turbo-uwb-v0.1.md)
for the first full Turbo run and its critical-field comparison.

Use `metrics.json` for word error rate on the same validation set. Join
`baseline_predictions.jsonl` and `validation_predictions.jsonl` by
`clip_id` to inspect both outputs alongside the source transcript. Check
callsigns, altitude and heading values, units, direction, and command
association before promoting the trained model. Use the separate
annotation pilot for listening and app-level checks. Keep the final holdout
closed while selecting the model.

The output is a Turbo LoRA adapter for the exact pinned base model. To use
it in the Mac app, first evaluate the adapter with its base, then merge and
convert the chosen checkpoint to the app's runtime and rerun the app
comparison. The GPU recipe and checkpoint should be treated as experimental
until the comparison is complete.

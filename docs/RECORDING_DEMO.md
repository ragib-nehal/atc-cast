# Run the recorded ATC demo

The local app plays approved recordings, generates a fresh machine transcript,
and explains one supported instruction. The demo reads its audio manifest and
WAV files. The separate reference transcripts are used for review outside the app.

## Setup

Use an Apple Silicon Mac with Python 3.11 or later and FFmpeg on the path.
Extract `uwb-v0.1-recording-demo.zip` from the restricted team dataset folder
into its own directory outside the Git checkout.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e '.[local-asr]'

export ATC_DATA_ROOT="/path/to/extracted/demo"
model_dir="$ATC_DATA_ROOT/05_model_cache/whisper-large-v3-turbo-4bit"
hf download mlx-community/whisper-large-v3-turbo-4bit config.json model.safetensors \
  --revision 0f058d38170d183f9fdee07908f5b515d91793a8 --local-dir "$model_dir"
mv "$model_dir/model.safetensors" "$model_dir/weights.safetensors"

atc-demo --data-root "$ATC_DATA_ROOT" --manifest app/development.jsonl \
  --model-dir "$model_dir"
```

Download and rename the weights once. The server verifies their SHA-256 before
loading the pinned [Whisper checkpoint](https://huggingface.co/mlx-community/whisper-large-v3-turbo-4bit/tree/0f058d38170d183f9fdee07908f5b515d91793a8).
Open `http://127.0.0.1:8765/`, choose a clip, press play, and choose **Transcribe
and explain**. Transcription runs locally. Pick a different `--port` if necessary.

The full local import also works with `--manifest 04_splits/uwb-v0.1/development.jsonl`.
Pass `--clip-id` for each recording to show, in display order. The demo bundle
selects the three clips below. Their selection is qualitative, so it cannot
measure model accuracy.

| Clip | Verified behavior |
| --- | --- |
| `clip_91b57634da687edecab1bdd1` | Explained. The recognized callsign, descent, and flight level agree with the source transcript. |
| `clip_995d08393022b98d172e43ff` | Uncertain. The machine transcription of the heading instruction is incomplete. |
| `clip_c8d562e45a8b9657b6d6f273` | Unsupported. The clip contains a direct-to instruction outside the demo grammar. |

## Scope and outputs

The first rules cover one controller instruction using a compact, uppercase
three-letter callsign designator followed by a number, or that designator
with a final letter. Supported instructions are climb, descend, or maintain
with an explicit flight level or feet, and a fly or turn heading with an
exact value in degrees. Missing details, garbled transcripts, competing
instructions, and unsupported clauses can withhold the explanation. The
prototype's speech thresholds are screening heuristics. A plausible-looking
transcript can still contain a wrong callsign or value.

Each click saves a private JSON run record under `06_pipeline_runs/recording-demo/`,
including the raw model output, clip and manifest hashes, evidence spans, and
status. The browser receives the [result contract](../data/schemas/demo_result.schema.json)
without the additional raw recognizer diagnostics from the stored record.
This is a qualitative educational prototype using recorded clips.

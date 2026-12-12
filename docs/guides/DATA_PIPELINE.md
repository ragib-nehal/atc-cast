# Data intake

The intake code checks local audio and creates versioned manifests for ASR. It
does not download a corpus, run speech recognition, or generate explanations.
Python 3.11 or later is enough; the intake has no third-party dependencies.

## Run it

From the repository root:

```sh
export PYTHONPATH="$PWD/src"
export ATC_DATA_ROOT="/path/to/team/ATC-Plain-English"
python3 -m atc_data init
python3 -m unittest discover -s tests -v
```

`ATC_DATA_ROOT` must be outside this repository and outside any other Git
working tree; intake refuses a data root with a `.git` folder in it or in a
parent folder. Files are read and written as UTF-8 on every platform, so
transcripts keep their diacritics on Windows. These commands use the shell
environment; they do not load `.env` automatically. An editable install with
`python3 -m pip install -e .` also provides the `atc-data` command.

## Record the source review

Copy `data/samples/source_review.example.json` to
`$ATC_DATA_ROOT/00_governance/permissions/uwb_atcc.json`. Complete it after
reviewing the terms for the intended use. Keep the evidence under
`00_governance/source_terms/`, and record its SHA-256 with:

```sh
python3 -c 'import hashlib, pathlib, sys; print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())' \
  "$ATC_DATA_ROOT/00_governance/source_terms/uwb_atcc_terms.txt"
```

The template deliberately starts with unknown permissions. Local preparation
requires `local_research: approved`, a reviewer, review date, attribution,
model-overlap finding, matching source revision, and unchanged evidence.
Team sharing, redistribution, and external processing are separate findings;
an unknown or denied finding does not become approved during intake.

The review is a retained team decision, not a license inferred by the program.
The software checks that the record exists; a person must assess its evidence.
Do not upload audio or transcripts to an API on the basis of local-research
approval. This implementation makes no external-service calls.

## Import the pinned UWB-ATCC release

On November 19, 2026, the project verified [the original LINDAT deposit](https://lindat.mff.cuni.cz/repository/items/9d93d166-c18f-459e-bc3e-d71d89f7adf2)
and [the pinned mirror](https://huggingface.co/datasets/Jzuluaga/uwb_atcc/tree/1e8270beb8c1643c8735dddb7229fffb0e399f74).
Both list [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
Record the review for noncommercial project use before preparing manifests.
Keep the attribution and license with any project copy or adaptation, and
review public demo and external-processing uses separately.

Install the optional Parquet reader in a virtual environment and download
the two training shards. The upstream test shard stays outside this workflow.
Allow at least 2 GB for the shards, extracted WAVs and working files.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -e '.[uwb]'
export ATC_DATA_ROOT="/path/to/team/ATC-Plain-English"
atc-data init
atc-data fetch-uwb
atc-data import-uwb
revision=1e8270beb8c1643c8735dddb7229fffb0e399f74
uwb_work="$ATC_DATA_ROOT/02_working/uwb_atcc/$revision"
atc-data catalog-uwb --revision "$revision" --export "$uwb_work/clips.jsonl" \
  --output "$uwb_work/catalog.csv"
```

The download verifies each shard's published SHA-256 and can be resumed by
rerunning the command. The export checks source IDs, transcripts, and WAV
integrity before publishing files. It preserves the original 8 kHz mono PCM16
audio bytes and source transcript text. `import.json` records counts and
`excluded.jsonl` records the source ID, shard and reason for each rejected row.
The catalog and JSONL export both contain reference text.

The first verified run, `uwb-v0.1`, accepted all 11,291 source rows and
produced 5,593 development, 1,835 validation and 3,863 project holdout
clips across 1,969 groups. The corpus audio and reference text stay
outside Git.

## Prepare a source catalog

Keep the immutable download under `01_source_downloads/<source>/<revision>/`.
Keep a CSV catalog under the external data root, using the exact header in
`data/samples/catalog_header.csv`. The catalog contains references, so it must
not be passed to inference or committed to Git.

| Field | Meaning |
| --- | --- |
| `source_id`, `source_version` | Registry identifier and exact version covered by the review |
| `source_item_id` | Stable identifier from the original source |
| `session_id` | Original recording session, shared by all its segments |
| `audio_relpath` | Mono PCM WAV path relative to `ATC_DATA_ROOT` |
| `language`, `context` | Declared language and recording/phraseology context |
| `speaker_role` | `controller`, `pilot`, `mixed`, `other`, or `unknown` |
| `staged` | Literal `true` or `false` |
| `script_family` | Required for staged recordings; share the value across related scripts and variants |
| `transcript` | Source reference transcript, or empty if unavailable |

No resampling, trimming, or transcript normalization happens during intake.
WAV sample rate and duration are recorded from the file. Compressed formats
and stereo audio need a separate, documented conversion before import.
Byte-identical files are grouped; re-encoded or edited duplicates need the
same session or script-family metadata because their byte hashes differ.

### UWB-ATCC adapter

For a local JSONL export, each row needs the original `id`, unchanged `text`,
and `audio.path` relative to the data root. Audio must already exist as WAV.
The adapter does not execute the dataset's loader script.

```sh
python3 -m atc_data catalog-uwb \
  --export "$ATC_DATA_ROOT/02_working/uwb_export.jsonl" \
  --output "$ATC_DATA_ROOT/02_working/uwb_catalog.csv" \
  --revision FULL_40_CHARACTER_DATASET_COMMIT_SHA
```

It recovers the original recording ID before the segment timestamps. It
maps `_AT` to controller, `_PI` to pilot, and `_PIAT` to mixed, as documented
in the [maintainer card](https://huggingface.co/datasets/Jzuluaga/uwb_atcc).
Those are curated source labels, not predictions. The maintainer's train/test
labels do not establish independence from a pretrained ASR model.

Use the downloaded release above or provide a compatible local export.
Neither route executes the dataset's loader script.

## Build and check manifests

```sh
python3 -m atc_data prepare \
  --catalog "$uwb_work/catalog.csv" \
  --version uwb-v0.1
python3 -m atc_data validate \
  --manifest-dir "$ATC_DATA_ROOT/04_splits/uwb-v0.1"
python3 -m atc_data pilot \
  --manifest "$ATC_DATA_ROOT/04_splits/uwb-v0.1/development.jsonl" \
  --count 30
```

Session groups get deterministic assignments: approximately 50% development,
17% validation, and 33% test. Exact counts depend on group sizes. Duplicate
audio and staged script families connect groups before assignment. A fixed
catalog and seed give the same assignments regardless of row order. Adding
or regrouping source material requires a new manifest version and audit.

### Why clips are grouped

A group is every clip cut from one original recording, plus any byte-identical
audio found elsewhere. Clips are grouped by shared source, not by similar
content: two clips that both say "turn right heading 090" but come from
different recordings stay in separate groups.

Grouping only decides which split a clip lands in. It does not affect
transcription. Each clip is transcribed alone, and the model never sees
its neighbours or its `group_id`.

The purpose is fair testing. Clips from one recording share voices, radio
noise, and callsigns. If the split were random by clip, the model could
train on part of a conversation and be tested on the rest, and its scores
would look better than they really are. Keeping each recording whole means
the holdout measures performance on unheard speakers and sessions.

`group_id` stays on every record so later steps can check it: validation
rejects any group that crosses splits, the app pilot draws from distinct
groups, and `export.json` reports group coverage for each split.

To reserve a demo session, add `--demo-session uwb_atcc:ORIGINAL_SESSION_ID`
when preparing the version. Related duplicates and script families follow
it into the demo split. This reserves clips; it does not grant playback or
redistribution permission. Decide the demo collection before freezing splits.

The output is:

| External path | Contents |
| --- | --- |
| `04_splits/v0.1/<split>.jsonl` | Audio inputs, hashes, role provenance, and permission findings |
| `04_splits/v0.1/intake.json` | Catalog/review hashes, seed, group count, and split counts |
| `03_annotations/v0.1/<split>.jsonl` | Unreviewed source transcripts, separate from inference |

Existing versions are never overwritten. All inputs are checked before the
output directories are created. Validation audits all four splits together
and rechecks audio hashes. The pilot selects controller clips from development
only. It may return fewer than requested and does not inspect references or
decide whether a clip contains altitude/heading commands.

The reference directory is created with owner-only local permissions. Google
Drive and other shared systems need their own ACLs; local modes do not enforce
cloud access. The data owner must restrict source catalogs, source transcripts,
and locked test references as described in [DATA_MANAGEMENT.md](../project/DATA_MANAGEMENT.md).

## Use inputs in ASR

```python
from pathlib import Path
from atc_input import load_manifest, resolve_file

root = Path("/path/to/team/ATC-Plain-English")
clips = load_manifest(root / "04_splits/v0.1/development.jsonl", root,
                      allowed_splits={"development"})
audio = resolve_file(root, clips[0]["audio_relpath"])
```

`atc_input` has no import from data preparation and rejects extra fields,
including reference transcripts. This is an interface boundary, not an OS
sandbox. The ASR process should receive only the approved audio and manifest
paths, with no access to references or the raw source catalog.

Use development clips for the compute trial. Keep raw ASR output and pin
the model revision and decoding configuration.

## Get training pairs and app development inputs

```sh
atc-data export-training --version uwb-v0.1
```

Under `02_working/exports/uwb-v0.1/`:

| Path | Contents |
| --- | --- |
| `asr/train.jsonl` and `asr/validation.jsonl` | Supervised audio and text pairs, with clip ID, group, role, audio checksum, and sample rate |
| `asr/*-excluded.jsonl` | Clip IDs and reasons for rows left out of training or validation |
| `app/development.jsonl` | Up to 30 controller audio records from distinct development groups |
| `annotation/pilot.jsonl` | The corresponding unreviewed source transcripts for annotators |
| `export.json` | Counts, group coverage, and hours by split |

Resolve the `audio` field relative to `ATC_DATA_ROOT`. Keep the source
WAVs at their original rate and resample when loading features if the model
requires it. Training text gets canonical Unicode and whitespace cleanup.
The export preserves case, wording, punctuation, and numbers. It keeps one
pair per identical WAV when the usable text agrees and excludes identical
WAVs with conflicting transcripts. The project holdout and upstream test
stay out of the training and app exports.

The first run produced 5,593 training pairs (5.231 hours) and 1,835
validation pairs (1.755 hours). No rows in those splits needed exclusion.
The 30 app inputs have no reference fields. Use the separate annotation
file to review the source text and label command meaning before evaluating
extraction or explanations.

The [Whisper training workflow](TRAINING.md) checks this frozen export before
fine-tuning. It reserves the recording groups from the annotation pilot and
the three app examples automatically.

## Run the local speech-recognition pilot

The tested setup uses Apple Silicon and MLX. Model setup downloads weights
only. The pilot reads the verified local weights and WAVs, and has no
reference-transcript input.

mlx-whisper decodes audio with the `ffmpeg` command, so install it first.
Without it, every clip fails with `FileNotFoundError`.

```sh
brew install ffmpeg
python3 -m pip install -e '.[local-asr]'
model_dir="$ATC_DATA_ROOT/05_model_cache/whisper-tiny.en-mlx"
hf download mlx-community/whisper-tiny.en-mlx config.json weights.npz \
  --revision 5f4dafbb28e62a53c1b10426ff7eed36ca733bf7 --local-dir "$model_dir"
atc-asr-pilot --data-root "$ATC_DATA_ROOT" \
  --manifest 02_working/exports/uwb-v0.1/app/development.jsonl \
  --model-dir "$model_dir" --run-id uwb-v0.1-whisper-tiny-app
```

If you extracted the app pilot ZIP to a separate data root, use
`--manifest app/development.jsonl`. Read `raw_asr.jsonl` under the run
folder in `06_pipeline_runs/` to join the raw transcripts to clips by
`clip_id`. The record includes model revision, audio checksum, decode
configuration hash, runtime, and status. The app can label the text as
machine output and surface empty or failed results explicitly.

The first ten development clips yielded nine nonempty machine outputs
and one empty output. This is a local compute check. Command accuracy and
model selection still require review against the separate references.

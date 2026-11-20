# ATC Plain English

An uncertainty-aware educational demo that turns approved recorded air-traffic-control transmissions into a machine transcript, structured instructions, and a faithful plain-English explanation. The project is for retrospective learning and research, not operational aviation use.

## Start here

1. Read the durable [product context](PRODUCT.md).
2. Read the detailed [product requirements](docs/ATC_Plain_English_PRD.md).
3. Use the [milestone delivery plan](docs/PROJECT_PLAN.md) to assign the four team members and run phase gates.
4. Review the [resource catalog](docs/RESOURCES.md) before selecting a dataset, model, API, or hosting option.
5. Follow the [data and shared-drive plan](docs/DATA_MANAGEMENT.md) before downloading or labeling audio.
6. Read [AGENTS.md](AGENTS.md) and the nearest nested `AGENTS.md` before using an AI coding agent.

## Repository map

| Path | Purpose |
| --- | --- |
| `docs/` | Product specification, roadmap, research sources, and team decisions |
| `data/` | Tracked manifests, schemas, and only tiny approved samples; large data stays outside Git |
| `notebooks/` | Reproducible exploration and experiments, not the production pipeline |
| `src/` | Product and pipeline code once implementation begins |
| `tests/` | Unit, integration, challenge-suite, and evaluation-boundary tests |
| `reports/` | Versioned report templates and final human-readable findings |

## Data boundary

Large audio, downloaded corpora, model weights, derived features, and run artifacts belong in the team shared drive or an ignored local cache. Git stores manifests, checksums, source and license records, schemas, code, small approved fixtures, and reports. Set local paths through `.env` using `.env.example`; never commit credentials or restricted media.

## Current status

The pinned UWB-ATCC import and training export have run on real audio.
See [the setup and import guide](docs/DATA_PIPELINE.md) for 5,593 training
pairs, 1,835 validation pairs, and a 30-clip development set for the app.

The [local recording demo](docs/RECORDING_DEMO.md) plays the original WAV,
runs local speech recognition, and explains one supported instruction.

The [training guide](docs/TRAINING.md) covers preflight, local Whisper
fine-tuning, validation and resuming a run.

## Develop on this checkout

Set `ATC_DATA_ROOT` and any needed local options from
[`.env.example`](.env.example) in an ignored `.env` file. Keep audio,
model weights and run outputs outside the checkout.

- `./scripts/dev check` verifies the frozen training release.
- `./scripts/dev test` runs the repository tests.
- `./scripts/dev demo` starts the Mac recording demo. Use `--port 8766`
  for a second instance.
- `./scripts/dev train --help` shows the local and CUDA training commands.

The [GPU server guide](docs/GPU_TRAINING.md) covers setup and evaluation
for the Whisper Turbo experiment.

The first phase remains open until the team has verified a usable dataset, its
terms, a compute route, and one clip through the full pipeline and interface.

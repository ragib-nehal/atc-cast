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

Data intake is implemented in Python. Start with [the setup and import guide](docs/DATA_PIPELINE.md)
and [the November 8 handoff](docs/DATA_HANDOFF_2026-11-08.md). The tests use synthetic
audio; a real corpus import and ASR run are still pending.

The first phase remains open until the team has verified a usable dataset, its
terms, a compute route, and one clip through the full pipeline and interface.

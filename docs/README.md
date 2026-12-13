# Documentation index

## Authority order

1. [ATC Plain English PRD](product/ATC_Plain_English_PRD.md) — product intent, functional requirements, metrics, and detailed research basis.
2. [Milestone delivery plan](project/PROJECT_PLAN.md) — how the four-person team reaches the demo through phase gates.
3. [Resource catalog](project/RESOURCES.md) — datasets, models, research, compute, hosting, and domain references.
4. [Data management](project/DATA_MANAGEMENT.md) — shared-drive structure, Git boundary, manifests, access, and lifecycle.

The [milestone execution guides](project/milestones/modeling/README.md) break each milestone into tasks. They add execution detail only; where a guide differs, the delivery plan controls.

The PRD remains the detailed specification. The delivery plan supersedes only the PRD's week-by-week staffing plan where the two differ; it does not relax product safety, evaluation, or permission requirements.

## Layout

| Folder | What's in it |
| --- | --- |
| [`product/`](product/) | [Product context](product/PRODUCT.md), the [design system](product/DESIGN.md), and the [PRD](product/ATC_Plain_English_PRD.md) |
| [`project/`](project/) | The [delivery plan](project/PROJECT_PLAN.md), [resource catalog](project/RESOURCES.md), [data management](project/DATA_MANAGEMENT.md), and [milestone guides](project/milestones/modeling/README.md) |
| [`guides/`](guides/) | How to run and build things (below) |
| [`reference/`](reference/) | The [HTTP API](reference/API.md) and the system design, [local](reference/architecture/README.md) and [hosted](reference/architecture/deployed.md) |
| [`reports/`](reports/README.md) | Versioned findings tied to a manifest and run |
| [`archive/`](archive/README.md) | Finished plans and handoffs, kept for the decisions they record |

## How-to guides

- [Run and present the demo](guides/DEMO.md): models, live feeds, the U.S. tower setup, and the demo-day script.
- [Run the hosted server on the Pi](../deploy/README.md): the Docker setup behind atccast.app.
- [Replay release](guides/REPLAY_RELEASE.md): turn saved runs into a static replay or app bundle.
- [Live data integration](guides/LIVE_DATA_INTEGRATION.md): FAA notices, weather, and the airport catalog, kept local.
- [Data pipeline](guides/DATA_PIPELINE.md): set up, import UWB-ATCC, and build the training export.
- [Training](guides/TRAINING.md): preflight, local Whisper fine-tuning, and resuming a run.
- [GPU training](guides/GPU_TRAINING.md): the Whisper Turbo experiment on a CUDA server.
- [Notebooks](guides/NOTEBOOKS.md): rules for exploratory notebooks.

## Status labels

- **Confirmed:** explicitly agreed or demonstrated.
- **Proposed:** the working default, subject to the named gate.
- **Candidate:** must be tested or reviewed before adoption.
- **Blocked:** cannot be used until the stated issue is resolved.
- **Deferred:** intentionally outside the six-week minimum.

Update a document's date and decision status when evidence changes. Do not erase older findings that explain why a choice was made.

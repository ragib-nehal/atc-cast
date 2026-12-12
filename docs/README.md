# Documentation index

## Authority order

1. [ATC Plain English PRD](ATC_Plain_English_PRD.md) — product intent, functional requirements, metrics, and detailed research basis.
2. [Milestone delivery plan](PROJECT_PLAN.md) — how the four-person team reaches the demo through phase gates.
3. [Resource catalog](RESOURCES.md) — datasets, models, research, compute, hosting, and domain references.
4. [Data management](DATA_MANAGEMENT.md) — shared-drive structure, Git boundary, manifests, access, and lifecycle.

The [milestone execution guides](milestones/modeling/README.md) break each milestone into tasks. They add execution detail only; where a guide differs, the delivery plan controls.

The PRD remains the detailed specification. The delivery plan supersedes only the PRD's week-by-week staffing plan where the two differ; it does not relax product safety, evaluation, or permission requirements.

## How-to guides

- [System design](architecture/README.md): how the app, the local services, local data and external sources connect.
- [Run and present the demo](DEMO.md): models, live feeds, the U.S. tower setup, and the demo-day script.
- [Local HTTP API](API.md): every route the app calls, on both local services and the hosted Pi.
- [Run the hosted server on the Pi](../deploy/README.md): the Docker setup behind atccast.app.
- [Replay release](REPLAY_RELEASE.md): turn saved runs into a static replay or app bundle.
- [Live data integration](LIVE_DATA_INTEGRATION.md): FAA notices, weather, and the airport catalog, kept local.
- [Data pipeline](DATA_PIPELINE.md): set up, import UWB-ATCC, and build the training export.
- [Training](TRAINING.md): preflight, local Whisper fine-tuning, and resuming a run.
- [GPU training](GPU_TRAINING.md): the Whisper Turbo experiment on a CUDA server.

[`archive/`](archive/README.md) keeps finished plans and handoffs for the decisions they record.

## Status labels

- **Confirmed:** explicitly agreed or demonstrated.
- **Proposed:** the working default, subject to the named gate.
- **Candidate:** must be tested or reviewed before adoption.
- **Blocked:** cannot be used until the stated issue is resolved.
- **Deferred:** intentionally outside the six-week minimum.

Update a document's date and decision status when evidence changes. Do not erase older findings that explain why a choice was made.

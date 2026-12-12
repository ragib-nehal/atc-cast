# Manifests

Tracked manifests make external data reproducible without committing the data itself.

- `source_registry.csv` records discovery, review, approval, and overlap status for every candidate source.
- `releases/<version>.json` freezes a training export: pair counts and SHA-256 per split, and the reserved clip IDs held out of training. `atc_train` pins each file's checksum.
- `releases/recordings-replay.json` pins the hosted site's Recordings replay: the Hugging Face dataset commit and SHA-256 of its zip. The Site workflow checks it before deploying (`python -m atc_release.site_replay`).
- A future `clips_<version>.csv` should follow the minimum clip fields in `docs/project/DATA_MANAGEMENT.md`.
- A future `runs_<version>.csv` should identify batch outputs by manifest, model, configuration, pipeline, and environment revisions.

Use stable, lowercase IDs. Append a new version when membership, split, labels, or permissions change; do not silently mutate a manifest used by a report.

# Schemas

`clip_manifest.schema.json` describes one inference input row.
`source_review.schema.json` describes the retained source review.
`reference.schema.json` describes one unreviewed source-transcript record.
`demo_result.schema.json` describes the recording demo’s response and its
local run record. The local run record also retains the raw recognizer output.
The live context work adds two contracts:

- `airport_catalog.schema.json` describes `data/airports.geojson`, keyed by
  the OurAirports `id` at a pinned revision, with `[longitude, latitude]`
  points.
- `aviation_context.schema.json` describes `data/context.json` and the
  `/api/context` response (version 2): advisory and weather layers, each
  `available`, `stale`, or `unavailable`, with a `rejected_count`.

The replay release work (from the `app-demo` branch) adds three more:

- `replay_catalog.schema.json` describes `data/clips.json`, the public
  projection of saved demo runs. It reuses the result schema's shapes and
  withholding rules, including the clause-by-clause `understanding`, and
  allows no private run fields. A test keeps the shared shapes identical to
  `demo_result.schema.json`.
- `release_review.schema.json` describes the private review that the replay
  exporter reads: the audience, the model, one `(clip_id, run_id)` per clip,
  per-source attribution and licence, airport mappings with evidence, and
  public clearances. It stays in the protected data root.
- `release_receipt.schema.json` describes the receipt the bundler writes
  beside a static release.

Synthetic fixtures are in `../samples/app/`. The steps are in
[REPLAY_RELEASE.md](../../docs/guides/REPLAY_RELEASE.md).

The Python intake enforces the input contract without a JSON Schema dependency.

The demo scope is one instruction. Broader command sequences and evaluation
fields will extend the contract as those stages are implemented.

Gold/reference fields use a separate schema and storage path. Inference code must not accept that record type as input.

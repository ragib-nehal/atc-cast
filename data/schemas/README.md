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
  `/api/context` response: advisory, weather, and aircraft layers, each
  `available`, `stale`, or `unavailable`, with a `rejected_count`.

Synthetic fixtures for both are in `../samples/app/`.

The Python intake enforces the input contract without a JSON Schema dependency.

The demo scope is one instruction. Broader command sequences and evaluation
fields will extend the contract as those stages are implemented.

Gold/reference fields use a separate schema and storage path. Inference code must not accept that record type as input.

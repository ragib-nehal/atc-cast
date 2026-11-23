# Schemas

`clip_manifest.schema.json` describes one inference input row.
`source_review.schema.json` describes the retained source review.
`reference.schema.json` describes one unreviewed source-transcript record.
The Python intake enforces the input contract without a JSON Schema dependency.

The full pipeline-result schema is still to be implemented. It must cover the
PRD's output fields, including raw ASR output, model revision, callsign evidence,
ordered commands, validation results, explanations, run identity, and timings.

Gold/reference fields use a separate schema and storage path. Inference code must not accept that record type as input.

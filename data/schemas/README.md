# Schemas

Place machine-readable schemas for manifests, pipeline records, annotations, and evaluation records here once implementation begins.

The first pipeline schema must cover the PRD's minimum record fields, including provenance, raw transcript, ASR revision, curated/predicted role source, callsign evidence, ordered commands, uncertainty signals, validation errors, status, abstention reason, explanation, glossary IDs, pipeline revision, run ID, and timings.

Gold/reference fields use a separate schema and storage path. Inference code must not accept that record type as input.

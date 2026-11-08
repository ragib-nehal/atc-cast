# Source code

The first implementation covers local data intake:

- `atc_data/`: source reviews, catalog conversion, WAV checks, grouping, and reference-file preparation. This is offline data work.
- `atc_input/`: strict audio-manifest reader for inference. It does not import data preparation or accept gold fields.

See [the data guide](../docs/DATA_PIPELINE.md) for commands. Preserve these
responsibility boundaries as the rest of the pipeline is added:

```text
input/          validate manifests, paths, media, and permission status
asr/            pinned transcription adapters and cache identity
extraction/     callsigns, commands, values, units, and associations
normalization/  typed values while retaining original evidence spans
validation/     supported grammar, consistency, uncertainty, and abstention
explanation/    deterministic templates and reviewed glossary lookup
app/            clip selection, replay, provenance, result states, and errors
evaluation/     separate gold-record readers, metrics, slicing, and reports
```

The remaining frameworks are open decisions. Use these modules from notebooks
and application code rather than copying their logic.

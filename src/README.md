# Source code

Implementation has not been selected yet. Preserve these responsibility boundaries when code is added:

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

The exact language and framework are a Phase 1 implementation decision. Do not create parallel notebook-only and application-only versions of the same logic.

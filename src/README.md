# Source code

- `atc_data/`: source reviews, catalog conversion, WAV checks, grouping,
  reference-file preparation and the training export. This is offline data
  work.
- `atc_input/`: the inference side. It holds the strict audio-manifest reader,
  local speech recognition (`local_asr.py`), the explanation rules
  (`explain.py`) and the local demo server with its browser assets
  (`demo.py`, `demo_assets/`). It never imports data preparation or accepts
  gold fields.
- `atc_train/`: preflight for the frozen training release and Whisper LoRA
  fitting (`data.py`, `fit.py`, `profiles.py`).

`atc_data` and `atc_train` currently import the shared path and checksum
helpers from `atc_input.manifest`. Repo audit step 3 moves those helpers
into their own package.

See [the data guide](../docs/DATA_PIPELINE.md) and the
[training guide](../docs/TRAINING.md) for commands. Preserve these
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

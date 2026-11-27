# Source code

- `atc_contracts/`: code every package shares. It holds the audio-manifest
  schema and reader (`manifest.py`), safe path resolution under the data root,
  file checksums, identifier checks and the JSON Lines writer (`files.py`). It
  imports only the standard library and never reads gold fields.
- `atc_data/`: source reviews, catalog conversion, WAV checks, grouping,
  reference-file preparation and the training export. This is offline data
  work.
- `atc_input/`: the inference side. It holds local speech recognition
  (`local_asr.py`), the explanation rules (`explain.py`) and the local demo
  server with its browser assets (`demo.py`, `demo_assets/`). It never
  imports data preparation or accepts gold fields. `atc_input.manifest`
  re-exports the manifest reader from `atc_contracts` for now; import from
  `atc_contracts` in new code.
- `atc_train/`: preflight for the frozen training release and Whisper LoRA
  fitting (`data.py`, `fit.py`, `profiles.py`).

`atc_data`, `atc_input` and `atc_train` all depend on `atc_contracts`, and
none of them depend on each other.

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

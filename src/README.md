# Source code

- `atc_contracts/`: code every package shares. It holds the audio-manifest
  schema and reader (`manifest.py`), safe path resolution under the data root,
  file checksums, identifier checks and the JSON Lines writer (`files.py`). It
  imports only the standard library and never reads gold fields.
- `atc_data/`: offline data work. Intake runs in stages: source permission
  review (`review.py`), WAV checks (`audio.py`), split assignment by
  recording group (`splits.py`), and `prepare.py`, which reads the catalog
  and writes the versioned manifests and separate reference files. UWB
  conversion (`uwb.py`, `uwb_source.py`) and the training export
  (`training.py`) build on them.
- `atc_input/`: the inference side. It holds local speech recognition
  (`local_asr.py`) and the explanation rules (`explain.py`). The demo has
  three layers: `app.py` transcribes, explains and saves a clip with no web
  dependency, `web.py` serves it over loopback HTTP with the browser assets
  in `demo_assets/`, and `demo.py` is the `atc-demo` command. It never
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

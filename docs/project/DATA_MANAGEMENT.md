# Data and Shared-Drive Plan

**Updated:** November 5, 2026  
**Storage decision:** Large, restricted, or generated files live in the team shared drive; Git contains reproducible pointers and small approved fixtures.

## 1. Storage boundary

### Track in Git

- Source registry and retrieval metadata.
- Versioned clip manifests, schemas, and split assignments that do not expose restricted content.
- Checksums, stable source identifiers, annotations when the terms permit them, and provenance records.
- Code, configuration, tests, tiny synthetic or explicitly redistributable fixtures, and human-readable reports.
- Setup instructions and `.env.example`, never the actual `.env`.

### Keep outside Git

- Downloaded corpus audio, ordinary team recordings, restricted transcripts, and bulk annotations whose redistribution is unclear.
- Model weights, features, checkpoints, caches, generated audio, and run artifacts.
- Credentials, access tokens, private drive links, participant contact information, and signed agreements.
- Any file whose terms have not yet been reviewed.

The local application reads the external root from `ATC_DATA_ROOT` and writes generated files under `ATC_ARTIFACT_ROOT`. A local directory or symlink may be placed at `data/local/`; Git ignores it.

## 2. Shared-drive layout

Create one team-controlled shared folder with this structure:

```text
ATC-Plain-English/
├── 00_governance/
│   ├── source_terms/
│   ├── permissions/
│   ├── participant_agreements/
│   └── access_log/
├── 01_source_downloads/
│   └── <source_id>/<source_version>/
├── 02_working/
│   ├── clips/
│   ├── transcripts_raw/
│   └── derived_features/
├── 03_annotations/
│   └── <annotation_version>/
├── 04_splits/
│   └── <manifest_version>/
├── 05_model_cache/
│   └── <model_id>/<revision>/
├── 06_pipeline_runs/
│   └── <run_id>/
├── 07_demo_release/
│   └── <release_id>/
└── 99_quarantine/
```

`01_source_downloads` is immutable: never edit source files in place. Put files with unknown terms, broken provenance, or suspected duplication in `99_quarantine` until reviewed.

## 3. Access model

| Area | Default access | Notes |
| --- | --- | --- |
| Governance and signed agreements | Team lead plus the member responsible for data | Keep participant identity separate from clip identifiers |
| Source downloads and working data | Four team members only | No link-public sharing |
| Locked test references | Member A plus one assigned reviewer until Phase 4 | Other members receive only inference inputs before the freeze opens |
| Model cache and pipeline runs | Four team members | Store no credentials inside run folders |
| Demo release | Four team members; broader sharing only after review | Include only redistributable or explicitly permitted assets |

Use individual accounts, not a shared password. Remove access when a member leaves the project. Do not copy restricted files into personal public folders.

## 4. Data lifecycle

1. **Register:** add the candidate to `data/manifests/source_registry.csv` before download.
2. **Review:** retain terms, permission, retrieval date, intended uses, attribution, redistribution, and external-processing findings in `00_governance`.
3. **Acquire:** download once into a versioned source folder; record file count, total bytes, and SHA-256 inventory.
4. **Inspect:** quarantine malformed, duplicate, or untraceable files; never silently repair the immutable source copy.
5. **Clip and label:** derive clips in `02_working`; use stable IDs that do not embed personal information.
6. **Split:** group by original recording/session before clipping variants or augmentation; keep related material in one split.
7. **Run:** identify every output by source manifest, model revision, configuration hash, pipeline revision, and run ID.
8. **Release:** copy only reviewed demo assets and their manifest into `07_demo_release`.
9. **Retain or remove:** at handoff, document which files must be deleted, archived, or access-restricted under the source terms.

## 5. Required registries

### Source registry

The tracked `data/manifests/source_registry.csv` is the team index. The evidence itself may remain private in the drive. No source is approved while its required fields are unknown.

### Clip manifest

The first implementation version should include at least:

```text
clip_id, source_id, source_version, source_item_id, session_id,
audio_relpath, sha256, duration_s, language, context, speaker_role,
role_source, split, permission_status, redistribution_status,
external_processing_status, staged, manifest_version
```

Paths are relative to `ATC_DATA_ROOT`; never commit a member's absolute path or a private sharing URL.

### Run manifest

Each batch or demo cache records:

```text
run_id, created_at, clip_manifest_version, pipeline_revision,
model_id, model_revision, decoding_config_hash, environment_lock_hash,
input_count, success_count, failure_count, output_relpath
```

## 6. Split and leakage controls

- Split by original recording session before creating clips, augmentations, or generated variants.
- Keep duplicates, adjacent segments, the same staged script family, and augmented copies together.
- Hold out speakers when stable identifiers make that feasible.
- Keep gold transcripts and labels in a separate evaluation record that the inference code cannot load.
- Do not use final-test clips in prompts, examples, rules, thresholds, demos, screenshots, or manual debugging.
- Record known or unresolved pretraining overlap. A new random split cannot undo pretrained exposure.
- Demo clips are separate from the quantitative test set.

## 7. External services

Before uploading any audio or transcript to an API or hosted notebook, record all three approvals:

1. The source terms permit third-party processing.
2. The provider's current data-use and retention terms are acceptable.
3. The team has approved the exact service and account.

If any answer is unknown, process locally or in the approved team notebook environment without external API transfer. Never place tokens in notebooks or committed configuration.

## 8. Backup and recovery

- Keep the immutable source inventory and governance evidence in the shared drive's retained history.
- Export versioned manifests and annotations to a second team-controlled backup at each phase gate if the source terms permit it.
- Cache demo outputs with hashes so the release works during a compute outage.
- Test restoration of one source record, one annotation batch, and one pipeline run before Phase 4.
- Do not assume Drive sync alone protects against accidental deletion or a bad overwrite.

## 9. Release review

Before sharing the demo beyond the four-person team, confirm:

- [ ] Every media file has a source and release permission status.
- [ ] Required attribution is visible in the appropriate place.
- [ ] No test-only, restricted, or participant-identifying material is included.
- [ ] Cached outputs are labeled and traceable to a run.
- [ ] The limitations and non-operational-use statement travel with the demo.
- [ ] The release manifest and checksums match the actual bundle.

# Data guidance for agents

- Never download corpora, audio, or model weights into the repository.
- Treat `manifests/source_registry.csv` as an index, not proof of permission; evidence belongs in the protected shared drive.
- Use paths relative to `ATC_DATA_ROOT`; never write a personal absolute path or private sharing URL into a tracked file.
- Keep source downloads immutable and put uncertain material in quarantine.
- Use SHA-256 for source and clip integrity records.
- Split by original session before clipping, augmentation, or staged variants.
- Keep references/gold labels physically and logically separate from inference inputs.
- Do not inspect or modify locked test content before the Phase 4 gate.
- Only add fixtures to `samples/` when they are synthetic or explicitly redistributable and their provenance is documented.
- Update `docs/project/RESOURCES.md` when a source's decision, terms, or known overlap changes.

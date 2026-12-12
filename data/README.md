# Data directory

This directory is the tracked control plane for data, not the corpus store.

```text
data/
├── AGENTS.md
├── manifests/        # Source registry and future versioned clip/run manifests
├── schemas/          # Machine-readable and documented record contracts
├── samples/          # Tiny synthetic or explicitly redistributable test fixtures only
└── local/            # Optional ignored local mount/symlink to ATC_DATA_ROOT
```

Large audio, downloaded datasets, model weights, bulk derived files, and restricted records belong in the shared-drive structure defined by [docs/project/DATA_MANAGEMENT.md](../docs/project/DATA_MANAGEMENT.md). Do not copy them into Git and rely on `.gitignore` as the permission control; review the source first.

Before using a new source:

1. Add or update its row in `manifests/source_registry.csv`.
2. Store the actual terms or permission evidence in the restricted governance folder.
3. Record a version and SHA-256 inventory.
4. Confirm local research, team sharing, demo redistribution, and external API processing separately.
5. Assign stable IDs and split by original recording/session before deriving clips.

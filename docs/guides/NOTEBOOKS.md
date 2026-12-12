# Notebooks

Use notebooks for data inspection, the 30-clip annotation pilot, model comparison, and error analysis. A notebook is not the production pipeline or the only copy of an important result. A notebook worth sharing goes in a `notebooks/` folder at the repository root, following the rules below.

- Read inputs through `ATC_DATA_ROOT` and write generated outputs through `ATC_ARTIFACT_ROOT`.
- Never embed tokens, private sharing links, or member-specific absolute paths.
- Pin model/dataset revisions and record parameters near the executed output.
- Move reusable logic into `src/` and cover it with tests.
- Export decision-driving metrics to a versioned report tied to a manifest and run ID.
- Clear restricted media and large cell outputs before committing.

The supplied community Whisper fine-tuning Colab is cataloged as reference-only in `docs/project/RESOURCES.md`; it is not a required project notebook.

# Tests and evaluation boundaries

Run the tests from the repo root:

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

They create temporary tones and invented references. No corpus or model
download is needed.

| File | Covers |
| --- | --- |
| `test_leakage_boundary.py` | Gold/inference separation, grouped splits and the locked holdout. Changes here need a review against issue #12. |
| `test_intake_manifest.py` | The inference manifest contract: paths, checksums, field types |
| `test_intake_prepare.py` | Source review, WAV checks, versioning, training text, UWB conversion |
| `test_intake_cli.py` | The `atc-data` command line, including UTF-8 handling |
| `test_demo.py`, `test_demo_layers.py` | The demo's application layer and its independence from the web server |
| `test_schemas.py` | Every schema in `data/schemas/` against the records the code writes |
| `test_import_towers.py` | The tower map importer keeps civil and joint-use towers and drops military-only fields |
| `test_build_land_dots.py` | The dotted globe's land points: even spacing, land only, holes left out |
| `test_airport_catalog.py` | The airport catalog builder: pinned input hash, U.S. filtering, and distinct IDs when codes collide |
| `test_context_api.py` | The live context service with stand-in providers and a controllable clock: one shared refresh, per-provider intervals, Retry-After with last-good data, independent layers, the NYC-only region, loopback host names, and the allowed origin |
| `test_context_snapshots.py` | Provider parsers and the snapshot command: null unknowns, rejected counts, unique airport joins, and `available` versus `unavailable` |
| `test_contracts.py` | `atc_contracts` imports and helpers |
| `test_explain.py` | Explanation rules and abstention |
| `test_training_*.py`, `test_uwb_source.py` | Training release, resume receipts, UWB source checks (needs the `uwb` extra) |

The ATCCast frontend has its own `node --test` suite
(`npm --prefix src/frontend/flightradar_test test`).

`intake_fixture.py` builds the shared synthetic data root. `schema_check.py`
is the tests' name for `atc_contracts.schema`, a small JSON Schema checker that
fails on any keyword it does not implement, so the schemas need no extra
dependency.

The test suite should grow with the four phases:

- **Unit:** number normalization, command association, source spans, templates, reason codes, and manifest validation.
- **Integration:** one clip through every pipeline stage; cached/fresh/corrected separation; app state consistency.
- **Challenge:** wrong-number substitutions, negation, corrections, multiple commands, readbacks, missing callsigns, silence, overlapping speech, and mixed supported/unsupported clauses.
- **Leakage:** inference cannot access gold fields; grouped splits keep related media together; final-test IDs are absent from development/demo inputs.
- **Evaluation:** exact command tuples, fidelity, coverage, correct yield, rejection handling, and per-slice reporting.

Synthetic challenge tests are behavioral regressions, not real-audio performance evidence.

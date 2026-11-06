# Tests and evaluation boundaries

The test suite should grow with the four phases:

- **Unit:** number normalization, command association, source spans, templates, reason codes, and manifest validation.
- **Integration:** one clip through every pipeline stage; cached/fresh/corrected separation; app state consistency.
- **Challenge:** wrong-number substitutions, negation, corrections, multiple commands, readbacks, missing callsigns, silence, overlapping speech, and mixed supported/unsupported clauses.
- **Leakage:** inference cannot access gold fields; grouped splits keep related media together; final-test IDs are absent from development/demo inputs.
- **Evaluation:** exact command tuples, fidelity, coverage, correct yield, rejection handling, and per-slice reporting.

Synthetic challenge tests are behavioral regressions, not real-audio performance evidence.

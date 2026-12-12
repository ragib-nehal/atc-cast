# M5: Method and Uncertainty-Policy Selection

**Phase:** 3 — Evidence and integrated beta  
**Target timing:** Week 3  
**Original authority:** [PROJECT_PLAN.md](../../../PROJECT_PLAN.md#m5-method-and-uncertainty-policy-selection)

## Objective

Choose the extraction, explanation, and uncertainty methods using development
and validation evidence, then freeze what will face the locked test.

## Prerequisites

- Phase 2 has passed or has a documented reduced-scope decision.
- Development and validation assignments are stable.
- The deterministic baseline and evaluation harness are reproducible.
- The locked test remains uninspected.

## Work to complete

### 1. Finish evidence needed for selection

- [ ] Complete prioritized labels and adjudication.
- [ ] Report by command family, role, audio quality, and command count.
- [ ] Compare eligible ASR candidates using downstream critical fields.
- [ ] Measure gold-transcript versus ASR-input error propagation.
- [ ] Compare the rules baseline with at most one learned or constrained
      extractor if capacity allows.

### 2. Select and document the policy

- [ ] Tune thresholds and abstention rules using validation data only.
- [ ] Evaluate fidelity, coverage, correct yield, critical errors, and rejection
      behavior together.
- [ ] Review failures involving wrong numbers, missing callsigns, unsupported
      clauses, corrections, and command association.
- [ ] Select one extraction approach, one explanation approach, and one
      uncertainty policy.
- [ ] Document rejected alternatives and why they were not selected.

### 3. Freeze the evaluation configuration

- [ ] Pin model and dataset revisions, normalization rules, decoding settings,
      thresholds, dependencies, and pipeline revision.
- [ ] Record configuration and environment hashes.
- [ ] Freeze the feature scope and final-evaluation procedure.
- [ ] Confirm no final-test result has been viewed.

## Lane responsibilities

| Lane | Required contribution |
| --- | --- |
| A — Data/evaluation | Finish labels, adjudication, and sliced reporting. |
| B — Audio/ASR | Compare downstream ASR effects and error propagation. |
| C — Extraction/explanation | Compare methods and tune the validation-only uncertainty policy. |
| D — App/integration | Add error inspection and stable integration for the selected pipeline. |

## Minimum completion requirements

- [ ] The prioritized corpus labels are complete enough for the chosen scope.
- [ ] Method selection uses development/validation evidence only.
- [ ] One extraction approach, explanation approach, and uncertainty policy are
      selected and justified.
- [ ] The full pipeline configuration is frozen and reproducible.
- [ ] The locked test remains unopened.

## Required evidence

- Method-selection note.
- Validation metrics and slice results.
- Error taxonomy and representative failures.
- Frozen configuration record.
- Rejected-alternative rationale.
- Signed confirmation of locked-test integrity.

## Reduced-scope path

Use the deterministic rules and template baseline. Skip learned extraction,
language-model paraphrasing, and automatic role prediction. Preserve the
validation-based uncertainty policy and frozen evaluation discipline.

## Handoff to M6

Provide the frozen pipeline, exact P0 behavior, challenge cases, known failures,
cached-output procedure, and remaining integration issues.


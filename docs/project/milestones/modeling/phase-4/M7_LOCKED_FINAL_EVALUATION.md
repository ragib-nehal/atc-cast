# M7: Locked Final Evaluation

**Phase:** 4 — Locked evaluation and release  
**Target timing:** Week 5  
**Original authority:** [PROJECT_PLAN.md](../../../PROJECT_PLAN.md#m7-locked-final-evaluation)

## Objective

Run the frozen pipeline once on the locked test, adjudicate the outputs, and
report the results honestly whether or not proposed targets are met.

## Prerequisites

- Phase 3 is complete and the pipeline configuration is frozen.
- Locked-test access is limited to the designated data owner and reviewer.
- The immutable run procedure and report-generation command are ready.
- Demo clips are separate from the final quantitative test.

## Work to complete

### 1. Open and run the locked evaluation

- [ ] Record the test manifest version and access event.
- [ ] Verify model, data, code, configuration, dependency, and environment hashes.
- [ ] Run the frozen pipeline once without tuning.
- [ ] Preserve raw outputs, failures, logs, timings, and immutable run identity.
- [ ] Do not replace outputs with corrected versions.

### 2. Review and adjudicate results

- [ ] Conduct blinded factual and readability review.
- [ ] Track reviewer agreement before adjudication.
- [ ] Classify extraction, association, validation, ASR, and explanation failures.
- [ ] Record every wrong, invented, or omitted critical field.
- [ ] Record any ungrounded controller motive as a release-critical failure.

### 3. Produce the final report

- [ ] Separate gold-transcript, ASR-input, and end-to-end results.
- [ ] Report fidelity, coverage, correct yield, unsupported/ambiguous handling,
      critical errors, and output coverage together.
- [ ] Report command-family, role, audio-quality, and command-count slices.
- [ ] Include sample sizes, uncertainty intervals where appropriate, limitations,
      overlap findings, and every target shortfall.
- [ ] Reproduce the report from the frozen run record.

## Lane responsibilities

| Lane | Required contribution |
| --- | --- |
| A — Data/evaluation | Control access, run metrics, coordinate blinded review, and report limitations. |
| B — Audio/ASR | Verify revisions, hashes, hardware, environment, and reproducibility. |
| C — Extraction/explanation | Classify failures without changing the frozen system. |
| D — App/integration | Verify release/demo records are separate and accurately labeled. |

## Minimum completion requirements

- [ ] The evaluation uses the previously frozen system and untouched test.
- [ ] The run and report are immutable, traceable, and reproducible.
- [ ] All required metrics and slices are reported together.
- [ ] Target shortfalls are presented as results, not hidden or redefined.
- [ ] Zero ungrounded controller motives are observed in the reviewed release set,
      or the affected release is stopped.

## Required evidence

- Immutable run record and environment/configuration hashes.
- Final metric report.
- Reviewer agreement and adjudication record.
- Complete error inventory.
- Reproduction log and limitations statement.

## Post-test change rule

If any final-test finding drives a model, rule, threshold, normalization, or
policy change, disclose that the test has become development evidence. Use a
fresh holdout for new independent claims or report that no fresh holdout exists.

## Handoff to M8

Provide the frozen release candidate, final report, approved demo collection,
known failures, permissions, cached outputs, and exact reproduction procedure.


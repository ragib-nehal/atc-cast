# M3: Versioned Data and Evaluation Baseline

**Phase:** 2 — Trusted baseline  
**Target timing:** Week 2  
**Original authority:** [PROJECT_PLAN.md](../../../PROJECT_PLAN.md#m3-versioned-data-and-evaluation-baseline)

## Objective

Establish the corpus subset, annotation rules, grouping-aware splits, and
evaluation harness before optimizing methods.

## Prerequisites

- Phase 1 has passed or has a documented reduced-scope decision.
- A primary data path and compute route are approved.
- The one-clip vertical slice demonstrates the real record contract.
- Locked-test access roles are assigned.

## Work to complete

### 1. Freeze the first data version

- [ ] Select the approved 200- or 300-clip plan.
- [ ] Create manifest version `v0.1` with stable identifiers and checksums.
- [ ] Group original sessions, duplicates, adjacent segments, staged script
      families, and augmentations before assigning splits.
- [ ] Separate development, validation, locked test, and demo material.
- [ ] Audit split leakage and known model-training overlap.

### 2. Establish annotation and review

- [ ] Finalize examples for callsigns, roles, actions, values, units, directions,
      qualifiers, command order, support state, and normalized meaning.
- [ ] Define double-labeling and adjudication responsibilities.
- [ ] Retain unknown values as null instead of guessing.
- [ ] Keep reference records and locked-test labels outside inference access.

### 3. Build the baseline and evaluation path

- [ ] Batch-transcribe development clips and retain raw outputs, revisions,
      timings, and failures without overwriting corrections.
- [ ] Implement or specify the rules baseline for altitude and heading commands.
- [ ] Score full command tuples, not isolated entities alone.
- [ ] Build result inspection that traces every output to its source manifest,
      model/configuration, pipeline revision, and run ID.
- [ ] Produce a reproducible development baseline and representative failures.

## Lane responsibilities

| Lane | Required contribution |
| --- | --- |
| A — Data/evaluation | Freeze manifest v0.1, coordinate labels, and audit splits. |
| B — Audio/ASR | Batch-transcribe development inputs while retaining raw run records. |
| C — Extraction/explanation | Define or implement the rules baseline for supported command fields. |
| D — App/integration | Build the evaluation/result inspection path and source trace. |

## Minimum completion requirements

- [ ] A versioned manifest and grouping-aware split assignment exist.
- [ ] Locked-test contents are access-controlled and unused.
- [ ] The annotation target and completion plan are accepted.
- [ ] The baseline handles altitude and heading commands, including multiple
      commands in order.
- [ ] Every run retains the PRD minimum record or a documented equivalent.
- [ ] Development metrics and representative failures are reproducible.

## Required evidence

- Manifest `v0.1`, schema, and split audit.
- Annotation guide and adjudication plan.
- Raw ASR run records.
- Rules-baseline specification or implementation reference.
- Development baseline report.
- One UI-to-source trace through the full record chain.

## Reduced-scope path

Use a 200-clip plan, altitude and heading only, deterministic methods, and no
learned extraction or automatic role prediction. Do not weaken the locked-test,
provenance, or reference-isolation requirements.

## Handoff to M4

Provide stable manifests, real baseline outputs, status/error fields, glossary
requirements, and reproducible records that the deterministic app flow can use.


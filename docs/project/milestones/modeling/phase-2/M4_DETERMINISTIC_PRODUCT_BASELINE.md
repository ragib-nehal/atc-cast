# M4: Deterministic Product Baseline

**Phase:** 2 — Trusted baseline  
**Target timing:** Week 2  
**Original authority:** [PROJECT_PLAN.md](../../../PROJECT_PLAN.md#m4-deterministic-product-baseline)

## Objective

Demonstrate the minimum user experience with deterministic explanations and
real examples of `explained`, `uncertain`, and `unsupported` states.

## Prerequisites

- M3 provides versioned inputs, baseline outputs, and traceable run records.
- Reference meanings and glossary sources have assigned reviewers.
- The app can load records without accessing reference files.

## Work to complete

### 1. Complete deterministic meaning behavior

- [ ] Render explanations only from validated structured fields.
- [ ] Preserve callsign, action, direction, number, unit, qualifiers, and order.
- [ ] Add validation and abstention reason codes.
- [ ] Withhold the complete explanation when any unsupported clause cannot be
      faithfully represented.
- [ ] Review reference meanings and glossary definitions against the selected
      recording context.

### 2. Complete output and failure handling

- [ ] Show `explained`, `uncertain`, and `unsupported` in words, not color alone.
- [ ] Distinguish cached, corrected, and fresh results.
- [ ] Retain corrections separately from evaluation outputs.
- [ ] Add loading and explicit processing-failure states.
- [ ] Measure cached and fresh latency separately where fresh inference exists.

### 3. Complete the baseline app flow

- [ ] Let a reviewer select and replay a clip without editing code.
- [ ] Update transcript, structured result, status, explanation, and glossary
      consistently when the selected clip changes.
- [ ] Display transcript and output provenance.
- [ ] Make glossary definitions expandable and visibly separate from facts.
- [ ] Exercise at least one real pipeline record for each of the three statuses.

## Lane responsibilities

| Lane | Required contribution |
| --- | --- |
| A — Data/evaluation | Review meanings and glossary citations; coordinate double-labeling. |
| B — Audio/ASR | Make caches reproducible and record processing failures and latency. |
| C — Extraction/explanation | Add validation, reason codes, and faithful deterministic templates. |
| D — App/integration | Complete selection, replay, provenance, status, definitions, and recovery UI. |

## Minimum completion requirements

- [ ] Deterministic templates preserve every critical field and invent no motive.
- [ ] Mixed supported/unsupported transmissions do not receive a misleading
      partial “complete” explanation.
- [ ] The app shows real examples of all three statuses plus loading and failure.
- [ ] A reviewer completes the primary flow without code changes.
- [ ] Displayed results remain traceable and reproducible.

## Required evidence

- Template and validation test results.
- Reviewed glossary sources.
- Example records for all states.
- Reviewer walkthrough record.
- Cache/run identity and latency notes.
- Updated baseline report and representative failures.

## Reduced-scope path

Keep altitude and heading, deterministic templates, explicit abstention, and the
200-clip plan. Remove learned extraction, automatic role prediction, arbitrary
uploads, and hosted fresh inference before reducing required safety behavior.

## Phase 2 exit check

After M3 and M4, evaluate every Phase 2 minimum exit item in the original plan.
Do not start optional method experiments until the trusted baseline is complete.


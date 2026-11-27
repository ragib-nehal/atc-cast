# M6: Integrated Beta and Challenge Gate

**Phase:** 3 — Evidence and integrated beta  
**Target timing:** Week 4  
**Original authority:** [PROJECT_PLAN.md](../../../PROJECT_PLAN.md#m6-integrated-beta-and-challenge-gate)

## Objective

Complete P0 behavior, challenge tests, accessibility basics, an offline-safe
demo path, and a small formative learner check where feasible.

## Prerequisites

- M5 has frozen the selected pipeline and uncertainty policy.
- P0 requirements FR01–FR09 and FR12 have mapped acceptance checks.
- Demo clips are separate from the locked test and have suitable permissions.
- Final-test content remains inaccessible to the implementation team.

## Work to complete

### 1. Complete and verify P0 behavior

- [ ] Test every P0 requirement in the integrated app.
- [ ] Verify consistent clip switching and traceable outputs.
- [ ] Exercise explained, uncertain, unsupported, loading, and failure states.
- [ ] Distinguish cached, corrected, and fresh outputs.
- [ ] Confirm definitions remain separate from clip-specific facts.

### 2. Run the challenge suite

- [ ] Cover number substitutions, negation, corrections, readbacks, missing
      callsigns, silence, overlapping speech, and mixed-scope commands.
- [ ] Mark designated cases that must abstain.
- [ ] Verify every must-abstain case withholds a complete explanation.
- [ ] Record failures without tuning against the locked test.

### 3. Prepare the demo and learner check

- [ ] Package repeatable local inference and a labeled cached fallback.
- [ ] Test the intended demo machine without a persistent cloud session.
- [ ] Make replay keyboard usable and status understandable without color.
- [ ] Add concise recovery messages for unavailable or failed output.
- [ ] If feasible, run 5–8 representative learner sessions and treat findings as
      formative rather than population-level evidence.

## Lane responsibilities

| Lane | Required contribution |
| --- | --- |
| A — Data/evaluation | Prepare challenge cases and coordinate formative learner sessions. |
| B — Audio/ASR | Package local inference and the cached offline fallback. |
| C — Extraction/explanation | Close critical-value, correction, role, and abstention failures. |
| D — App/integration | Complete accessibility, state consistency, definitions, and recovery UI. |

## Minimum completion requirements

- [ ] The corpus target is complete, or the 200-clip reduction is documented.
- [ ] Required double-labeling and final-test review assignments are complete.
- [ ] All P0 functional requirements pass in the integrated app.
- [ ] All designated must-abstain cases withhold complete explanations.
- [ ] The demo works from cached outputs and can reproduce fresh inference on an
      approved clip.
- [ ] No final-test result has been inspected.

## Required evidence

- Beta checklist mapped to FR01–FR09 and FR12.
- Challenge-suite report.
- Accessibility and demo-machine checks.
- Cached fallback and fresh-run instructions.
- Formative usability notes, if sessions occur.
- Final bug list and locked-test integrity confirmation.

## Reduced-scope path

Skip learned extraction, model paraphrasing, automatic role prediction, and
learner recruitment. Preserve the challenge suite, full P0 flow, locked test,
cached fallback, and limitations report.

## Phase 3 exit check

After M5 and M6, evaluate the complete Phase 3 exit gate. Freeze the system
before opening the locked test in M7.


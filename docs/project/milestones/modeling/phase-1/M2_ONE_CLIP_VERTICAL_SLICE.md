# M2: One-Clip Vertical Slice

**Phase:** 1 — Feasibility and foundation  
**Target timing:** Week 1  
**Original authority:** [PROJECT_PLAN.md](../../../PROJECT_PLAN.md#m2-one-clip-vertical-slice)

## Objective

Move one approved clip through the real product contract: input validation,
pinned ASR or clearly labeled cached output, extraction, validation,
deterministic explanation, and the actual interface.

## Prerequisites

- M1 has produced an approved clip and permitted processing route.
- The clip resolves through a versioned manifest and checksum.
- Curated role metadata and its source are recorded.
- Reference data is stored separately from inference inputs.

## Work to complete

### 1. Establish the input boundary

- [ ] Create the clip manifest entry with source, revision, session, split,
      checksum, role metadata, context, and permission findings.
- [ ] Create the separate reference record.
- [ ] Prove the inference reader rejects reference/gold fields.
- [ ] Validate the audio path, format, duration, and checksum.

### 2. Produce the transcript and run record

- [ ] Run the pinned ASR model/configuration or load a clearly labeled cached
      output produced by that configuration.
- [ ] Retain the unmodified raw transcript and available diagnostics.
- [ ] Record model ID and revision, decoding configuration, environment, run ID,
      hardware, timings, and failure state.
- [ ] Key the cache by audio hash, model revision, and decoding configuration.

### 3. Produce and validate structured meaning

- [ ] Extract the callsign and every supported command/value relationship.
- [ ] Preserve evidence spans, raw values, directions, units, qualifiers, and
      command order.
- [ ] Use the curated role as an explicit input; do not present it as predicted.
- [ ] Apply completeness, consistency, supported-grammar, and uncertainty checks.
- [ ] Emit `explained`, `uncertain`, or `unsupported` with a reason code.

### 4. Render the actual interface contract

- [ ] Render clip selection, replay, transcript provenance, structured output,
      explanation or abstention reason, and glossary toggle.
- [ ] Use deterministic explanation templates only for validated fields.
- [ ] Keep definitions separate from clip-specific facts.
- [ ] Make cached, corrected, and fresh output status visible where applicable.
- [ ] Provide one documented command or notebook entry point that reproduces the
      slice from authorized local inputs.

## Lane responsibilities

| Lane | Required contribution |
| --- | --- |
| A — Data/evaluation | Create and verify the manifest and separate reference record. |
| B — Audio/ASR | Produce the raw transcript, run metadata, and cache identity. |
| C — Extraction/explanation | Produce commands, evidence spans, validation state, and deterministic explanation. |
| D — App/integration | Render the complete record and replay flow in the actual interface. |

## Minimum completion requirements

- [ ] One approved clip completes the real manifest-to-interface flow.
- [ ] Every displayed result traces to source, input hash, pipeline revision, and
      run configuration.
- [ ] Critical fields retain their exact meaning and order.
- [ ] Missing, conflicting, or unsupported evidence produces abstention rather
      than a guessed explanation.
- [ ] A test or inspection proves reference fields are unavailable to inference.
- [ ] All four members review the resulting record.

## Required evidence

- Versioned clip and reference records.
- Raw ASR output and reproducible run metadata.
- Structured result with evidence spans and validation details.
- Interface record or local demo path.
- Reference-isolation test.
- Reproduction instructions and cross-lane review record.

## Reduced-scope path

The same Phase 1 data-permission and safety requirements still apply. Cached ASR
is acceptable when clearly labeled and reproducible; fixture-only or synthetic
software tests do not satisfy this milestone.

## Phase 1 exit check

After M1 and M2, evaluate every item in the Phase 1 minimum exit gate in the
original project plan. Do not begin stretch work until the gate is green or an
approved yellow reduced-scope decision is recorded.


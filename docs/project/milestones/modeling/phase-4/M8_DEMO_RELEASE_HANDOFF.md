# M8: Demo Release and Handoff

**Phase:** 4 — Locked evaluation and release  
**Target timing:** Week 6  
**Original authority:** [PROJECT_PLAN.md](../../../PROJECT_PLAN.md#m8-demo-release-and-handoff)

## Objective

Deliver a stable, offline-safe educational demo and a repository that another
team member can run, recover, and audit.

## Prerequisites

- M7 has produced the immutable final report and error inventory.
- Release/demo clips are separate from the locked test.
- Every release asset has permission for its actual presentation or
  distribution context.
- Known target shortfalls and limitations are approved for disclosure.

## Work to complete

### 1. Finalize data and evaluation documentation

- [ ] Complete the data card, source/permission record, evaluation summary, and
      limitations statement.
- [ ] Include required attribution and the non-operational-use boundary.
- [ ] Verify release media, manifests, and checksums match.
- [ ] Exclude restricted, test-only, or participant-identifying material.

### 2. Finalize reproducibility and recovery

- [ ] Pin dependencies and document environment setup.
- [ ] Document model retrieval, cache regeneration, and authorized data-root
      configuration.
- [ ] Provide the exact command or notebook entry point for an approved clip.
- [ ] Test clean setup or recovery by a second team member.
- [ ] Confirm the demo works without live cloud GPU availability.

### 3. Finalize product behavior and presentation

- [ ] Document supported grammar, normalization rules, glossary provenance,
      abstention reasons, and known failure cases.
- [ ] Verify keyboard replay and non-color-only status communication.
- [ ] Label cached, corrected, and fresh output accurately.
- [ ] Complete the demo runbook and presentation path.
- [ ] Run two successful rehearsals led by different members.

## Lane responsibilities

| Lane | Required contribution |
| --- | --- |
| A — Data/evaluation | Finalize data, permission, evaluation, and limitations records. |
| B — Audio/ASR | Finalize setup, dependencies, model retrieval, cache recovery, and offline fallback. |
| C — Extraction/explanation | Finalize grammar, normalization, glossary, abstention, and known failures. |
| D — App/integration | Finalize the runbook, accessibility check, presentation, and clean-machine rehearsal. |

## Minimum completion requirements

- [ ] The final report clearly separates gold, ASR-input, and end-to-end results.
- [ ] Proposed targets are met or every shortfall is plainly disclosed.
- [ ] Demo media has permission for the actual release context.
- [ ] A second member can set up or recover the demo from the handoff.
- [ ] The demo operates from labeled cached outputs without cloud GPU access.
- [ ] Two different members complete successful rehearsals.
- [ ] The team can state the intended-use boundary and key limitations.

## Required evidence

- Final data card, permission record, report, and limitations.
- Release manifest and checksum verification.
- Setup and recovery log from a second member.
- Offline/cached demo verification.
- Accessibility checklist.
- Two rehearsal records and signed release checklist.

## Reduced-scope release decision

If targets are missed but permissions, test integrity, P0 behavior, abstention,
and factual-safety checks pass, release a clearly labeled research demo and
report every shortfall. If media permission, reference isolation, P0 behavior,
or factual safety fails, do not release the affected demo; hand off an internal
prototype and blocker report instead.

## Final handoff contents

- Repository and pinned setup instructions.
- Authorized data-root and model retrieval instructions.
- Versioned manifests, schemas, and run identities.
- Cached demo outputs and regeneration procedure.
- Evaluation report, error inventory, and limitations.
- Release permissions, attribution, and deletion/retention obligations.
- Demo runbook, recovery steps, and owner contacts.


# M1: Source, Permission, and Compute Gate

**Phase:** 1 — Feasibility and foundation  
**Target timing:** Week 1  
**Original authority:** [PROJECT_PLAN.md](../../../PROJECT_PLAN.md#m1-source-permission-and-compute-gate)

## Objective

Select one primary corpus candidate, one fallback, and one working compute path
without creating an unreviewed data liability.

## Prerequisites

- Read the PRD data-acquisition and nonfunctional-requirement sections.
- Read `docs/project/RESOURCES.md` and `docs/project/DATA_MANAGEMENT.md`.
- Confirm the four team members, lane assignments, availability, and reviewer
  pairings.
- Create a milestone issue or board entry using the tracking fields in this
  folder's README.

## Work to complete

### 1. Review and select data sources

- [ ] Review the exact terms and source revision for the two leading candidates.
- [ ] Record local research, team sharing, attribution, redistribution, public
      demo, third-party processing, and retention findings separately.
- [ ] Retain a dated copy of the governing terms or written permission.
- [ ] Record known or unresolved overlap with each ASR candidate's training data.
- [ ] Propose one primary source and one fallback for team approval.
- [ ] Update `docs/project/RESOURCES.md` and `data/manifests/source_registry.csv`
      together when the decision changes.

### 2. Verify storage and access

- [ ] Confirm all four members can reach the agreed shared-drive root.
- [ ] Verify manifest-to-audio lookup on two machines.
- [ ] Use individual accounts and least-privilege access; place no credentials
      or private links in Git.
- [ ] Assign the data owner and independent locked-test reviewer.
- [ ] Restrict reference and locked-test areas before real labels are stored.

### 3. Run the 30-clip annotation pilot

- [ ] Import permitted clips from a pinned source revision.
- [ ] Select development clips only; do not inspect final-test content.
- [ ] Inspect 30 clips for altitude and heading coverage, ambiguity, role
      metadata, audio quality, and label feasibility.
- [ ] Draft command/value annotation examples and identify adjudication needs.
- [ ] Recommend a feasible 200- or 300-clip target with supporting counts.

### 4. Run the 10-clip compute trial

- [ ] Select at most two eligible ASR candidates.
- [ ] Run the same 10 authorized clips, including noisy and multi-command cases.
- [ ] Pin model revisions and decoding configurations.
- [ ] Record hardware, runtime, failures, memory when available, WER only where
      references permit it, and callsign/numeric/critical-field accuracy.
- [ ] Select one compute route and record a practical fallback.

## Lane responsibilities

| Lane | Required contribution |
| --- | --- |
| A — Data/evaluation | Complete source records and recommend the primary and fallback sources. |
| B — Audio/ASR | Run and document the 10-clip compute trial. |
| C — Extraction/explanation | Lead the 30-clip feasibility inspection after source approval. |
| D — App/integration | Verify shared-drive lookup on two machines and sketch the three output states with fixtures. |

## Minimum completion requirements

- [ ] Primary and fallback sources have recorded findings for access, intended
      use, attribution, redistribution, third-party processing, and overlap.
- [ ] Every team member can access the approved shared root.
- [ ] The 10 authorized clips complete on a confirmed compute route.
- [ ] The 30 development clips support a documented corpus-size decision.
- [ ] No source with unresolved local-research permission enters the pipeline.

## Required evidence

- Updated source registry and resource decision.
- Retained terms or permission evidence with date and checksum.
- Access confirmation from each member.
- Reproducible 10-clip compute note.
- 30-clip pilot note and proposed annotation target.
- Named driver, reviewer, unresolved blockers, and team decision.

## Reduced-scope path

If independent real audio is unavailable, use explicitly permitted simulated or
team-staged audio and narrow claims to text understanding or internal prototype
performance. Unverified LiveATC material is not a fallback.

## Handoff to M2

Provide M2 with one approved clip, its inference manifest entry, a separate
reference record, the selected ASR route, and the exact revisions and permission
findings needed to reproduce the input.


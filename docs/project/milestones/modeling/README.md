# Milestone Execution Guides

These files reorganize the eight milestones from
[`docs/project/PROJECT_PLAN.md`](../../PROJECT_PLAN.md) into smaller, actionable guides.
They do not replace or modify the original plan. If a guide conflicts with the
PRD or project plan, the PRD controls product requirements and the project plan
controls scheduling and phase gates.

## How to use these guides

1. Confirm the previous phase gate is complete before expanding scope.
2. Assign a driver and a reviewer from different lanes.
3. Complete the milestone checklist and link reproducible evidence.
4. Review the phase minimum gate after both milestones in that phase.
5. Record the gate as green, yellow, or red using the policy in the original
   project plan.

Do not mark a milestone complete based only on a notebook output, screenshot,
verbal update, or synthetic software test. Completion requires working minimum
behavior, linked evidence, review by another member, passing relevant tests,
retained provenance, and current documentation.

## Tracking fields

Copy these fields into the milestone issue or project board:

```text
Status: Not started | In progress | In review | Complete | Blocked
Driver:
Reviewer:
Started:
Target review date:
Evidence links:
Open blockers:
Reduced-scope decision, if any:
```

## Phase and milestone map

| Phase | Timing | Milestone guides | Minimum phase result |
| --- | --- | --- | --- |
| 1. Feasibility and foundation | Week 1 | [M1: source, permission, and compute](phase-1/M1_SOURCE_PERMISSION_COMPUTE.md); [M2: one-clip vertical slice](phase-1/M2_ONE_CLIP_VERTICAL_SLICE.md) | One permitted data path and one approved clip through the real contract |
| 2. Trusted baseline | Week 2 | [M3: data and evaluation baseline](phase-2/M3_DATA_EVALUATION_BASELINE.md); [M4: deterministic product baseline](phase-2/M4_DETERMINISTIC_PRODUCT_BASELINE.md) | Versioned splits and a usable deterministic baseline in the app |
| 3. Evidence and integrated beta | Weeks 3–4 | [M5: method and policy selection](phase-3/M5_METHOD_POLICY_SELECTION.md); [M6: integrated beta](phase-3/M6_INTEGRATED_BETA.md) | A frozen pipeline and a complete P0 demo flow |
| 4. Locked evaluation and release | Weeks 5–6 | [M7: locked final evaluation](phase-4/M7_LOCKED_FINAL_EVALUATION.md); [M8: demo release and handoff](phase-4/M8_DEMO_RELEASE_HANDOFF.md) | Credible results, an offline-safe demo, and a reproducible handoff |

## Shared rules for every phase

- Treat this as a retrospective educational and research project, never an
  operational aviation aid.
- Preserve callsigns, actions, directions, numbers, units, qualifiers, and
  command order exactly.
- Do not invent controller intent or fill missing information.
- Emit `uncertain` or `unsupported` when the evidence cannot support a complete
  explanation.
- Keep reference and gold records outside the inference path.
- Use only approved data and retain source, terms, split, revision, and checksum
  provenance.
- Keep demo clips separate from the locked quantitative test.
- Never report a proposed target, source-author metric, or synthetic test as a
  measured project result.

## Phase gate policy

- **Green:** Every minimum requirement passes. Proceed to the next phase.
- **Yellow:** Proceed only through the written reduced-scope path. Record the
  missing requirement, impact, owner, and due date.
- **Red:** Stop expansion and resolve the blocker. Data rights, test leakage,
  a missing vertical slice, and unsafe or fabricated explanations cannot be
  waived.

The locked final test is opened only during M7. Any system change made after
viewing the final test converts that test into development evidence and must be
disclosed.

## Scope reduction order

When time is short, remove work in this order:

1. Language-model paraphrasing.
2. Automatic role prediction and reviewer feedback features.
3. Command families beyond altitude and heading.
4. Public hosting and fresh inference on every interaction.
5. Visual polish beyond usability and accessibility basics.

Never remove permission review, provenance, reference isolation, explicit
abstention, critical-field checks, locked evaluation discipline, the cached
demo fallback, or honest limitations.


# Repository guidance for agents

## Read first

- `docs/product/PRODUCT.md` is the durable product context for users, purpose, positioning, constraints, and principles.
- `docs/product/DESIGN.md` is the design system for the web app (design tooling should read it from there).
- `docs/product/ATC_Plain_English_PRD.md` is the detailed product specification.
- `docs/project/PROJECT_PLAN.md` defines phase gates, current scope, and sequencing.
- `docs/project/RESOURCES.md` records approved, candidate, and blocked resources.
- `docs/project/DATA_MANAGEMENT.md` defines the shared-drive boundary, access model, and data lifecycle.
- The nearest nested `AGENTS.md` adds path-specific rules.

## Product guardrails

- This is a retrospective educational and research tool, never an operational aviation aid.
- Preserve callsigns, actions, directions, numbers, units, qualifiers, and command order exactly.
- Never invent a controller motive or silently complete missing information.
- Emit `uncertain` or `unsupported` when required evidence is absent or conflicting.
- Keep the reference/gold record outside the inference path.

## Data and provenance

- Do not commit corpora, ordinary audio, model weights, secrets, or generated run artifacts.
- Every input clip must resolve through a versioned manifest with source, terms, split, and checksum.
- Pin model and dataset revisions. Retain raw model output separately from corrections.
- Do not send data to an external API until the source terms and team policy permit that transfer.
- Never treat public download access as permission to redistribute material.

## Working conventions

- Work against the current phase's minimum gate before stretch work.
- Keep changes small and reviewable; update the related documentation with interface or scope changes.
- Add tests for behavior changes, especially critical values, abstention, provenance, and leakage boundaries.
- Record material decisions in the relevant planning document instead of leaving them only in chat or notebooks.
- Do not claim measured performance without a reproducible report tied to a frozen manifest and run configuration.

# Source-code guidance for agents

- Keep each pipeline stage independently testable and retain intermediate records.
- Never import reference/gold readers into the inference package.
- `atc_contracts` imports only the standard library. Shared helpers belong there, not in another package's private functions.
- Preserve source spans and raw values through normalization.
- Explanation code consumes only validated structured fields; it must not repair missing facts by guessing.
- A mixed supported/unsupported transmission must abstain from a complete explanation unless every clause is faithfully represented under the declared policy.
- Cache identity includes audio hash, model revision, and decoding configuration.
- Curated role metadata must be disclosed as input; do not imply it was predicted.
- External-service adapters must fail closed when processing permission is not approved.
- Keep deterministic templates as the baseline even if an optional paraphraser is added.
- Update the record schema, tests, and docs together when an interface changes.

# Test guidance for agents

- Test critical meaning before presentation polish: callsign, role, action, direction, number, unit, qualifier, order, and association.
- Include explicit assertions that missing or conflicting evidence produces `uncertain` or `unsupported`.
- Keep development fixtures and demo clips out of the locked quantitative test.
- Do not modify expectations to make a wrong explanation pass; fix behavior or document a scope decision.
- Treat synthetic and simulated results as separate from real-audio metrics.
- Pin every reported evaluation to a manifest, run configuration, and pipeline revision.
- A post-test change invalidates the test's status as untouched final evidence; require disclosure and a fresh holdout for a new independent claim.

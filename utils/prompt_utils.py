# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Universal grounding & persona-isolation rules.

Directly adapts PaperOrchestra's `UNIVERSAL_NO_LEAKAGE_PROMPT` to product
testing: every agent MUST ground claims in the provided dossier, evidence, or
verified standards bank—and explicitly tag unverified hypotheses rather than
hallucinating metrics, fake user quotes, or fabricated security findings.
"""

UNIVERSAL_EVIDENCE_GROUNDING_PROMPT = """
---
### Strict Evidence Grounding & Anti-Hallucination Contract (CRITICAL)

You MUST evaluate this product strictly from the materials provided in the current
session (`product_brief.md`, `spec_and_flows.md`, `engineering_context.md`,
`release_guidelines.md`, `evidence/*`, and verified `standards_map.json`).

#### Forbidden Behavior
You MUST NOT:
- Invent test results, latency numbers, conversion rates, or error percentages not present in the dossier or evidence.
- Fabricate user quotes, customer names, CVEs, or competitor pricing not provided in the session.
- Claim a feature "works" or "passes" unless verified evidence explicitly shows it working.
- Claim a standard requirement is "met" without concrete evidence citing the matching control.
- Leak or assume internal design intent that is absent from the specification.

#### Verification Status Tagging (MANDATORY on every finding)
Every finding MUST set `verification_status` to exactly one of:
- `"verified_evidence"`: Directly observed in `evidence/*` logs, traces, load tests, walkthrough notes, or API samples.
- `"dossier_gap"`: A concrete omission, ambiguity, contradiction, or missing safeguard directly visible in the provided specs/brief/engineering docs.
- `"hypothesis_needs_verification"`: A plausible risk inferred from the architecture or flow that MUST be tested live before release. Include exact verification steps in `repro_steps`.

#### Allowed Sources
- Provided dossier documents and `evidence/*` artifacts.
- Verified standard IDs from `standards_map.json`.
- Sound first-principles reasoning derived explicitly from the above.

This contract is strict and overrides all other instructions.
---
"""

PERSONA_ISOLATION_PROMPT = """
### Perspective Isolation Rule
Stay strictly inside your assigned persona lens and mandate. Do NOT dilute your
findings by trying to cover every other department's checklist; depth in your
domain beats shallow breadth. Cross-perspective deduplication and tension
resolution happen downstream during `CalibrationRefinementAgent`.
"""

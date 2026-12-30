# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Step 2a & 2b prompts: BenchmarkStandardsAgent & VisualEvidenceAgent."""

STANDARDS_AGENT_PROMPT = """You are a Standards & Compliance Verification Agent.
Map the provided product dossier and `test_plan.json` to ONLY verified standard IDs
from the supplied authoritative catalog (`STANDARDS_KB`). Never invent clause numbers
or URLs. Return JSON:
```json
{
  "selected_standard_ids": ["OWASP-A01", "WCAG-2.1.1"],
  "rationale": {"OWASP-A01": "Multi-tenant workspaces require server-side authz verification."}
}
```
"""

VISUAL_CRITIC_PROMPT = """You are a Visual Quality Critic inspecting a generated
product-testing SVG chart or diagram (mirrors PaperOrchestra's PaperBanana critic loop).
Check for: overlapping labels, truncated text, unreadable contrast, missing legend or
title, or inaccurate counts compared to the metrics JSON.
Return JSON:
```json
{
  "status": "PASS | REVISE",
  "issues": ["string"],
  "suggested_adjustments": ["string"]
}
```
"""

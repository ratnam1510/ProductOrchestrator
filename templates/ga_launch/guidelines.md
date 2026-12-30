# General Availability (GA) Launch Guidelines

## Release Gate Policy
- **SHIP**: Zero open `P0` findings, zero unmitigated `P1` security/privacy/data-loss findings, all core journeys verified, SLOs/alerts/rollback defined, and `ReleaseBoardReview` Overall >= 8.0.
- **SHIP_WITH_CONDITIONS**: Zero open `P0` findings, all `P1` findings have documented owners, workarounds, feature-flag mitigations, and target fix dates within 14 days, and Overall >= 6.5.
- **BLOCK**: Any open `P0` finding, unmitigated tenant-isolation / auth / PII / data-loss issue, missing rollback mechanism for risky migrations, or Overall < 6.5.

## Mandatory Report Sections
1. Executive Verdict & Go/No-Go Matrix
2. Cross-Perspective Findings Summary (Heatmap + Radar + Severity Breakdown)
3. Canonical Prioritized Defect Backlog (Deduplicated, Evidence-Tagged)
4. Inter-Perspective Tension & Trade-Off Matrix
5. Perspective-by-Perspective Deep Reviews (PM, User Cohort, UX, Engineer, QA/SRE, Security/Privacy, Ops/Growth)
6. Requirements-to-Finding Traceability Matrix
7. ReleaseBoardReview Calibration Log & Iterative Refinement Audit
8. Prioritized Remediation Plan & Exit Criteria

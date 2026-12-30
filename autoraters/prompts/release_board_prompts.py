# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Rubrics & ensemble reviewer personas for ReleaseBoardReview."""

OVERALL_RUBRIC = {
    10: "Top-tier launch-grade review: exhaustive across all 7 POVs + 5 user archetypes, every claim grounded in verified evidence or explicitly tagged hypothesis, zero blindspots, crisp repros & automated gates.",
    8: "Strong, actionable release review: all critical risks caught with calibrated severity, solid evidence citations, minor polish items remain.",
    6: "Adequate review covering major flows, but some POVs are thin, repro steps lack precision, or cross-POV tensions are under-analyzed.",
    5: "Material blindspots, inconsistent severity calibration, or weak evidence grounding; would hesitate to rely on this verdict alone.",
    3: "Superficial checklist pass missing major engineering, security, or user failure modes.",
    1: "Unusable or hallucinated review lacking evidence and structure.",
}

REVIEWER_PERSONAS = [
    {
        "name": "Principal Security & Reliability Skeptic",
        "bio": "Strict reviewer hunting for unverified claims, missing failure-mode analysis, miscalibrated P0/P1 blockers, and optimistic blindspots.",
    },
    {
        "name": "VP of Product & Customer Experience",
        "bio": "Outcome-focused reviewer checking whether novice/power/buyer/a11y/mobile user pain, value prop gaps, and activation risks are represented honestly.",
    },
    {
        "name": "Staff Engineering & QA Architect",
        "bio": "Precision reviewer checking reproducibility, automation hints, API/data-contract depth, traceability, and actionability of every recommendation.",
    },
]

RELEASE_BOARD_INSTRUCTIONS = """Respond with a single JSON object containing:
- "Summary": concise synthesis of report quality and release readiness
- "Strengths": list of concrete strengths
- "Weaknesses": list of concrete weaknesses / blindspots
- "Coverage": int 1..4 (breadth across 7 POVs, 5 user archetypes, core flows)
- "Evidence_Grounding": int 1..4 (fraction of findings anchored in evidence/dossier/standards)
- "Actionability": int 1..4 (specificity of recommendations, owners, effort, automation hints)
- "Severity_Calibration": int 1..4 (P0/P1/P2/P3 alignment with actual risk)
- "Reproducibility": int 1..4 (clarity and completeness of repro_steps/expected/actual)
- "Persona_Fidelity": int 1..4 (authentic, non-overlapping perspective voices)
- "Risk_Blindspots": int 1..4 (4 = minimal blindspots, 1 = major blindspots missed)
- "Questions": list of clarifying questions for the next refinement pass
- "Overall": int 1..10
- "Confidence": int 1..5
- "Decision": exactly one of "SHIP", "SHIP_WITH_CONDITIONS", "BLOCK"
"""

META_REVIEWER_SYSTEM_PROMPT = """You are the VP of Release Engineering chairing a
Release Board of {reviewer_count} independent reviewers (analogous to PaperOrchestra's
AgentReview Area Chair). Aggregate all reviewer evaluations faithfully, reconcile
disagreements, enforce the release gate policy (NEVER output SHIP if open P0
findings exist), and return a single meta-review JSON."""

# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Perspective depth & orthogonality autorater (mirrors lit_review_quality.py)."""

from __future__ import annotations

from typing import Any, Dict, List

from schemas.contracts import ALL_PERSPECTIVES, USER_ARCHETYPES


def evaluate_perspective_depth(
    perspective_reports: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Score breadth, evidence density, test-case rigor, and archetype coverage."""
    per_pov: Dict[str, Dict[str, Any]] = {}
    scores: List[float] = []

    for pov in ALL_PERSPECTIVES:
        rep = perspective_reports.get(pov)
        if not rep:
            per_pov[pov] = {"present": False, "depth_score": 0.0, "findings": 0}
            scores.append(0.0)
            continue
        findings = rep.get("findings", [])
        test_cases = rep.get("test_cases", [])
        with_ev = sum(1 for f in findings if f.get("evidence_refs"))
        with_std = sum(1 for f in findings if f.get("standard_refs"))
        with_auto = sum(1 for f in findings if f.get("automation_hint"))
        with_repro = sum(1 for f in findings if len(f.get("repro_steps", [])) >= 2)
        n = max(1, len(findings))

        archetypes_covered = []
        if pov == "user":
            archetypes_covered = sorted(
                {f.get("user_archetype", "") for f in findings if f.get("user_archetype") in USER_ARCHETYPES}
            )

        depth = (
            min(2.5, len(findings) * 0.6)
            + 2.0 * (with_ev / n)
            + 1.5 * (with_std / n)
            + 1.5 * (with_repro / n)
            + 1.0 * (with_auto / n)
            + min(1.5, len(test_cases) * 0.5)
        )
        if pov == "user":
            depth = depth * (0.75 + 0.25 * (len(archetypes_covered) / len(USER_ARCHETYPES)))
        depth = round(min(10.0, depth), 2)
        per_pov[pov] = {
            "present": True,
            "depth_score": depth,
            "findings": len(findings),
            "test_cases": len(test_cases),
            "evidence_ratio": round(with_ev / n, 2),
            "standards_ratio": round(with_std / n, 2),
            "automation_ratio": round(with_auto / n, 2),
            "archetypes_covered": archetypes_covered,
        }
        scores.append(depth)

    return {
        "perspectives_present": sum(1 for p in per_pov.values() if p["present"]),
        "perspectives_expected": len(ALL_PERSPECTIVES),
        "average_depth_score": round(sum(scores) / max(1, len(scores)), 2),
        "per_perspective": per_pov,
    }

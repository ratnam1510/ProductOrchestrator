# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Side-by-side report comparison autorater (mirrors sxs_paper_quality.py)."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from autoraters.prompts.sxs_prompts import SXS_SYSTEM_PROMPT
from utils.llm_backend_utils import call_llm


def _active_counts(report: Dict[str, Any]) -> Dict[str, int]:
    counts = {"P0": 0, "P1": 0, "P2": 0, "P3": 0, "total": 0}
    for f in report.get("canonical_findings", []):
        if f.get("duplicate_of"):
            continue
        s = f.get("severity", "P2")
        if s in counts:
            counts[s] += 1
        counts["total"] += 1
    return counts


def compare_reports_sxs(
    report_a: Dict[str, Any],
    report_b: Dict[str, Any],
    mode: str = "offline",
    model_name: str = "gemini-2.5-pro",
    provider: Optional[str] = None,
) -> Dict[str, Any]:
    """Compare two ProductOrchestra release reports side-by-side."""
    if mode == "api":
        summary_a = {
            "meta": report_a.get("metadata", {}),
            "verdict": report_a.get("executive_verdict", {}),
            "final_review": report_a.get("final_review", {}),
            "counts": _active_counts(report_a),
        }
        summary_b = {
            "meta": report_b.get("metadata", {}),
            "verdict": report_b.get("executive_verdict", {}),
            "final_review": report_b.get("final_review", {}),
            "counts": _active_counts(report_b),
        }
        prompt = f"REPORT A:\n{json.dumps(summary_a, indent=2)}\n\nREPORT B:\n{json.dumps(summary_b, indent=2)}"
        return call_llm(
            prompt=prompt,
            model_name=model_name,
            system_instruction=SXS_SYSTEM_PROMPT,
            temperature=0.2,
            provider=provider,
            return_json=True,
        )["parsed_response"]

    counts_a = _active_counts(report_a)
    counts_b = _active_counts(report_b)
    rev_a = report_a.get("final_review", {})
    rev_b = report_b.get("final_review", {})
    score_a = float(rev_a.get("Overall", 0))
    score_b = float(rev_b.get("Overall", 0))
    titles_a = {
        f.get("title", "").lower()
        for f in report_a.get("canonical_findings", [])
        if not f.get("duplicate_of")
    }
    titles_b = {
        f.get("title", "").lower()
        for f in report_b.get("canonical_findings", [])
        if not f.get("duplicate_of")
    }
    resolved = sorted(titles_a - titles_b)
    newly_added = sorted(titles_b - titles_a)

    axes = {}
    for axis in ("Coverage", "Evidence_Grounding", "Actionability", "Severity_Calibration", "Risk_Blindspots"):
        va = float(rev_a.get(axis, 0))
        vb = float(rev_b.get(axis, 0))
        axes[axis] = "A" if va > vb else "B" if vb > va else "TIE"

    winner = "B" if score_b > score_a else "A" if score_a > score_b else "TIE"
    diff = abs(score_b - score_a)
    margin = "tie" if diff == 0 else "slight" if diff < 1 else "moderate" if diff < 2 else "decisive"
    return {
        "winner": winner,
        "margin": margin,
        "report_a_score": score_a,
        "report_b_score": score_b,
        "score_delta_b_minus_a": round(score_b - score_a, 2),
        "severity_counts_a": counts_a,
        "severity_counts_b": counts_b,
        "resolved_findings_count": len(resolved),
        "new_findings_count": len(newly_added),
        "resolved_sample": resolved[:10],
        "new_sample": newly_added[:10],
        "axes": axes,
        "rationale": (
            f"Report B overall={score_b}/10 ({counts_b['P0']} P0, {counts_b['P1']} P1) vs "
            f"Report A overall={score_a}/10 ({counts_a['P0']} P0, {counts_a['P1']} P1). "
            f"{len(resolved)} resolved, {len(newly_added)} newly surfaced."
        ),
    }

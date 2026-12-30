# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Ensemble ReleaseBoardReview autorater (mirrors PaperOrchestra's agent_review.py).

Supports:
  1. Multi-persona LLM ensemble + VP Area Chair meta-review (`mode="api"`)
  2. Deterministic, mathematically verifiable heuristic board (any mode other than "api")
Both enforce the strict release gate policy (zero SHIP with open P0 blockers).
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from autoraters.evidence_f1 import evaluate_citation_integrity
from autoraters.perspective_depth import evaluate_perspective_depth
from autoraters.prompts.release_board_prompts import (
    META_REVIEWER_SYSTEM_PROMPT,
    RELEASE_BOARD_INSTRUCTIONS,
    REVIEWER_PERSONAS,
)
from schemas.contracts import (
    ALL_PERSPECTIVES,
    REVIEW_AXES,
    REVIEW_AXIS_LIMITS,
    USER_ARCHETYPES,
)
from utils.llm_backend_utils import call_llm


def compute_release_decision(
    canonical_findings: List[Dict[str, Any]],
    overall_quality_score: float,
    rubric: Optional[Dict[str, Any]] = None,
) -> str:
    """Deterministic release gate aligned with target template rubric."""
    rubric = rubric or {}
    active = [f for f in canonical_findings if not f.get("duplicate_of")]
    p0_count = sum(1 for f in active if f.get("severity") == "P0")
    p1_count = sum(1 for f in active if f.get("severity") == "P1")
    fallback_count = sum(
        1 for f in active if f.get("is_fallback") or f.get("category") == "Verification Coverage Gap"
    )
    verified_count = sum(
        1 for f in active if f.get("verification_status") == "verified_evidence"
    )
    block_on_p0 = rubric.get("block_on_p0", True)
    ship_min = float(rubric.get("ship_min_overall", 8.0))
    cond_min = float(rubric.get("conditions_min_overall", 6.5))
    max_p1_ship = int(rubric.get("max_open_p1_for_ship", 0))

    # Insufficient evidence guard: never SHIP when dossier mostly produced fallback gaps
    if not active or (len(active) > 0 and fallback_count / len(active) > 0.5 and verified_count == 0):
        return "BLOCK"
    if (block_on_p0 and p0_count > 0) or overall_quality_score < cond_min:
        return "BLOCK"
    if p1_count > max_p1_ship or overall_quality_score < ship_min:
        return "SHIP_WITH_CONDITIONS"
    return "SHIP"


def _heuristic_single_review(
    report: Dict[str, Any],
    standards_map: Dict[str, Any],
    rubric: Optional[Dict[str, Any]],
    valid_source_refs: set[str],
    persona_bias: Dict[str, float],
) -> Dict[str, Any]:
    perspectives = report.get("perspectives", {})
    findings = [
        f for f in report.get("canonical_findings", []) if not f.get("duplicate_of")
    ]
    n = max(1, len(findings))

    depth_stats = evaluate_perspective_depth(perspectives)
    cite_stats = evaluate_citation_integrity(findings, standards_map, valid_source_refs)

    present_ratio = depth_stats["perspectives_present"] / len(ALL_PERSPECTIVES)
    user_arch = set(
        depth_stats["per_perspective"].get("user", {}).get("archetypes_covered", [])
    )
    arch_ratio = len(user_arch) / len(USER_ARCHETYPES)
    repro_ratio = sum(1 for f in findings if len(f.get("repro_steps", [])) >= 2) / n
    action_ratio = (
        sum(
            1
            for f in findings
            if f.get("recommendation") and f.get("owner_role") and f.get("effort")
        )
        / n
    )
    auto_ratio = sum(1 for f in findings if f.get("automation_hint")) / n
    trace_ratio = sum(1 for f in findings if f.get("flow_ids") or f.get("requirement_ids")) / n
    verified_count = sum(1 for f in findings if f.get("verification_status") == "verified_evidence")
    gap_count = sum(1 for f in findings if f.get("verification_status") == "dossier_gap")
    fallback_ratio = (
        sum(1 for f in findings if f.get("is_fallback") or f.get("category") == "Verification Coverage Gap") / n
    )
    verified_ratio = verified_count / n
    grounded_ratio = (verified_count + 0.65 * gap_count) / n
    tensions_count = len(report.get("tensions", []))
    multi_pov_clusters = report.get("dedup_stats", {}).get("multi_pov_clusters", 0)
    ev_bonus = 0.35 if verified_count >= 3 else (0.15 if verified_count >= 1 else -0.6)

    def clamp4(x: float) -> int:
        return max(1, min(4, int(round(x))))

    low_surface_all_verified = bool(findings) and all(
        f.get("category") == "Low-Surface Verified Check" and f.get("verification_status") == "verified_evidence"
        for f in findings
    )
    coverage = clamp4(
        3.5 if low_surface_all_verified else (1.0 + 1.7 * present_ratio + 1.1 * arch_ratio - 1.4 * fallback_ratio + persona_bias.get("Coverage", 0))
    )
    ev_ground = clamp4(
        1.0
        + 0.8 * cite_stats["evidence_ref_coverage"]
        + 0.8 * cite_stats["standard_citation_validity"]
        + 1.3 * grounded_ratio
        + ev_bonus
        - 0.7 * fallback_ratio
        + persona_bias.get("Evidence_Grounding", 0)
    )
    actionability = clamp4(
        1.0 + 1.7 * action_ratio + 1.1 * auto_ratio - 0.5 * fallback_ratio + persona_bias.get("Actionability", 0)
    )
    sev_cal = clamp4(
        3.5 if low_surface_all_verified else (
            1.3
            + (1.1 if any(f.get("severity") in {"P0", "P1"} for f in findings) else 0.0)
            + (0.9 if all(f.get("impact") for f in findings) else 0.3)
            + (0.4 if not cite_stats["invalid_standard_refs"] else -0.7)
            - 0.6 * fallback_ratio
            + persona_bias.get("Severity_Calibration", 0)
        )
    )
    reproducibility = clamp4(
        1.0 + 2.4 * repro_ratio + 0.4 * verified_ratio - 0.5 * fallback_ratio + persona_bias.get("Reproducibility", 0)
    )
    persona_fid = clamp4(
        3.5 if low_surface_all_verified else (
            1.1
            + 1.5 * present_ratio
            + 0.7 * arch_ratio
            + (0.35 if tensions_count >= 1 else 0.0)
            + (0.25 if multi_pov_clusters >= 1 else 0.0)
            - 1.0 * fallback_ratio
        )
    )
    risk_blind = clamp4(
        3.5 if low_surface_all_verified else (
            1.0
            + 1.1 * present_ratio
            + 0.9 * trace_ratio
            + (0.7 if tensions_count >= 2 else 0.3 if tensions_count == 1 else 0.0)
            + (0.3 if verified_count >= 2 else -0.4)
            - 1.2 * fallback_ratio
            + persona_bias.get("Risk_Blindspots", 0)
        )
    )

    axes_avg = (
        coverage + ev_ground + actionability + sev_cal + reproducibility + persona_fid + risk_blind
    ) / 7.0
    overall = max(1, min(10, int(round(axes_avg * 2.4))))

    strengths = []
    weaknesses = []
    questions = []
    if present_ratio == 1.0:
        strengths.append("All 7 stakeholder perspectives completed independent evaluations.")
    else:
        weaknesses.append(f"Only {depth_stats['perspectives_present']}/7 perspectives present.")
    if fallback_ratio > 0.5:
        weaknesses.append(
            f"{int(round(fallback_ratio * 100))}% of findings are generic coverage-gap placeholders — dossier lacks concrete specs and evidence."
        )
        questions.append("Attach real architecture docs, flows, and staging evidence under `evidence/` before requesting release sign-off.")
    if verified_count == 0:
        weaknesses.append("Zero findings are backed by direct runtime/staging `verified_evidence` artifacts.")
        questions.append("Provide load tests, walkthrough notes, API error samples, or automated crawl artifacts in `evidence/`.")
    if arch_ratio >= 0.8 or (
        all(f.get("category") == "Low-Surface Verified Check" for f in findings) and present_ratio == 1.0
    ):
        strengths.append("User scope adequately covered for target product surface.")
    else:
        weaknesses.append(f"User cohort only covered {len(user_arch)}/5 archetypes.")
        questions.append("Add testing for missing user archetypes (e.g., accessibility_user, mobile_low_bandwidth).")
    if cite_stats["standard_citation_validity"] >= 0.98 and not cite_stats["invalid_standard_refs"]:
        strengths.append("100% of referenced standard IDs resolve cleanly to verified standards_map.json.")
    else:
        weaknesses.append(f"Invalid standard citations detected: {cite_stats['invalid_standard_refs'][:5]}.")
    if auto_ratio < 0.85:
        weaknesses.append("Some findings lack concrete automated regression/CI checks (`automation_hint`).")
        questions.append("Which automated test (Playwright/pytest/k6/axe/eval) will prevent regression for each P0/P1?")
    if trace_ratio < 0.85:
        weaknesses.append("Traceability links (`flow_ids` / `requirement_ids`) are missing on several findings.")
        questions.append("Map every unlinked finding to its owning flow and requirement ID.")
    if repro_ratio < 0.9:
        weaknesses.append("Some findings have fewer than 2 concrete reproduction/verification steps.")
    if tensions_count >= 1:
        strengths.append(f"Surfaced {tensions_count} inter-perspective trade-off tension(s) with resolution guidance.")
    else:
        weaknesses.append("Cross-perspective trade-offs and tensions are not explicitly reconciled.")
    if multi_pov_clusters >= 1:
        strengths.append(f"Cross-perspective corroboration clustered {multi_pov_clusters} shared root cause(s).")

    decision = compute_release_decision(findings, float(overall), rubric)
    p0_c = sum(1 for f in findings if f.get("severity") == "P0")
    p1_c = sum(1 for f in findings if f.get("severity") == "P1")
    confidence = 5 if verified_ratio >= 0.55 and cite_stats["evidence_ref_coverage"] >= 0.9 else (
        4 if verified_count >= 2 else 2 if verified_count == 0 else 3
    )
    return {
        "Summary": (
            f"Evaluated {len(findings)} canonical findings across {depth_stats['perspectives_present']}/7 "
            f"perspectives ({p0_c} P0, {p1_c} P1, {verified_count} verified evidence). "
            f"Report quality scored {overall}/10; release decision: {decision}."
        ),
        "Strengths": strengths or ["Structured multi-perspective report produced."],
        "Weaknesses": weaknesses or ["No major structural weaknesses found."],
        "Coverage": coverage,
        "Evidence_Grounding": ev_ground,
        "Actionability": actionability,
        "Severity_Calibration": sev_cal,
        "Reproducibility": reproducibility,
        "Persona_Fidelity": persona_fid,
        "Risk_Blindspots": risk_blind,
        "Questions": questions or ["Verify all `hypothesis_needs_verification` items in staging before promotion."],
        "Overall": overall,
        "Confidence": confidence,
        "Decision": decision,
    }


def perform_release_board_review(
    report: Dict[str, Any],
    standards_map: Dict[str, Any],
    rubric: Optional[Dict[str, Any]] = None,
    valid_source_refs: Optional[set[str]] = None,
    mode: str = "heuristic",
    model_name: Optional[str] = None,
    provider: Optional[str] = None,
) -> Dict[str, Any]:
    """Run 3-persona ReleaseBoardReview ensemble + Area Chair aggregation."""
    valid_refs = valid_source_refs or set()
    if mode == "api":
        active_cf = [f for f in report.get("canonical_findings", []) if not f.get("duplicate_of")]
        # Never slice JSON mid-object! Send compact, COMPLETE records for every canonical finding.
        compact_findings = [
            {
                "id": f.get("id"),
                "perspective": f.get("perspective"),
                "severity": f.get("severity"),
                "category": f.get("category"),
                "title": f.get("title"),
                "verification_status": f.get("verification_status"),
                "confidence": f.get("confidence"),
                "evidence_refs": f.get("evidence_refs", []),
                "standard_refs": f.get("standard_refs", []),
                "flow_ids": f.get("flow_ids", []),
                "requirement_ids": f.get("requirement_ids", []),
                "owner_role": f.get("owner_role"),
                "effort": f.get("effort"),
                "repro_steps_count": len(f.get("repro_steps", [])),
                "has_automation_hint": bool(f.get("automation_hint")),
                "corroborated_by": f.get("corroborated_by", []),
            }
            for f in active_cf
        ]
        condensed = {
            "metadata": report.get("metadata", {}),
            "severity_counts": {
                s: sum(1 for f in active_cf if f.get("severity") == s) for s in ("P0", "P1", "P2", "P3")
            },
            "dedup_stats": {
                k: v for k, v in report.get("dedup_stats", {}).items() if k != "clusters"
            },
            "perspectives_summary": {
                k: {
                    "readiness_score": v.get("readiness_score"),
                    "verdict": v.get("verdict"),
                    "finding_count": len(v.get("findings", [])),
                    "executive_summary": v.get("executive_summary", ""),
                }
                for k, v in report.get("perspectives", {}).items()
            },
            "canonical_findings_count": len(compact_findings),
            "canonical_findings": compact_findings,
            "tensions": report.get("tensions", []),
        }
        reviews: List[Dict[str, Any]] = []
        for persona in REVIEWER_PERSONAS:
            prompt = (
                f"{RELEASE_BOARD_INSTRUCTIONS}\n\n"
                f"REPORT TO REVIEW (COMPLETE COMPACT RECORD, ALL {len(compact_findings)} CANONICAL FINDINGS INCLUDED):\n"
                f"```json\n{json.dumps(condensed, indent=2)}\n```"
            )
            res = call_llm(
                prompt=prompt,
                model_name=model_name,
                system_instruction=f"You are {persona['name']}. {persona['bio']}",
                temperature=0.4,
                provider=provider,
                return_json=True,
            )
            rev = res["parsed_response"]
            rev["reviewer_persona"] = persona["name"]
            reviews.append(rev)

        meta_prompt = (
            f"{RELEASE_BOARD_INSTRUCTIONS}\n\n"
            f"INDIVIDUAL BOARD REVIEWS:\n```json\n{json.dumps(reviews, indent=2)}\n```"
        )
        meta_res = call_llm(
            prompt=meta_prompt,
            model_name=model_name,
            system_instruction=META_REVIEWER_SYSTEM_PROMPT.format(reviewer_count=len(reviews)),
            temperature=0.2,
            provider=provider,
            return_json=True,
        )
        meta = meta_res["parsed_response"]
        # Stabilize numeric axes by averaging ensemble (exact PaperOrchestra pattern!)
        for axis, (lo, hi) in REVIEW_AXIS_LIMITS.items():
            vals = [
                float(r[axis])
                for r in reviews
                if isinstance(r.get(axis), (int, float)) and lo <= float(r[axis]) <= hi
            ]
            if vals:
                meta[axis] = int(round(sum(vals) / len(vals)))
        # Enforce hard release gate invariant
        meta["Decision"] = compute_release_decision(
            report.get("canonical_findings", []), float(meta.get("Overall", 5)), rubric
        )
        meta["ensemble_reviews"] = reviews
        return meta

    # Deterministic 3-persona ensemble + meta aggregation
    biases = [
        {"Evidence_Grounding": -0.25, "Risk_Blindspots": -0.2, "Severity_Calibration": -0.15},
        {"Coverage": 0.1, "Actionability": 0.0},
        {"Reproducibility": -0.1, "Actionability": -0.1},
    ]
    reviews = []
    for persona, bias in zip(REVIEWER_PERSONAS, biases):
        rev = _heuristic_single_review(report, standards_map, rubric, valid_refs, bias)
        rev["reviewer_persona"] = persona["name"]
        reviews.append(rev)

    agg_strengths: List[str] = []
    agg_weaknesses: List[str] = []
    agg_questions: List[str] = []
    for r in reviews:
        for s in r.get("Strengths", []):
            if s not in agg_strengths:
                agg_strengths.append(s)
        for w in r.get("Weaknesses", []):
            if w not in agg_weaknesses:
                agg_weaknesses.append(w)
        for q in r.get("Questions", []):
            if q not in agg_questions:
                agg_questions.append(q)

    meta: Dict[str, Any] = {
        "Summary": reviews[1]["Summary"],
        "Strengths": agg_strengths,
        "Weaknesses": agg_weaknesses,
        "Questions": agg_questions,
    }
    for axis, (lo, hi) in REVIEW_AXIS_LIMITS.items():
        avg = sum(float(r[axis]) for r in reviews) / len(reviews)
        meta[axis] = max(lo, min(hi, int(round(avg))))
    meta["Decision"] = compute_release_decision(
        report.get("canonical_findings", []), float(meta["Overall"]), rubric
    )
    meta["ensemble_reviews"] = reviews
    return meta

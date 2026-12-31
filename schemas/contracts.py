# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Canonical data contracts and pure-stdlib validators for ProductOrchestra.

Mirrors PaperOrchestra's structured JSON handoffs (`outline.json`,
`citation_map.json`, `review_*.json`, `worklog.json`) with explicit validation
so every inter-agent boundary fails loudly on malformed artifacts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Tuple

ALL_PERSPECTIVES: Tuple[str, ...] = (
    "product_manager",
    "user",
    "ux_design",
    "engineer",
    "qa_sre",
    "security_privacy",
    "ops_growth",
)

PERSPECTIVE_LABELS: Dict[str, str] = {
    "product_manager": "Product Manager",
    "user": "User / Customer Cohort",
    "ux_design": "UX & Product Design",
    "engineer": "Software Engineer",
    "qa_sre": "QA & Reliability / SRE",
    "security_privacy": "Security, Privacy & Compliance",
    "ops_growth": "Support, Ops & Growth Analytics",
}

USER_ARCHETYPES: Tuple[str, ...] = (
    "first_time_novice",
    "power_user",
    "skeptical_buyer",
    "accessibility_user",
    "mobile_low_bandwidth",
)

USER_ARCHETYPE_LABELS: Dict[str, str] = {
    "first_time_novice": "First-Time Novice",
    "power_user": "Power User",
    "skeptical_buyer": "Skeptical Buyer",
    "accessibility_user": "Accessibility / Assistive-Tech User",
    "mobile_low_bandwidth": "Mobile / Low-Bandwidth / Interrupted User",
}

SEVERITIES: Tuple[str, ...] = ("P0", "P1", "P2", "P3")
SEVERITY_WEIGHTS: Dict[str, int] = {"P0": 100, "P1": 40, "P2": 12, "P3": 3}
SEVERITY_LABELS: Dict[str, str] = {
    "P0": "Critical / Release Blocker",
    "P1": "High / Must Fix Before GA",
    "P2": "Medium / Fix Soon",
    "P3": "Low / Polish & Backlog",
}

VERIFICATION_STATUSES: Tuple[str, ...] = (
    "verified_evidence",
    "dossier_gap",
    "hypothesis_needs_verification",
)

CONFIDENCE_LEVELS: Tuple[str, ...] = ("high", "medium", "low")

DECISIONS: Tuple[str, ...] = ("SHIP", "SHIP_WITH_CONDITIONS", "BLOCK")

REVIEW_AXES: Tuple[str, ...] = (
    "Coverage",
    "Evidence_Grounding",
    "Actionability",
    "Severity_Calibration",
    "Reproducibility",
    "Persona_Fidelity",
    "Risk_Blindspots",
)

REVIEW_AXIS_LIMITS: Dict[str, Tuple[int, int]] = {
    **{axis: (1, 4) for axis in REVIEW_AXES},
    "Overall": (1, 10),
    "Confidence": (1, 5),
}


@dataclass
class Finding:
    id: str
    perspective: str
    severity: str
    category: str
    title: str
    description: str
    impact: str
    repro_steps: List[str]
    expected: str
    actual: str
    recommendation: str
    evidence_refs: List[str] = field(default_factory=list)
    standard_refs: List[str] = field(default_factory=list)
    flow_ids: List[str] = field(default_factory=list)
    requirement_ids: List[str] = field(default_factory=list)
    confidence: str = "medium"
    verification_status: str = "dossier_gap"
    user_archetype: str = ""
    owner_role: str = ""
    effort: str = "M"
    test_type: str = "manual"
    automation_hint: str = ""
    tags: List[str] = field(default_factory=list)
    duplicate_of: str = ""
    cluster_id: str = ""
    corroborated_by: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _is_nonempty_str(val: Any) -> bool:
    return isinstance(val, str) and bool(val.strip())


def _is_str_list(val: Any) -> bool:
    return isinstance(val, list) and all(isinstance(x, str) for x in val)


def validate_test_plan(plan: Dict[str, Any]) -> List[str]:
    """Validate Step 1 `test_plan.json` artifact."""
    errors: List[str] = []
    if not isinstance(plan, dict):
        return ["test_plan must be a JSON object"]

    for key in (
        "product_name",
        "release_stage",
        "visual_plan",
        "standards_plan",
        "perspective_plans",
        "journeys",
        "requirements",
    ):
        if key not in plan:
            errors.append(f"Missing required key: '{key}'")

    if "visual_plan" in plan and not isinstance(plan["visual_plan"], list):
        errors.append("'visual_plan' must be a list")
    if "standards_plan" in plan and not isinstance(plan["standards_plan"], dict):
        errors.append("'standards_plan' must be an object")
    if "journeys" in plan and not isinstance(plan["journeys"], list):
        errors.append("'journeys' must be a list")
    if "requirements" in plan and not isinstance(plan["requirements"], list):
        errors.append("'requirements' must be a list")

    p_plans = plan.get("perspective_plans")
    if isinstance(p_plans, dict):
        for pov in ALL_PERSPECTIVES:
            if pov not in p_plans:
                errors.append(f"perspective_plans missing '{pov}'")
    elif p_plans is not None:
        errors.append("'perspective_plans' must be an object keyed by perspective")

    return errors


def validate_standards_map(standards_map: Dict[str, Any]) -> List[str]:
    """Validate Step 2a `standards_map.json` artifact."""
    errors: List[str] = []
    if not isinstance(standards_map, dict):
        return ["standards_map must be a JSON object"]
    if not standards_map:
        return ["standards_map must contain at least one standard entry"]

    for key, entry in standards_map.items():
        if not isinstance(entry, dict):
            errors.append(f"Standard '{key}' must be an object")
            continue
        for req in ("id", "framework", "title", "criteria", "perspectives", "url"):
            if req not in entry:
                errors.append(f"Standard '{key}' missing field '{req}'")
        if "perspectives" in entry and not _is_str_list(entry["perspectives"]):
            errors.append(f"Standard '{key}'.perspectives must be a list of strings")
    return errors


def normalize_finding(
    raw: Dict[str, Any],
    perspective: str,
    allowed_standard_ids: set[str] | None = None,
    fallback_id: str = "ITEM-01",
) -> Dict[str, Any]:
    """Normalize a partial LLM or handoff finding so downstream compilers never crash."""
    f = dict(raw) if isinstance(raw, dict) else {}
    f["id"] = str(f.get("id") or fallback_id)
    f["perspective"] = perspective if perspective in ALL_PERSPECTIVES else str(f.get("perspective", "engineer"))
    sev = str(f.get("severity", "P2")).upper()
    f["severity"] = sev if sev in SEVERITIES else "P2"
    f["category"] = str(f.get("category") or "General")
    f["title"] = str(f.get("title") or f["id"])
    f["description"] = str(f.get("description") or "")
    f["impact"] = str(f.get("impact") or "Potential user, business, or reliability impact pending confirmation.")
    repro = f.get("repro_steps")
    if isinstance(repro, str):
        f["repro_steps"] = [repro]
    elif isinstance(repro, list):
        f["repro_steps"] = [str(x) for x in repro]
    else:
        f["repro_steps"] = []
    f["expected"] = str(f.get("expected") or "Behavior matches documented specification and applicable standards.")
    f["actual"] = str(f.get("actual") or "Gap or defect noted; verify in target environment.")
    f["recommendation"] = str(f.get("recommendation") or "Investigate and remediate with an automated regression check.")
    for list_key in ("evidence_refs", "evidence_quotes", "standard_refs", "flow_ids", "requirement_ids", "tags", "corroborated_by"):
        val = f.get(list_key)
        f[list_key] = [str(x) for x in val] if isinstance(val, list) else []
    if allowed_standard_ids is not None:
        f["standard_refs"] = [s for s in f["standard_refs"] if s in allowed_standard_ids]
    conf = str(f.get("confidence", "medium")).lower()
    f["confidence"] = conf if conf in CONFIDENCE_LEVELS else "medium"
    vstat = str(f.get("verification_status", "hypothesis_needs_verification"))
    f["verification_status"] = vstat if vstat in VERIFICATION_STATUSES else "hypothesis_needs_verification"
    f["user_archetype"] = str(f.get("user_archetype") or "")
    f["owner_role"] = str(f.get("owner_role") or "")
    f["effort"] = str(f.get("effort") or "M")
    f["test_type"] = str(f.get("test_type") or "manual")
    f["automation_hint"] = str(f.get("automation_hint") or "")
    f["duplicate_of"] = str(f.get("duplicate_of") or "")
    f["cluster_id"] = str(f.get("cluster_id") or "")
    f["is_fallback"] = bool(f.get("is_fallback", False))
    return f


def validate_finding(
    finding: Dict[str, Any],
    allowed_standard_ids: set[str] | None = None,
) -> List[str]:
    """Validate a single canonical finding object."""
    errors: List[str] = []
    if not isinstance(finding, dict):
        return ["Finding must be a JSON object"]

    fid = finding.get("id", "<unknown>")
    for req in (
        "id",
        "perspective",
        "severity",
        "category",
        "title",
        "description",
        "impact",
        "repro_steps",
        "expected",
        "actual",
        "recommendation",
    ):
        if req not in finding:
            errors.append(f"[{fid}] missing field '{req}'")

    if finding.get("perspective") not in ALL_PERSPECTIVES:
        errors.append(f"[{fid}] invalid perspective: {finding.get('perspective')}")
    if finding.get("severity") not in SEVERITIES:
        errors.append(f"[{fid}] invalid severity: {finding.get('severity')}")
    if finding.get("confidence", "medium") not in CONFIDENCE_LEVELS:
        errors.append(f"[{fid}] invalid confidence: {finding.get('confidence')}")
    if (
        finding.get("verification_status", "dossier_gap")
        not in VERIFICATION_STATUSES
    ):
        errors.append(
            f"[{fid}] invalid verification_status: {finding.get('verification_status')}"
        )
    if "repro_steps" in finding and not _is_str_list(finding["repro_steps"]):
        errors.append(f"[{fid}] repro_steps must be a list of strings")
    if "evidence_refs" in finding and not _is_str_list(finding["evidence_refs"]):
        errors.append(f"[{fid}] evidence_refs must be a list of strings")
    if "standard_refs" in finding:
        if not _is_str_list(finding["standard_refs"]):
            errors.append(f"[{fid}] standard_refs must be a list of strings")
        elif allowed_standard_ids is not None:
            for ref in finding["standard_refs"]:
                if ref not in allowed_standard_ids:
                    errors.append(f"[{fid}] unknown standard_ref: '{ref}'")
    return errors


def validate_perspective_report(
    report: Dict[str, Any],
    allowed_standard_ids: set[str] | None = None,
) -> List[str]:
    """Validate a single perspective agent output report."""
    errors: List[str] = []
    if not isinstance(report, dict):
        return ["Perspective report must be a JSON object"]

    for req in (
        "perspective",
        "role_title",
        "executive_summary",
        "readiness_score",
        "verdict",
        "strengths",
        "findings",
        "open_questions",
        "test_cases",
    ):
        if req not in report:
            errors.append(f"Perspective report missing '{req}'")

    if report.get("perspective") not in ALL_PERSPECTIVES:
        errors.append(f"Invalid perspective: {report.get('perspective')}")
    if report.get("verdict") not in DECISIONS:
        errors.append(f"Invalid verdict: {report.get('verdict')}")

    score = report.get("readiness_score")
    if not isinstance(score, (int, float)) or not (0 <= score <= 10):
        errors.append(f"readiness_score must be a number in [0, 10], got {score}")

    findings = report.get("findings")
    if isinstance(findings, list):
        for f in findings:
            errors.extend(validate_finding(f, allowed_standard_ids))
    else:
        errors.append("'findings' must be a list")

    return errors


def validate_review_scorecard(review: Dict[str, Any]) -> List[str]:
    """Validate an autorater `ReleaseBoardReview` scorecard."""
    errors: List[str] = []
    if not isinstance(review, dict):
        return ["Review scorecard must be a JSON object"]

    for req in ("Summary", "Strengths", "Weaknesses", "Decision", "Overall"):
        if req not in review:
            errors.append(f"Review missing required field '{req}'")

    if review.get("Decision") not in DECISIONS:
        errors.append(f"Invalid review Decision: {review.get('Decision')}")

    for axis, (lo, hi) in REVIEW_AXIS_LIMITS.items():
        if axis in review:
            val = review[axis]
            if not isinstance(val, (int, float)) or not (lo <= val <= hi):
                errors.append(f"Review axis '{axis}' must be in [{lo}, {hi}], got {val}")

    return errors


def validate_release_report(report: Dict[str, Any]) -> List[str]:
    """Validate final consolidated release report JSON."""
    errors: List[str] = []
    if not isinstance(report, dict):
        return ["Release report must be a JSON object"]

    for req in (
        "metadata",
        "executive_verdict",
        "perspectives",
        "canonical_findings",
        "tensions",
        "traceability_matrix",
        "review_history",
        "final_review",
    ):
        if req not in report:
            errors.append(f"Release report missing '{req}'")

    if isinstance(report.get("executive_verdict"), dict):
        decision = report["executive_verdict"].get("decision")
        if decision not in DECISIONS:
            errors.append(f"executive_verdict.decision invalid: {decision}")

    if isinstance(report.get("final_review"), dict):
        errors.extend(validate_review_scorecard(report["final_review"]))

    return errors

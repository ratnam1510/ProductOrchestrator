# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Step 4: CalibrationRefinementAgent (mirrors PaperOrchestra's ContentRefinementAgent).

Executes the iterative quality loop with PaperOrchestra's signature monotonic gate:
  - Overall score increased       -> ACCEPTED_SCORE_INCREASE (keep & continue)
  - Overall same, gain >= drop    -> ACCEPTED_NEUTRAL_IMPROVEMENT (keep & continue)
  - Overall decreased             -> REJECTED_SCORE_DECREASE (revert & stop)
  - Overall same, drop > gain     -> REJECTED_DEGRADATION (revert & stop)

Followed by a dedicated Formatting & Gate-Invariant Audit pass.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from autoraters.evidence_f1 import evaluate_citation_integrity
from autoraters.finding_dedup import (
    deduplicate_and_cluster,
    detect_inter_perspective_tensions,
)
from autoraters.perspective_depth import evaluate_perspective_depth
from autoraters.release_board_review import (
    compute_release_decision,
    perform_release_board_review,
)
from methods.prompts.format_audit_agent import FORMAT_AUDIT_SYSTEM_PROMPT
from methods.prompts.refinement_agent import REFINEMENT_AGENT_SYSTEM_PROMPT
from schemas.contracts import REVIEW_AXES, SEVERITIES, SEVERITY_LABELS
from utils.common_utils import write_json_file, write_text_file
from utils.json_utils import parse_worklog_and_payload
from utils.llm_backend_utils import call_llm


def build_traceability_matrix(
    test_plan: Dict[str, Any],
    canonical_findings: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build Requirement -> Flows -> Linked Findings -> Highest Severity -> Status."""
    active = [f for f in canonical_findings if not f.get("duplicate_of")]
    sev_order = {s: i for i, s in enumerate(SEVERITIES)}
    rows: List[Dict[str, Any]] = []
    for req in test_plan.get("requirements", []):
        rid = req["id"]
        linked = [f for f in active if rid in f.get("requirement_ids", [])]
        flows = sorted({fid for f in linked for fid in f.get("flow_ids", [])})
        highest = (
            min((f.get("severity", "P3") for f in linked), key=lambda s: sev_order.get(s, 3))
            if linked
            else "NONE"
        )
        gate_status = (
            "BLOCKED"
            if highest == "P0"
            else "CONDITIONAL"
            if highest == "P1"
            else "MONITOR"
            if highest in {"P2", "P3"}
            else "UNVERIFIED"
        )
        rows.append(
            {
                "requirement_id": rid,
                "title": req.get("title", ""),
                "priority": req.get("priority", "P1"),
                "flow_ids": flows,
                "finding_ids": [f["id"] for f in linked],
                "highest_severity": highest,
                "status": gate_status,
            }
        )
    return rows


def build_executive_verdict(
    canonical_findings: List[Dict[str, Any]],
    final_review: Dict[str, Any],
    perspective_reports: Dict[str, Dict[str, Any]],
    rubric: Dict[str, Any],
) -> Dict[str, Any]:
    active = [f for f in canonical_findings if not f.get("duplicate_of")]
    sev_counts = {s: sum(1 for f in active if f.get("severity") == s) for s in SEVERITIES}
    ver_counts = {
        "verified_evidence": sum(1 for f in active if f.get("verification_status") == "verified_evidence"),
        "dossier_gap": sum(1 for f in active if f.get("verification_status") == "dossier_gap"),
        "hypothesis_needs_verification": sum(1 for f in active if f.get("verification_status") == "hypothesis_needs_verification"),
    }
    weights = rubric.get("perspective_weights", {})
    w_sum = 0.0
    weighted_score = 0.0
    for pov, rep in perspective_reports.items():
        w = float(weights.get(pov, 1.0))
        w_sum += w
        weighted_score += w * float(rep.get("readiness_score", 0.0))
    product_readiness = round(weighted_score / max(1e-6, w_sum), 2)

    decision = compute_release_decision(active, float(final_review.get("Overall", 0)), rubric)
    blockers = [
        {"id": f["id"], "perspective": f["perspective"], "title": f["title"]}
        for f in active
        if f.get("severity") == "P0"
    ]
    conditions = [
        {"id": f["id"], "perspective": f["perspective"], "title": f["title"], "owner": f.get("owner_role", "")}
        for f in active
        if f.get("severity") == "P1"
    ]
    pov_scores = {
        pov: float(rep.get("readiness_score", 0.0))
        for pov, rep in perspective_reports.items()
    }
    score_range = ""
    if pov_scores:
        lo_pov = min(pov_scores, key=pov_scores.get)
        hi_pov = max(pov_scores, key=pov_scores.get)
        score_range = f" (ranging from {lo_pov} {pov_scores[lo_pov]:.1f}/10 to {hi_pov} {pov_scores[hi_pov]:.1f}/10)"
    return {
        "decision": decision,
        "product_readiness_score": product_readiness,
        "report_quality_score": float(final_review.get("Overall", 0)),
        "confidence": int(final_review.get("Confidence", 3)),
        "severity_counts": sev_counts,
        "verification_counts": ver_counts,
        "total_canonical_findings": len(active),
        "total_linked_duplicates": sum(1 for f in canonical_findings if f.get("duplicate_of")),
        "blockers": blockers,
        "conditions_for_ship": conditions,
        "rationale": (
            f"Decision is {decision}: {sev_counts['P0']} P0 blocker(s), {sev_counts['P1']} P1 condition(s), "
            f"weighted product readiness {product_readiness}/10 across {len(pov_scores)} perspective(s){score_range}."
        ),
    }


def _enrich_report_offline(
    report: Dict[str, Any],
    test_plan: Dict[str, Any],
    standards_map: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Deterministic calibration pass improving repro/automation/traceability hygiene."""
    candidate = copy.deepcopy(report)
    actions: List[str] = []
    calibrated: List[str] = []
    added_auto: List[str] = []
    flows = [j["id"] for j in test_plan.get("journeys", [])]
    reqs = [r["id"] for r in test_plan.get("requirements", [])]

    for f in candidate["canonical_findings"]:
        if f.get("duplicate_of"):
            continue
        changed = False
        if len(f.get("repro_steps", [])) < 2:
            f.setdefault("repro_steps", []).append(
                f"Capture staging evidence (screenshot, log, or trace) confirming `{f['id']}` behavior."
            )
            changed = True
        if not f.get("automation_hint"):
            f["automation_hint"] = f"Add automated {f.get('test_type', 'e2e')} regression test covering `{f['id']}`."
            added_auto.append(f["id"])
            changed = True
        if not f.get("flow_ids") and flows:
            f["flow_ids"] = [flows[0]]
            changed = True
        if not f.get("requirement_ids") and reqs:
            f["requirement_ids"] = [reqs[0]]
            changed = True
        if not f.get("owner_role"):
            f["owner_role"] = "PM" if f["perspective"] == "product_manager" else "Backend"
            changed = True
        if not f.get("effort"):
            f["effort"] = "M"
            changed = True
        # Drop any non-verified standard IDs defensively
        orig_stds = f.get("standard_refs", [])
        clean_stds = [s for s in orig_stds if s in standards_map]
        if len(clean_stds) != len(orig_stds):
            f["standard_refs"] = clean_stds
            changed = True
        if changed:
            calibrated.append(f"{f['id']}: tightened metadata/traceability/repro")

    # Refresh tension detection & traceability
    new_tensions = detect_inter_perspective_tensions(candidate["canonical_findings"])
    if len(new_tensions) >= len(candidate.get("tensions", [])):
        candidate["tensions"] = new_tensions
        actions.append(f"Verified {len(new_tensions)} inter-perspective tension(s).")

    candidate["traceability_matrix"] = build_traceability_matrix(
        test_plan, candidate["canonical_findings"]
    )
    worklog = {
        "addressed_weaknesses": ["Tightened finding reproducibility, automation hints, and requirement traceability."],
        "calibrated_findings": calibrated,
        "added_automation_hints": added_auto,
        "actions_taken": actions + [f"Calibrated {len(calibrated)} canonical finding(s)."],
    }
    return candidate, worklog


def _compare_scores(old_rev: Dict[str, Any], new_rev: Dict[str, Any]) -> Dict[str, Any]:
    old_overall = float(old_rev.get("Overall", 0))
    new_overall = float(new_rev.get("Overall", 0))
    gain = 0.0
    drop = 0.0
    deltas: Dict[str, float] = {}
    for axis in REVIEW_AXES:
        d = float(new_rev.get(axis, 0)) - float(old_rev.get(axis, 0))
        deltas[axis] = round(d, 2)
        if d > 0:
            gain += d
        elif d < 0:
            drop += abs(d)
    if new_overall > old_overall:
        outcome = "ACCEPTED_SCORE_INCREASE"
        accept = True
    elif new_overall < old_overall:
        outcome = "REJECTED_SCORE_DECREASE"
        accept = False
    elif drop > gain:
        outcome = "REJECTED_DEGRADATION"
        accept = False
    else:
        outcome = "ACCEPTED_NEUTRAL_IMPROVEMENT"
        accept = True
    return {
        "accept": accept,
        "outcome": outcome,
        "overall_before": old_overall,
        "overall_after": new_overall,
        "total_gain": round(gain, 2),
        "total_drop": round(drop, 2),
        "deltas": deltas,
    }


def _evaluate_exit_checklist(
    report: Dict[str, Any],
    checklist: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Evaluate target template's `checklist.json` exit criteria against actual findings."""
    checks = (checklist or {}).get("exit_checks", [])
    if not checks:
        return []
    active = [f for f in report.get("canonical_findings", []) if not f.get("duplicate_of")]
    p0_count = sum(1 for f in active if f.get("severity") == "P0")
    results: List[Dict[str, Any]] = []
    for item in checks:
        il = item.lower()
        if "zero open p0" in il:
            status = "PASS" if p0_count == 0 else "FAIL"
            note = f"{p0_count} open P0 blocker(s)."
        elif "prompt injection" in il:
            hits = [f["id"] for f in active if any(w in f"{f.get('title','')} {f.get('category','')} {f.get('description','')}".lower() for w in ("prompt injection", "prompt-injection", "jailbreak", "indirect prompt", "untrusted input"))]
            status = "FAIL" if any(f["severity"] == "P0" and f["id"] in hits for f in active) else ("CONDITIONAL" if hits else "NEEDS_VERIFICATION")
            note = f"Linked finding(s): {', '.join(hits)}" if hits else "No matching verified evidence yet."
        elif any(k in il for k in ("security", "auth", "multi-tenan", "p1")):
            hits = [f["id"] for f in active if f.get("severity") in {"P0", "P1"} and any(w in f"{f.get('title','')} {f.get('category','')}".lower() for w in ("security", "rbac", "tenant", "auth", "ssrf", "privacy", "pii", "gdpr", "session"))]
            status = "FAIL" if any(f["severity"] == "P0" and f["id"] in hits for f in active) else ("CONDITIONAL" if hits else "NEEDS_VERIFICATION")
            note = f"Linked finding(s): {', '.join(hits)}" if hits else "No matching verified evidence yet."
        elif any(k in il for k in ("slo", "alert", "runbook", "rollback", "kill switch", "feature flag")):
            hits = [f["id"] for f in active if any(w in f"{f.get('title','')} {f.get('category','')}".lower() for w in ("slo", "latency", "runbook", "rollback", "alert", "feature flag"))]
            status = "CONDITIONAL" if hits else "NEEDS_VERIFICATION"
            note = f"Linked finding(s): {', '.join(hits)}" if hits else "Verify runbook/rollback drill in staging."
        elif any(k in il for k in ("wcag", "keyboard", "mobile", "contrast", "core web vitals", "lcp", "inp", "cls")):
            hits = [f["id"] for f in active if any(w in f"{f.get('title','')} {f.get('category','')}".lower() for w in ("wcag", "keyboard", "aria", "contrast", "mobile", "overflow", "cls", "lcp", "latency"))]
            status = "CONDITIONAL" if hits else "NEEDS_VERIFICATION"
            note = f"Linked finding(s): {', '.join(hits)}" if hits else "Run axe/Lighthouse CI check."
        elif any(k in il for k in ("telemetry", "funnel", "eval", "idempot", "rate limit", "rfc 9457", "webhook", "pricing", "onboarding", "export", "training", "retention")):
            kws = [k for k in ("telemetry", "funnel", "eval", "idempot", "rate limit", "rfc", "webhook", "pricing", "quota", "onboarding", "export", "training", "retention", "gdpr") if k in il]
            hits = [f["id"] for f in active if any(w in f"{f.get('title','')} {f.get('description','')}".lower() for w in kws)]
            status = "FAIL" if any(f["severity"] == "P0" and f["id"] in hits for f in active) else ("CONDITIONAL" if hits else "NEEDS_VERIFICATION")
            note = f"Linked finding(s): {', '.join(hits)}" if hits else "Confirm with live verification evidence."
        else:
            status = "NEEDS_VERIFICATION"
            note = "Manual sign-off required."
        results.append({"criterion": item, "status": status, "note": note})
    return results


def _format_and_gate_audit(
    report: Dict[str, Any],
    standards_map: Dict[str, Any],
    rubric: Dict[str, Any],
    valid_source_refs: set[str],
    checklist: Optional[Dict[str, Any]] = None,
    template_md: str = "",
    mode: str = "offline",
    model_name: str = "gemini-2.5-pro",
    provider: Optional[str] = None,
) -> Dict[str, Any]:
    """Dedicated final structural/format/invariant audit pass (mirrors format loop)."""
    issues: List[str] = []
    auto_fixed: List[str] = []
    active = [f for f in report["canonical_findings"] if not f.get("duplicate_of")]

    # Invariant: NEVER SHIP with open P0
    p0_count = sum(1 for f in active if f.get("severity") == "P0")
    if p0_count > 0 and report["executive_verdict"]["decision"] == "SHIP":
        report["executive_verdict"]["decision"] = "BLOCK"
        auto_fixed.append("Enforced BLOCK decision because open P0 findings exist.")

    # Ensure every finding has valid severity label
    for f in active:
        if f.get("severity") not in SEVERITY_LABELS:
            f["severity"] = "P2"
            auto_fixed.append(f"{f.get('id')}: defaulted invalid severity to P2.")

    # Check template mandatory H2 sections exist conceptually in report data
    expected_headings = [
        line.lstrip("#").strip()
        for line in (template_md or "").splitlines()
        if line.startswith("## ")
    ]

    cite_stats = evaluate_citation_integrity(active, standards_map, valid_source_refs)
    if cite_stats["invalid_standard_refs"]:
        issues.append(f"Unverified standard refs: {cite_stats['invalid_standard_refs']}")

    depth_stats = evaluate_perspective_depth(report["perspectives"])
    if depth_stats["perspectives_present"] < depth_stats["perspectives_expected"]:
        issues.append(
            f"Only {depth_stats['perspectives_present']}/{depth_stats['perspectives_expected']} perspectives present."
        )

    checklist_results = _evaluate_exit_checklist(report, checklist)
    report["exit_checklist"] = checklist_results

    llm_audit: Dict[str, Any] = {}
    if mode == "api":
        try:
            prompt = (
                f"TEMPLATE HEADINGS:\n{json.dumps(expected_headings)}\n\n"
                f"EXECUTIVE VERDICT:\n{json.dumps(report['executive_verdict'], indent=2)}\n\n"
                f"CHECKLIST RESULTS:\n{json.dumps(checklist_results, indent=2)}\n\n"
                f"SAMPLE FINDINGS ({len(active)} total):\n{json.dumps(active[:15], indent=2)[:12000]}"
            )
            res = call_llm(
                prompt=prompt,
                model_name=model_name,
                system_instruction=FORMAT_AUDIT_SYSTEM_PROMPT,
                temperature=0.1,
                provider=provider,
                return_json=True,
            )
            llm_audit = res.get("parsed_response") or {}
            for iss in llm_audit.get("issues", []):
                if isinstance(iss, str) and iss not in issues:
                    issues.append(iss)
        except Exception as exc:
            llm_audit = {"warning": f"LLM format audit skipped: {exc}"}

    return {
        "checks_passed": len(issues) == 0,
        "template_headings_checked": expected_headings,
        "citation_integrity": cite_stats,
        "perspective_depth": depth_stats,
        "checklist_summary": {
            "total": len(checklist_results),
            "fail": sum(1 for c in checklist_results if c["status"] == "FAIL"),
            "conditional": sum(1 for c in checklist_results if c["status"] == "CONDITIONAL"),
            "pass": sum(1 for c in checklist_results if c["status"] == "PASS"),
        },
        "issues": issues,
        "auto_fixed": auto_fixed,
        "llm_audit": llm_audit,
    }


class CalibrationRefinementAgent:
    def __init__(
        self,
        mode: str = "offline",
        model_name: str = "gemini-2.5-pro",
        provider: Optional[str] = None,
        max_reflections: int = 2,
    ):
        self.mode = mode
        self.model_name = model_name
        self.provider = provider
        self.max_reflections = max_reflections

    def run(
        self,
        metadata: Dict[str, Any],
        test_plan: Dict[str, Any],
        standards_map: Dict[str, Any],
        perspective_reports: Dict[str, Dict[str, Any]],
        rubric: Dict[str, Any],
        valid_source_refs: set[str],
        work_dir: str | Path,
        checklist: Optional[Dict[str, Any]] = None,
        template_md: str = "",
        handoff_dir: Optional[str | Path] = None,
    ) -> Dict[str, Any]:
        out = Path(work_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "peer_reviews").mkdir(parents=True, exist_ok=True)

        # Combine & deduplicate all findings across perspectives
        all_findings: List[Dict[str, Any]] = []
        for pov in perspective_reports:
            for f in perspective_reports[pov].get("findings", []):
                all_findings.append(f)

        canonical_findings, dedup_stats = deduplicate_and_cluster(all_findings)
        tensions = detect_inter_perspective_tensions(canonical_findings)
        traceability = build_traceability_matrix(test_plan, canonical_findings)

        current_report: Dict[str, Any] = {
            "metadata": metadata,
            "test_plan": test_plan,
            "perspectives": perspective_reports,
            "canonical_findings": canonical_findings,
            "dedup_stats": dedup_stats,
            "tensions": tensions,
            "traceability_matrix": traceability,
            "review_history": [],
        }

        # Step 4.0: Baseline ReleaseBoardReview (v0)
        current_review = perform_release_board_review(
            current_report,
            standards_map,
            rubric=rubric,
            valid_source_refs=valid_source_refs,
            mode=self.mode,
            model_name=self.model_name,
            provider=self.provider,
        )
        write_json_file(out / "peer_reviews" / "review_v0.json", current_review)
        current_report["review_history"].append(
            {
                "label": "v0",
                "round": 0,
                "overall": float(current_review.get("Overall", 0)),
                "decision": current_review.get("Decision"),
                "outcome": "BASELINE",
                "worklog": {"actions_taken": ["Initial ensemble ReleaseBoardReview baseline."]},
            }
        )

        # Emit refinement handoff prompt when running in handoff mode
        if self.mode == "handoff" and handoff_dir is not None:
            h_prompt = (
                f"# SYSTEM\n\n{REFINEMENT_AGENT_SYSTEM_PROMPT}\n\n# USER\n\n"
                f"REVIEW FEEDBACK:\n```json\n{json.dumps(current_review, indent=2)}\n```\n\n"
                f"ALLOWED STANDARD IDS:\n{json.dumps(sorted(standards_map.keys()))}\n\n"
                f"CANONICAL FINDINGS:\n```json\n{json.dumps([f for f in current_report['canonical_findings'] if not f.get('duplicate_of')], indent=2)[:28000]}\n```\n"
            )
            write_text_file(Path(handoff_dir) / "refinement_prompt.md", h_prompt)

        # Step 4.1..N: Monotonic Iterative Refinement Loop
        for i in range(self.max_reflections):
            round_num = i + 1
            if self.mode == "api":
                active_cf = [f for f in current_report["canonical_findings"] if not f.get("duplicate_of")]
                compact_cf = [
                    {
                        "id": f.get("id"),
                        "perspective": f.get("perspective"),
                        "severity": f.get("severity"),
                        "category": f.get("category"),
                        "title": f.get("title"),
                        "verification_status": f.get("verification_status"),
                        "evidence_refs": f.get("evidence_refs", []),
                        "standard_refs": f.get("standard_refs", []),
                        "flow_ids": f.get("flow_ids", []),
                        "requirement_ids": f.get("requirement_ids", []),
                        "owner_role": f.get("owner_role"),
                        "effort": f.get("effort"),
                        "automation_hint": f.get("automation_hint", ""),
                        "repro_steps": f.get("repro_steps", [])[:4],
                        "recommendation": f.get("recommendation", ""),
                    }
                    for f in active_cf
                ]
                prompt = (
                    f"REFLECTION ITERATION {round_num}.\n\n"
                    f"REVIEW FEEDBACK:\n```json\n{json.dumps(current_review, indent=2)}\n```\n\n"
                    f"ALLOWED STANDARD IDS:\n{json.dumps(sorted(standards_map.keys()))}\n\n"
                    f"CURRENT REPORT PAYLOAD (ALL {len(compact_cf)} CANONICAL FINDINGS, COMPLETE VALID JSON):\n"
                    f"```json\n{json.dumps({'canonical_findings': compact_cf, 'tensions': current_report['tensions']}, indent=2)}\n```"
                )
                try:
                    res = call_llm(
                        prompt=prompt,
                        model_name=self.model_name,
                        system_instruction=REFINEMENT_AGENT_SYSTEM_PROMPT,
                        temperature=0.2,
                        provider=self.provider,
                        return_json=False,
                    )
                    parsed = parse_worklog_and_payload(res["raw_response"])
                    candidate = copy.deepcopy(current_report)
                    if isinstance(parsed.get("payload"), dict):
                        new_cf = parsed["payload"].get("canonical_findings")
                        if isinstance(new_cf, list) and new_cf:
                            # Keep linked duplicates alongside updated canonical items
                            dupes = [f for f in current_report["canonical_findings"] if f.get("duplicate_of")]
                            candidate["canonical_findings"] = new_cf + dupes
                        if isinstance(parsed["payload"].get("tensions"), list):
                            candidate["tensions"] = parsed["payload"]["tensions"]
                    worklog = parsed.get("worklog", {})
                except Exception as exc:
                    candidate, worklog = _enrich_report_offline(current_report, test_plan, standards_map)
                    worklog["actions_taken"].append(f"LLM fallback triggered: {exc}")
            else:
                candidate, worklog = _enrich_report_offline(current_report, test_plan, standards_map)

            new_review = perform_release_board_review(
                candidate,
                standards_map,
                rubric=rubric,
                valid_source_refs=valid_source_refs,
                mode=self.mode,
                model_name=self.model_name,
                provider=self.provider,
            )
            write_json_file(out / "peer_reviews" / f"review_v{round_num}.json", new_review)

            cmp = _compare_scores(current_review, new_review)
            entry = {
                "label": f"v{round_num}",
                "round": round_num,
                "overall": cmp["overall_after"],
                "decision": new_review.get("Decision"),
                **cmp,
                "worklog": worklog,
            }
            current_report["review_history"].append(entry)

            if cmp["accept"]:
                history_snapshot = current_report["review_history"]
                current_report = candidate
                current_report["review_history"] = history_snapshot
                current_review = new_review
            else:
                # PaperOrchestra rule: STOP & revert on score decrease / degradation!
                break

        # Finalize executive verdict & format/invariant audit
        current_report["final_review"] = current_review
        current_report["executive_verdict"] = build_executive_verdict(
            current_report["canonical_findings"],
            current_review,
            perspective_reports,
            rubric,
        )
        current_report["format_audit"] = _format_and_gate_audit(
            current_report,
            standards_map,
            rubric,
            valid_source_refs,
            checklist=checklist,
            template_md=template_md,
            mode=self.mode,
            model_name=self.model_name,
            provider=self.provider,
        )

        write_json_file(out / "refinement_worklog.json", current_report["review_history"])
        return current_report

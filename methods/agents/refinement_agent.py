# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Step 4: Adversarial Refuter Pass + Gate/Format Audit.

Replaces the old zero-lift self-refinement loop with a fresh adversarial refuter
per canonical finding whose sole job is to try to DISPROVE the finding against
real code/evidence and emit a transparent kill list (`KILL` / `DOWNGRADE` / `KEEP`).
"""

from __future__ import annotations

import copy
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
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
from methods.prompts.refinement_agent import (
    REFINEMENT_AGENT_SYSTEM_PROMPT,
    REFUTER_SYSTEM_PROMPT,
)
from schemas.contracts import REVIEW_AXES, SEVERITIES, SEVERITY_LABELS
from utils.common_utils import (
    combined_dossier_text,
    write_json_file,
    write_text_file,
)
from utils.json_utils import load_agent_response, parse_worklog_and_payload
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
    mode: str = "heuristic",
    model_name: Optional[str] = None,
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


_SEVERITY_RANK: Dict[str, int] = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


# Refuter evidence budget: large enough for real files, small enough for one prompt.
EXCERPT_MAX_FILES = 6
EXCERPT_FILE_CHARS = 6000
EXCERPT_TOTAL_CHARS = 20000
EXCERPT_CONTEXT_LINES = 12
_REF_WITH_LINES = re.compile(r"^(?P<path>.+?):(?P<start>\d+)(?:-(?P<end>\d+))?$")


def _resolve_ref(ref: str, roots: List[Path]) -> Tuple[Optional[Path], List[Tuple[int, int]]]:
    """Map `file`, `file:12` or `file:12-20` to an existing file and 1-based line spans."""
    m = _REF_WITH_LINES.match(ref.strip())
    rel, spans = (m.group("path"), [(int(m.group("start")), int(m.group("end") or m.group("start")))]) if m else (ref.strip(), [])
    for root in roots:
        p = root / rel
        if p.is_file():
            return p, spans
    return None, spans


def _excerpt_file(rel: str, text: str, spans: List[Tuple[int, int]], quotes: List[str], budget: int) -> str:
    """Numbered lines around the cited lines/quotes; every cut is marked, never silent."""
    lines = text.splitlines()
    n = len(lines)
    numbered = [f"{i + 1:>5}| {ln}" for i, ln in enumerate(lines)]
    if len("\n".join(numbered)) <= budget:
        return f"=== {rel} (complete, {n} lines) ===\n" + "\n".join(numbered)

    anchors = list(spans)
    for q in quotes:
        q_low = " ".join(q.lower().split())
        if len(q_low) < 4:
            continue
        for i, ln in enumerate(lines):
            if q_low[:80] in " ".join(ln.lower().split()):
                anchors.append((i + 1, i + 1))
                break
    if not anchors:
        anchors = [(1, 1)]  # nothing to anchor on: show the head, and say so
    windows = sorted((max(1, s - EXCERPT_CONTEXT_LINES), min(n, e + EXCERPT_CONTEXT_LINES)) for s, e in anchors)
    merged: List[List[int]] = []
    for s, e in windows:
        if merged and s <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])

    out: List[str] = []
    used = 0
    shown_to = 0
    for s, e in merged:
        if s > shown_to + 1:
            out.append(f"[... lines {shown_to + 1}-{s - 1} not shown ...]")
        for i in range(s - 1, e):
            if used + len(numbered[i]) > budget:
                out.append(f"[... lines {i + 1}-{n} not shown: excerpt budget reached ...]")
                return f"=== {rel} (PARTIAL: {n} lines total) ===\n" + "\n".join(out)
            out.append(numbered[i])
            used += len(numbered[i]) + 1
        shown_to = e
    if shown_to < n:
        out.append(f"[... lines {shown_to + 1}-{n} not shown ...]")
    return f"=== {rel} (PARTIAL: {n} lines total) ===\n" + "\n".join(out)


def _collect_evidence_excerpt(
    finding: Dict[str, Any],
    dossier: Optional[Dict[str, Any]],
) -> str:
    """Evidence for one refuter: each cited file, cut around the cited lines or quotes."""
    if not dossier:
        return "(No dossier context provided.)"
    roots = [Path(dossier.get("root", "."))]
    if dossier.get("code_dir"):
        roots.append(Path(dossier["code_dir"]))
    quotes = [str(q) for q in finding.get("evidence_quotes", []) if str(q).strip()]
    refs = [str(r) for r in finding.get("evidence_refs", [])]

    by_file: Dict[Path, Tuple[str, List[Tuple[int, int]]]] = {}
    missing: List[str] = []
    for ref in refs:
        path, spans = _resolve_ref(ref, roots)
        if path is None:
            missing.append(ref)
            continue
        rel, prev = by_file.get(path, (ref.split(":")[0], []))
        by_file[path] = (rel, prev + spans)

    chunks: List[str] = []
    files = list(by_file.items())
    per_file = max(1500, min(EXCERPT_FILE_CHARS, EXCERPT_TOTAL_CHARS // max(1, min(len(files), EXCERPT_MAX_FILES))))
    for path, (rel, spans) in files[:EXCERPT_MAX_FILES]:
        text = path.read_text(encoding="utf-8", errors="replace")
        chunks.append(_excerpt_file(rel, text, spans, quotes, per_file))
    if len(files) > EXCERPT_MAX_FILES:
        chunks.append("[... evidence files not shown: " + ", ".join(r for _, (r, _) in files[EXCERPT_MAX_FILES:]) + " ...]")
    if missing:
        chunks.append("[Cited but not found in this prompt: " + ", ".join(missing) + "]")
    if not by_file:
        ctx = combined_dossier_text(dossier, max_chars=EXCERPT_TOTAL_CHARS)
        note = " (PARTIAL: dossier cut at the excerpt budget)" if len(ctx) >= EXCERPT_TOTAL_CHARS else ""
        chunks.append(f"=== Dossier context{note} ===\n{ctx}")
    if quotes:
        chunks.insert(0, "Quotes the finding relies on:\n" + "\n".join(f"- \"{q}\"" for q in quotes))
    return "\n\n".join(chunks)


def _refute_one_llm(
    finding: Dict[str, Any],
    dossier: Optional[Dict[str, Any]],
    model_name: str,
    provider: Optional[str],
) -> Dict[str, Any]:
    """Run a fresh, isolated adversarial LLM refuter against ONE finding."""
    fid = str(finding.get("id", ""))
    sev = str(finding.get("severity", "P2"))
    excerpt = _collect_evidence_excerpt(finding, dossier)
    prompt = (
        f"CANDIDATE FINDING TO DISPROVE:\n```json\n"
        f"{json.dumps({k: finding.get(k) for k in ('id', 'perspective', 'severity', 'category', 'title', 'description', 'expected', 'actual', 'evidence_refs', 'verification_status', 'confidence')}, indent=2)}\n```\n\n"
        f"REAL EVIDENCE / CODE EXCERPTS:\n{excerpt}\n"
    )
    try:
        res = call_llm(
            prompt=prompt,
            model_name=model_name,
            system_instruction=REFUTER_SYSTEM_PROMPT,
            temperature=0.0,
            provider=provider,
            return_json=True,
        )
        parsed = res.get("parsed_response") or {}
        verdict = str(parsed.get("verdict", "KEEP")).upper()
        if verdict not in {"KILL", "DOWNGRADE", "KEEP"}:
            verdict = "KEEP"
        new_sev = str(parsed.get("new_severity", sev)).upper()
        if new_sev not in _SEVERITY_RANK:
            new_sev = sev
        if verdict == "DOWNGRADE" and _SEVERITY_RANK[new_sev] <= _SEVERITY_RANK.get(sev, 2):
            new_sev = SEVERITIES[min(3, _SEVERITY_RANK.get(sev, 2) + 1)]
        return {
            "finding_id": fid,
            "verdict": verdict,
            "new_severity": new_sev if verdict == "DOWNGRADE" else sev,
            "reason": str(parsed.get("reason") or "Reviewed by adversarial refuter."),
            "evidence_cited": [str(x) for x in parsed.get("evidence_cited", [])] if isinstance(parsed.get("evidence_cited"), list) else [],
        }
    except Exception as exc:
        # Never silently delete a real defect on transient refuter failure
        return {
            "finding_id": fid,
            "verdict": "KEEP",
            "new_severity": sev,
            "reason": f"Refuter call failed ({exc}); kept conservatively.",
            "evidence_cited": [],
        }


def run_adversarial_refuter_pass(
    canonical_findings: List[Dict[str, Any]],
    dossier: Optional[Dict[str, Any]] = None,
    mode: str = "api",
    model_name: Optional[str] = None,
    provider: Optional[str] = None,
    max_workers: int = 4,
    handoff_dir: Optional[str | Path] = None,
    max_handoff_prompts: int = 40,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """Run a fresh adversarial refuter per active canonical finding and return kill list."""
    active = [copy.deepcopy(f) for f in canonical_findings if not f.get("duplicate_of")]
    dupes = [copy.deepcopy(f) for f in canonical_findings if f.get("duplicate_of")]

    verdicts: Dict[str, Dict[str, Any]] = {}
    pending: List[str] = []
    if mode != "handoff":
        with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(active) or 1))) as ex:
            futs = {
                ex.submit(_refute_one_llm, f, dossier, model_name, provider): f["id"]
                for f in active
            }
            for fut in as_completed(futs):
                fid = futs[fut]
                verdicts[fid] = fut.result()
    else:
        h_dir = Path(handoff_dir)
        h_dir.mkdir(parents=True, exist_ok=True)
        for idx, f in enumerate(active):
            fid = str(f["id"])
            safe_fid = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in fid)
            resp_path = h_dir / f"refuter_{safe_fid}_response.json"
            if idx < max_handoff_prompts:
                excerpt = _collect_evidence_excerpt(f, dossier)
                prompt_text = (
                    f"# SYSTEM\n\n{REFUTER_SYSTEM_PROMPT}\n\n# USER\n\n"
                    f"CANDIDATE FINDING TO DISPROVE:\n```json\n{json.dumps(f, indent=2)}\n```\n\n"
                    f"REAL EVIDENCE / CODE EXCERPTS:\n{excerpt}\n"
                )
                write_text_file(h_dir / f"refuter_{safe_fid}_prompt.md", prompt_text)
            if idx >= max_handoff_prompts:
                verdicts[fid] = {"finding_id": fid, "verdict": "KEEP", "new_severity": f.get("severity", "P2"),
                                 "reason": f"Not refuted: over the {max_handoff_prompts}-prompt cap.", "evidence_cited": []}
            elif (parsed := load_agent_response(resp_path)) is not None:
                v = str(parsed.get("verdict", "KEEP")).upper()
                if v not in {"KILL", "DOWNGRADE", "KEEP"}:
                    v = "KEEP"
                ns = str(parsed.get("new_severity", f.get("severity", "P2"))).upper()
                if ns not in _SEVERITY_RANK:
                    ns = f.get("severity", "P2")
                verdicts[fid] = {
                    "finding_id": fid,
                    "verdict": v,
                    "new_severity": ns,
                    "reason": str(parsed.get("reason") or "External adversarial refuter verdict."),
                    "evidence_cited": parsed.get("evidence_cited", []) if isinstance(parsed.get("evidence_cited"), list) else [],
                }
            else:
                pending.append(fid)

    surviving: List[Dict[str, Any]] = []
    kill_list: List[Dict[str, Any]] = []
    refuter_log: List[Dict[str, Any]] = []
    downgraded = 0

    for f in active:
        fid = f["id"]
        v = verdicts.get(fid, {"finding_id": fid, "verdict": "KEEP", "new_severity": f.get("severity", "P2"), "reason": "No verdict returned.", "evidence_cited": []})
        if v["verdict"] == "KILL":
            kill_list.append(
                {
                    "id": fid,
                    "perspective": f.get("perspective", ""),
                    "severity": f.get("severity", "P2"),
                    "title": f.get("title", ""),
                    "reason": v["reason"],
                    "evidence_cited": v.get("evidence_cited", []),
                }
            )
            refuter_log.append({"id": fid, "verdict": "KILL", "from_severity": f.get("severity"), "to_severity": None, "reason": v["reason"]})
        elif v["verdict"] == "DOWNGRADE" and _SEVERITY_RANK.get(v["new_severity"], 2) > _SEVERITY_RANK.get(f.get("severity", "P2"), 2):
            old_sev = f.get("severity", "P2")
            f["severity"] = v["new_severity"]
            f["refuter_note"] = f"Downgraded {old_sev}→{v['new_severity']}: {v['reason']}"
            downgraded += 1
            surviving.append(f)
            refuter_log.append({"id": fid, "verdict": "DOWNGRADE", "from_severity": old_sev, "to_severity": v["new_severity"], "reason": v["reason"]})
        else:
            surviving.append(f)
            refuter_log.append({"id": fid, "verdict": "KEEP", "from_severity": f.get("severity"), "to_severity": f.get("severity"), "reason": v["reason"]})

    # Drop any duplicate link pointing at a killed canonical lead
    killed_ids = {k["id"] for k in kill_list}
    kept_dupes = [d for d in dupes if d.get("duplicate_of") not in killed_ids]
    summary = {
        "checked": len(active),
        "killed": len(kill_list),
        "downgraded": downgraded,
        "kept": len(surviving),
        "pending": pending,
    }
    return surviving + kept_dupes, kill_list, refuter_log, summary


class CalibrationRefinementAgent:
    def __init__(
        self,
        mode: str = "api",
        model_name: Optional[str] = None,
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
        dossier: Optional[Dict[str, Any]] = None,
        max_workers: int = 4,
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
            "refuter_kill_list": [],
            "refuter_log": [],
            "refuter_summary": {"checked": 0, "killed": 0, "downgraded": 0, "kept": len([f for f in canonical_findings if not f.get("duplicate_of")])},
            "review_history": [],
        }

        # Step 4.0: Baseline ReleaseBoardReview (v0)
        v0_review = perform_release_board_review(
            current_report,
            standards_map,
            rubric=rubric,
            valid_source_refs=valid_source_refs,
            mode="heuristic",  # plain-code baseline scorecard
            model_name=self.model_name,
            provider=self.provider,
        )
        write_json_file(out / "peer_reviews" / "review_v0.json", v0_review)
        current_report["review_history"].append(
            {
                "label": "v0",
                "round": 0,
                "overall": float(v0_review.get("Overall", 0)),
                "decision": v0_review.get("Decision"),
                "outcome": "BASELINE",
                "worklog": {"actions_taken": ["Pre-refuter baseline scorecard."]},
            }
        )

        # Step 4.1: Fresh Adversarial Refuter Pass per finding (unless ablated via max_reflections=0)
        current_review = v0_review
        if self.max_reflections > 0:
            refuted_findings, kill_list, refuter_log, refuter_summary = run_adversarial_refuter_pass(
                canonical_findings=current_report["canonical_findings"],
                dossier=dossier,
                mode=self.mode,
                model_name=self.model_name,
                provider=self.provider,
                max_workers=max_workers,
                handoff_dir=handoff_dir,
            )
            current_report["canonical_findings"] = refuted_findings
            current_report["refuter_kill_list"] = kill_list
            current_report["refuter_log"] = refuter_log
            current_report["refuter_summary"] = refuter_summary
            current_report["tensions"] = detect_inter_perspective_tensions(refuted_findings)
            current_report["traceability_matrix"] = build_traceability_matrix(test_plan, refuted_findings)

            write_json_file(out / "refuter_kill_list.json", {"summary": refuter_summary, "kill_list": kill_list, "log": refuter_log})
            md_lines = [
                "# Adversarial Refuter Kill List",
                "",
                f"- **Checked:** {refuter_summary['checked']} · **Killed:** {refuter_summary['killed']} · **Downgraded:** {refuter_summary['downgraded']} · **Kept:** {refuter_summary['kept']}",
                "",
            ]
            if kill_list:
                for k in kill_list:
                    md_lines.append(f"- **KILLED `{k['id']}`** ({k['severity']}, {k['perspective']}): {k['title']} — {k['reason']}")
            else:
                md_lines.append("- No findings disproved/killed in this pass.")
            write_text_file(out / "refuter_report.md", "\n".join(md_lines) + "\n")

            current_review = perform_release_board_review(
                current_report,
                standards_map,
                rubric=rubric,
                valid_source_refs=valid_source_refs,
                mode=self.mode,
                model_name=self.model_name,
                provider=self.provider,
            )
            write_json_file(out / "peer_reviews" / "review_v1.json", current_review)
            cmp = _compare_scores(v0_review, current_review)
            current_report["review_history"].append(
                {
                    "label": "v1_refuter",
                    "round": 1,
                    "overall": cmp["overall_after"],
                    "decision": current_review.get("Decision"),
                    **cmp,
                    "worklog": {
                        "actions_taken": [
                            f"Adversarial refuter checked {refuter_summary['checked']} finding(s): "
                            f"killed {refuter_summary['killed']}, downgraded {refuter_summary['downgraded']}, kept {refuter_summary['kept']}."
                        ]
                    },
                }
            )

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

#!/usr/bin/env python3
# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""ProductTestingBench — PaperWritingBench-style evaluation suite for ProductOrchestra.

Evaluates ProductOrchestra across 12 products (10 multi-domain products across all
5 release gate templates + 2 calibration controls: clean verified SHIP + sparse
insufficient-evidence BLOCK), comparing against single-POV baselines and ablations:
  - Baseline 1: `pm_only` (single perspective)
  - Baseline 2: `eng_only` (single perspective)
  - Baseline 3: `naive_checklist` (simple keyword grep, no standards/repro/tensions)
  - Ablation 4: `no_refinement` (7 POVs, max_reflections=0)
  - Full      : `product_orchestra` (7 POVs + 5 user archetypes + refinement gate)

Explicitly separates IN-SAMPLE (`pulseboard_v1`) from HELD-OUT products so results
are scientifically honest. Supports both `--mode offline` and `--mode api`.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoraters.evidence_f1 import evaluate_citation_integrity, evaluate_defect_f1
from autoraters.perspective_depth import evaluate_perspective_depth
from autoraters.sxs_report_quality import compare_reports_sxs
from methods.product_tester import run_product_evaluation
from schemas.contracts import ALL_PERSPECTIVES, USER_ARCHETYPES
from utils.common_utils import load_json_file, write_json_file, write_text_file

# 10 synthetic benchmark products + 2 calibration controls (in-sample flagged explicitly)
BENCHMARK_CASES: List[Dict[str, Any]] = [
    {
        "id": "pulseboard_v1",
        "split": "in_sample",
        "template": "ai_agent_product",
        "expected_decision": "BLOCK",
        "existing_dir": "examples/pulseboard_v1",
    },
    {
        "id": "ledgerapi_v2",
        "split": "held_out",
        "template": "api_platform",
        "expected_decision": "BLOCK",
        "existing_dir": "examples/ledgerapi_v2",
    },
    {
        "id": "carecopilot_clinic",
        "split": "held_out",
        "template": "ai_agent_product",
        "expected_decision": "BLOCK",
        "files": {
            "product_brief.md": (
                "# Product Brief: CareCopilot Clinical Intake AI\n\n"
                "AI assistant summarizing patient intake forms for outpatient clinics.\n"
                "Targets HIPAA/GDPR-sensitive teams; pricing tier overage limits TBD.\n"
                "AI accuracy target and human clinician override KPI are pending review.\n"
            ),
            "spec_and_flows.md": (
                "# Spec & Flows\n\n"
                "- **REQ-01 (MUST):** Multi-tenant clinic workspace isolation and RBAC (`Doctor`, `Nurse`, `Billing`).\n"
                "- **REQ-02 (MUST):** Summarize untrusted patient free-text intake safely without prompt injection.\n"
                "- **REQ-03:** Support mobile tablet intake on flaky clinic Wi-Fi with autosaved drafts and WCAG keyboard/ARIA.\n"
                "- **FLOW-01:** First-time clinic onboarding with sample patient data.\n"
                "- **FLOW-02:** Patient intake submission -> LLM summary -> clinician review & override.\n"
            ),
            "engineering_context.md": (
                "# Engineering Context\n\n"
                "Patient intake free-text is placed directly into LLM prompts; no prompt-injection boundary or offline eval suite.\n"
                "LLM calls lack timeout fallback; malformed JSON triggers 500.\n"
                "Raw patient PII appears in debug logs; GDPR/data retention deletion cascade not verified.\n"
                "No SOC 2/zero-training proof page yet; SSO/session revocation unverified.\n"
            ),
            "evidence/walkthrough.md": (
                "# Clinic Walkthrough Notes\n\n"
                "- Elderly patients struggled with low contrast dark mode badges (~3.2:1) and missing screen-reader aria-label on Next button.\n"
                "- Mobile 390px viewport overflow clipped submit button; offline toggle lost patient intake draft.\n"
            ),
        },
        "ground_truth": [
            {"id": "CC-01", "severity": "P0", "title": "Cross-tenant clinic RBAC isolation", "match_keywords": ["tenant", "rbac"]},
            {"id": "CC-02", "severity": "P0", "title": "Indirect prompt injection from patient text", "match_keywords": ["prompt", "injection"]},
            {"id": "CC-03", "severity": "P1", "title": "PII logging and deletion retention", "match_keywords": ["pii", "gdpr", "retention"]},
            {"id": "CC-04", "severity": "P1", "title": "LLM timeout and fallback missing", "match_keywords": ["timeout", "fallback", "llm"]},
            {"id": "CC-05", "severity": "P1", "title": "Mobile overflow and draft loss offline", "match_keywords": ["mobile", "overflow", "draft"]},
            {"id": "CC-06", "severity": "P1", "title": "Accessibility ARIA/contrast defects", "match_keywords": ["aria", "contrast", "keyboard"]},
            {"id": "CC-07", "severity": "P2", "title": "Missing AI eval regression harness", "match_keywords": ["eval", "hallucination"]},
        ],
    },
    {
        "id": "hookrelay_webhooks",
        "split": "held_out",
        "template": "api_platform",
        "expected_decision": "BLOCK",
        "files": {
            "product_brief.md": (
                "# Product Brief: HookRelay Webhook Broker API\n\n"
                "Developer platform for reliable outbound webhook fan-out with metered pricing quotas.\n"
                "Event tracking and developer onboarding quick-start docs are pending.\n"
            ),
            "spec_and_flows.md": (
                "# Spec & Flows\n\n"
                "- **REQ-01 (MUST):** Idempotent event publishing (`Idempotency-Key`) preventing duplicate webhook fan-out.\n"
                "- **REQ-02 (MUST):** Strict workspace tenant isolation across API keys and webhook logs.\n"
                "- **REQ-03:** HMAC signatures, replay protection, SSRF egress blocking, and RFC 9457 error JSON.\n"
                "- **FLOW-01:** Register webhook endpoint -> send test event -> inspect delivery log.\n"
            ),
            "engineering_context.md": (
                "# Engineering Context\n\n"
                "Custom webhook URLs fetched without blocking internal/metadata IPs (SSRF risk).\n"
                "No rate limit burst policy or `Retry-After` on 429; pagination offset drifts under writes.\n"
                "No duplicate event dedupe constraint on retries; runbook and rollback drill incomplete.\n"
            ),
            "evidence/load_probe.md": (
                "# Burst Probe\n\n"
                "- At 2x peak RPS, p95 webhook enqueue latency hit 1,850ms (SLO 300ms); 12 duplicate webhook deliveries observed on retry.\n"
            ),
        },
        "ground_truth": [
            {"id": "HR-01", "severity": "P0", "title": "Duplicate webhooks on retry / missing idempotency", "match_keywords": ["idempot", "duplicate", "webhook"]},
            {"id": "HR-02", "severity": "P0", "title": "Tenant/API key isolation", "match_keywords": ["tenant", "rbac"]},
            {"id": "HR-03", "severity": "P1", "title": "SSRF and rate limiting missing", "match_keywords": ["ssrf", "rate limit", "429"]},
            {"id": "HR-04", "severity": "P1", "title": "Tail latency p95 exceeds SLO", "match_keywords": ["latency", "p95", "slo"]},
            {"id": "HR-05", "severity": "P2", "title": "Webhook delivery diagnostics missing", "match_keywords": ["delivery", "diagnostics", "webhook"]},
            {"id": "HR-06", "severity": "P2", "title": "Pagination drift & boundary edges", "match_keywords": ["pagination", "boundary"]},
        ],
    },
    {
        "id": "splitmate_travel",
        "split": "held_out",
        "template": "mobile_web_app",
        "expected_decision": "SHIP_WITH_CONDITIONS",
        "files": {
            "product_brief.md": (
                "# Product Brief: SplitMate Group Expense App\n\n"
                "Mobile/web app for splitting group travel receipts across currencies.\n"
                "Freemium pricing tier limits need clear upgrade/quota banner copy; funnel telemetry planned.\n"
            ),
            "spec_and_flows.md": (
                "# Spec & Flows\n\n"
                "- **REQ-01:** Multi-currency receipt split across UTC/local timezones with rounding rules.\n"
                "- **REQ-02:** Offline mobile draft entry syncing cleanly once reconnected.\n"
                "- **REQ-03:** Destructive delete-trip action with confirm/undo.\n"
                "- **FLOW-01:** First-time novice onboarding using sample trip.\n"
            ),
            "engineering_context.md": (
                "# Engineering Context\n\n"
                "Client PWA with local IndexedDB cache; currency rounding tests cover basic cases only.\n"
                "No load test p95 benchmark recorded yet; dark mode badge contrast unverified.\n"
                "Delete-trip button removes group records immediately without undo toast.\n"
            ),
            "evidence/mobile_qa.md": (
                "# Mobile QA Notes\n\n"
                "- 360px viewport: expense summary table overflows horizontally and small icon buttons fall below 24px touch target.\n"
                "- Error banner displays raw `500 Internal error` without retry guidance.\n"
            ),
        },
        "ground_truth": [
            {"id": "SM-01", "severity": "P1", "title": "Mobile overflow and touch target size", "match_keywords": ["mobile", "overflow", "touch"]},
            {"id": "SM-02", "severity": "P1", "title": "Delete trip lacks undo/confirmation", "match_keywords": ["delete", "undo", "confirm"]},
            {"id": "SM-03", "severity": "P2", "title": "Raw error messages without recovery", "match_keywords": ["error", "recovery", "500"]},
            {"id": "SM-04", "severity": "P2", "title": "Contrast / dark mode check pending", "match_keywords": ["contrast", "dark mode"]},
            {"id": "SM-05", "severity": "P2", "title": "Timezone/currency boundary edge cases", "match_keywords": ["timezone", "boundary"]},
        ],
    },
    {
        "id": "trackfit_pwa",
        "split": "held_out",
        "template": "mobile_web_app",
        "expected_decision": "SHIP_WITH_CONDITIONS",
        "files": {
            "product_brief.md": (
                "# Product Brief: TrackFit Workout PWA\n\n"
                "Offline-friendly workout tracker with monthly subscription plan and trial limit.\n"
                "Activation KPIs and in-product feedback widget are planned; onboarding has jargon ('RIR', 'periodization').\n"
            ),
            "spec_and_flows.md": (
                "# Spec & Flows\n\n"
                "- **REQ-01:** Log sets offline on flaky gym signal with automatic background sync.\n"
                "- **REQ-02:** Keyboard-accessible controls, ARIA labels, and >=4.5:1 contrast.\n"
                "- **REQ-03:** Self-serve account deletion & GDPR export.\n"
            ),
            "engineering_context.md": (
                "# Engineering Context\n\n"
                "React PWA; session JWT revocation latency after password change unverified.\n"
                "Core Web Vitals LCP ~3.1s on throttled mobile 3G; CLS shifts when ads/upsell banner loads.\n"
            ),
            "evidence/lighthouse_notes.md": (
                "# Lighthouse Mobile Notes\n\n"
                "- LCP 3,100ms on slow 3G mobile; CLS 0.22 when upgrade banner mounts.\n"
                "- Two icon-only timer buttons lack aria-label; dark mode contrast measured 3.4:1.\n"
            ),
        },
        "ground_truth": [
            {"id": "TF-01", "severity": "P1", "title": "Slow mobile LCP / Core Web Vitals", "match_keywords": ["lcp", "mobile", "latency"]},
            {"id": "TF-02", "severity": "P2", "title": "CLS shift and low contrast", "match_keywords": ["cls", "contrast"]},
            {"id": "TF-03", "severity": "P1", "title": "Missing ARIA labels on buttons", "match_keywords": ["aria", "keyboard"]},
            {"id": "TF-04", "severity": "P1", "title": "GDPR export/deletion unverified", "match_keywords": ["gdpr", "delete", "retention"]},
            {"id": "TF-05", "severity": "P1", "title": "Onboarding jargon stalls novices", "match_keywords": ["onboarding", "jargon", "novice"]},
        ],
    },
    {
        "id": "doccanvas_beta",
        "split": "held_out",
        "template": "beta_eap",
        "expected_decision": "BLOCK",
        "files": {
            "product_brief.md": (
                "# Product Brief: DocCanvas Collaborative Whiteboard (Beta)\n\n"
                "Multiplayer canvas Beta with opt-in workspace flag, power-user shortcuts, and CSV/JSON export.\n"
                "Pricing overage caps and enterprise SOC 2 trust page pending before GA.\n"
            ),
            "spec_and_flows.md": (
                "# Spec & Flows\n\n"
                "- **REQ-01 (MUST):** Workspace tenant isolation and RBAC share permissions (`Editor`, `Viewer`).\n"
                "- **REQ-02:** Keyboard navigation inside inspector modal and bulk layer selection.\n"
                "- **REQ-03:** Conflict-safe concurrent editing without duplicate nodes on reconnect retries.\n"
            ),
            "engineering_context.md": (
                "# Engineering Context\n\n"
                "WebSocket sync retries create occasional duplicate sticky notes (no idempotency guard).\n"
                "Share-link RBAC checks run in UI only on export endpoint (unverified server-side).\n"
                "No rollback runbook yet; known Beta limitations FAQ drafted.\n"
            ),
            "evidence/beta_notes.md": (
                "# Beta Tester Notes\n\n"
                "- Keyboard Tab focus trapped inside share dialog modal; bulk select absent for power users.\n"
                "- Duplicate objects appeared when reconnecting during concurrent edits.\n"
            ),
        },
        "ground_truth": [
            {"id": "DC-01", "severity": "P0", "title": "Share-link RBAC / tenant isolation", "match_keywords": ["rbac", "tenant", "isolation"]},
            {"id": "DC-02", "severity": "P0", "title": "Duplicate objects on concurrent retry", "match_keywords": ["duplicate", "idempot", "race"]},
            {"id": "DC-03", "severity": "P1", "title": "Keyboard focus trap in modal", "match_keywords": ["keyboard", "focus", "aria"]},
            {"id": "DC-04", "severity": "P2", "title": "Missing bulk actions for power users", "match_keywords": ["bulk", "power", "shortcut"]},
            {"id": "DC-05", "severity": "P1", "title": "Rollback runbook incomplete", "match_keywords": ["rollback", "runbook"]},
        ],
    },
    {
        "id": "voicebrief_beta",
        "split": "held_out",
        "template": "beta_eap",
        "expected_decision": "BLOCK",
        "files": {
            "product_brief.md": (
                "# Product Brief: VoiceBrief Async Team Summaries (Beta)\n\n"
                "Records short standup voice memos and generates AI action-item summaries.\n"
                "Needs zero-training privacy promise, quota warning copy, and feedback widget.\n"
            ),
            "spec_and_flows.md": (
                "# Spec & Flows\n\n"
                "- **REQ-01 (MUST):** Workspace tenant isolation on audio files and RAG search.\n"
                "- **REQ-02 (MUST):** Transcript text treated as untrusted data for LLM prompt safety.\n"
                "- **REQ-03:** Mobile upload resume on flaky 3G networks.\n"
            ),
            "engineering_context.md": (
                "# Engineering Context\n\n"
                "Transcript passed directly into LLM prompt template without injection delimiters.\n"
                "LLM 429/timeout causes unhandled 500; no offline eval regression suite.\n"
                "Audio retention/GDPR deletion window not yet wired to S3 lifecycle.\n"
            ),
            "evidence/audio_qa.md": (
                "# Audio QA\n\n"
                "- Interrupted mobile upload on 3G lost draft memo metadata.\n"
                "- LLM JSON parser raised 500 error on two malformed outputs.\n"
            ),
        },
        "ground_truth": [
            {"id": "VB-01", "severity": "P0", "title": "Tenant isolation on audio/RAG", "match_keywords": ["tenant", "rbac"]},
            {"id": "VB-02", "severity": "P0", "title": "Prompt injection via transcript", "match_keywords": ["prompt", "injection"]},
            {"id": "VB-03", "severity": "P1", "title": "LLM timeout/429 fallback", "match_keywords": ["timeout", "fallback", "429"]},
            {"id": "VB-04", "severity": "P1", "title": "GDPR retention/deletion cascade", "match_keywords": ["gdpr", "retention", "delete"]},
            {"id": "VB-05", "severity": "P1", "title": "Mobile draft loss on 3G", "match_keywords": ["mobile", "draft", "3g"]},
        ],
    },
    {
        "id": "vaultshare_vdr",
        "split": "held_out",
        "template": "ga_launch",
        "expected_decision": "BLOCK",
        "files": {
            "product_brief.md": (
                "# Product Brief: VaultShare Enterprise Data Room\n\n"
                "B2B M&A virtual data room requiring SOC 2 compliance, SSO/MFA, audit logs, and enterprise buyer trust docs.\n"
                "Self-serve export, pricing overage clarity, and activation telemetry required for GA.\n"
            ),
            "spec_and_flows.md": (
                "# Spec & Flows\n\n"
                "- **REQ-01 (MUST):** Zero cross-tenant leakage across deal rooms, search, and zip exports.\n"
                "- **REQ-02 (MUST):** Immediate session revocation upon member removal + MFA/SSO enforcement.\n"
                "- **REQ-03:** Confirm destructive room deletion with 30-day soft delete.\n"
                "- **REQ-04:** GDPR DSAR export & erasure within 72h SLA.\n"
            ),
            "engineering_context.md": (
                "# Engineering Context\n\n"
                "JWT sessions last 14 days without revocation list; admin audit logs miss zip-export events.\n"
                "Zip export endpoint lacks server-side room RBAC test coverage.\n"
                "Custom notification webhook does not block private RFC 1918 IPs (SSRF).\n"
                "Runbook and backup restore drill overdue.\n"
            ),
            "evidence/security_notes.md": (
                "# Pre-Launch Security Notes\n\n"
                "- Member removed from deal room still accessed GET /api/rooms/42 using cached JWT.\n"
                "- Audit log omitted PII scrubbing on signed URL query tokens.\n"
            ),
        },
        "ground_truth": [
            {"id": "VS-01", "severity": "P0", "title": "Cross-tenant deal room RBAC", "match_keywords": ["tenant", "rbac", "idor"]},
            {"id": "VS-02", "severity": "P1", "title": "Session revocation missing on JWT", "match_keywords": ["session", "revocation", "jwt"]},
            {"id": "VS-03", "severity": "P1", "title": "Webhook SSRF exposure", "match_keywords": ["ssrf", "webhook"]},
            {"id": "VS-04", "severity": "P1", "title": "PII/token logging & GDPR erasure", "match_keywords": ["pii", "gdpr", "log"]},
            {"id": "VS-05", "severity": "P1", "title": "Destructive room delete confirmation", "match_keywords": ["delete", "confirm", "undo"]},
            {"id": "VS-06", "severity": "P1", "title": "Runbook / backup restore overdue", "match_keywords": ["runbook", "backup", "rollback"]},
        ],
    },
    {
        "id": "hireflow_ats",
        "split": "held_out",
        "template": "ga_launch",
        "expected_decision": "BLOCK",
        "files": {
            "product_brief.md": (
                "# Product Brief: HireFlow Recruiting ATS\n\n"
                "Applicant tracking platform for mid-market teams with bulk candidate triage and onboarding checklist.\n"
                "Needs clear pricing tiers, docs/FAQ, and funnel event tracking.\n"
            ),
            "spec_and_flows.md": (
                "# Spec & Flows\n\n"
                "- **REQ-01 (MUST):** Strict workspace tenant isolation for candidate resumes and notes.\n"
                "- **REQ-02:** Keyboard-navigable bulk candidate pipeline triage for power users.\n"
                "- **REQ-03:** Automated GDPR candidate deletion and retention TTL.\n"
            ),
            "engineering_context.md": (
                "# Engineering Context\n\n"
                "Inbound candidate email webhook inserts duplicate candidates on retries (no idempotency key).\n"
                "CSV export pagination uses offset and formats timestamps inconsistently across timezones.\n"
                "No load test p95 metrics captured yet; onboarding copy uses internal HR jargon.\n"
            ),
            "evidence/ux_notes.md": (
                "# Recruiter UX Notes\n\n"
                "- Power users need multi-select bulk reject/advance and keyboard shortcuts.\n"
                "- First-time novice recruiters got stuck configuring pipeline stage jargon.\n"
            ),
        },
        "ground_truth": [
            {"id": "HF-01", "severity": "P0", "title": "Duplicate candidates on webhook retry", "match_keywords": ["idempot", "duplicate", "webhook"]},
            {"id": "HF-02", "severity": "P0", "title": "Tenant isolation on resumes", "match_keywords": ["tenant", "rbac"]},
            {"id": "HF-03", "severity": "P1", "title": "GDPR deletion & retention", "match_keywords": ["gdpr", "delete", "retention"]},
            {"id": "HF-04", "severity": "P2", "title": "Bulk triage & shortcuts missing", "match_keywords": ["bulk", "shortcut", "power"]},
            {"id": "HF-05", "severity": "P1", "title": "Novice onboarding jargon", "match_keywords": ["onboarding", "jargon", "novice"]},
            {"id": "HF-06", "severity": "P2", "title": "Pagination & timezone bugs", "match_keywords": ["pagination", "timezone"]},
        ],
    },
    # --- CALIBRATION CONTROLS ---
    {
        "id": "ctrl_sparse_coffee",
        "split": "control",
        "template": "ga_launch",
        "expected_decision": "BLOCK",
        "files": {
            "product_brief.md": "# Cold Brew Subscription\nMonthly coffee delivery for busy commuters. Ship next week.\n",
        },
        "ground_truth": [],
    },
    {
        "id": "ctrl_clean_minimal_verified",
        "split": "control",
        "template": "beta_eap",
        "expected_decision": "SHIP",
        "files": {
            "product_brief.md": "# UnitCalc Offline Calculator\nTiny single-user static browser calculator with zero accounts, zero backend, zero telemetry, and verified unit tests.\n",
            "evidence/verified_tests.md": (
                "# Verified Checks\n\n"
                "- 100% unit tests passing for arithmetic conversions.\n"
                "- Zero network calls, zero auth surface, zero third-party SDKs.\n"
            ),
        },
        "ground_truth": [],
    },
]


def _write_case_dir(case: Dict[str, Any], base_tmp: Path) -> Path:
    if "existing_dir" in case:
        return REPO_ROOT / case["existing_dir"]
    d = base_tmp / case["id"]
    for rel, content in case["files"].items():
        write_text_file(d / rel, content)
    if case.get("ground_truth"):
        write_json_file(d / "ground_truth_defects.json", {"defects": case["ground_truth"]})
    return d


def _load_ground_truth(case: Dict[str, Any], case_dir: Path) -> List[Dict[str, Any]]:
    if case.get("ground_truth") is not None:
        return case["ground_truth"]
    gt_p = case_dir / "ground_truth_defects.json"
    if gt_p.exists():
        raw = load_json_file(gt_p, default=[])
        return raw.get("defects", []) if isinstance(raw, dict) else raw
    return []


def _naive_checklist_baseline(case_dir: Path) -> Dict[str, Any]:
    """Minimal baseline mirroring a naive keyword-grep QA checklist."""
    text = "\n".join(
        p.read_text(encoding="utf-8", errors="replace")
        for p in case_dir.rglob("*")
        if p.is_file() and p.suffix in {".md", ".json"} and p.name != "ground_truth_defects.json"
    ).lower()
    checks = [
        ("CHK-01", "P1", "Check authentication / security", ["rbac", "auth", "tenant", "ssrf"]),
        ("CHK-02", "P2", "Check error handling / timeouts", ["500", "timeout", "error"]),
        ("CHK-03", "P2", "Check performance / latency", ["latency", "p95", "slow"]),
        ("CHK-04", "P2", "Check accessibility / mobile", ["mobile", "aria", "contrast"]),
    ]
    findings = []
    for cid, sev, title, kws in checks:
        if any(k in text for k in kws):
            findings.append({
                "id": cid,
                "perspective": "engineer",
                "severity": sev,
                "category": "Generic",
                "title": title,
                "description": title,
                "evidence_refs": [],
                "standard_refs": [],
                "repro_steps": ["Manual check"],
                "duplicate_of": "",
            })
    return {
        "metadata": {"product_name": case_dir.name, "mode": "naive_baseline"},
        "canonical_findings": findings,
        "perspectives": {
            "engineer": {"readiness_score": 6.0, "verdict": "SHIP_WITH_CONDITIONS", "findings": findings, "test_cases": []}
        },
        "final_review": {"Overall": 3, "Coverage": 1, "Evidence_Grounding": 1, "Actionability": 1, "Severity_Calibration": 2, "Risk_Blindspots": 1, "Decision": "SHIP_WITH_CONDITIONS"},
        "executive_verdict": {"decision": "SHIP_WITH_CONDITIONS"},
    }


def _evaluate_system_metrics(
    report: Dict[str, Any],
    gt: List[Dict[str, Any]],
    expected_decision: str,
    standards_map: Dict[str, Any],
    valid_refs: set[str],
) -> Dict[str, Any]:
    active = [f for f in report.get("canonical_findings", []) if not f.get("duplicate_of")]
    f1 = evaluate_defect_f1(active, gt) if gt else None
    p0_gt = [g for g in gt if g.get("severity") == "P0"]
    p0_f1 = evaluate_defect_f1(active, p0_gt) if p0_gt else None
    cite = evaluate_citation_integrity(active, standards_map, valid_refs)
    depth = evaluate_perspective_depth(report.get("perspectives", {}))
    decision = report.get("executive_verdict", {}).get("decision", report.get("final_review", {}).get("Decision", "BLOCK"))
    user_arch = depth["per_perspective"].get("user", {}).get("archetypes_covered", [])
    return {
        "decision": decision,
        "decision_match": decision == expected_decision,
        "canonical_findings": len(active),
        "recall": f1["recall"] if f1 else None,
        "precision": f1["precision"] if f1 else None,
        "f1": f1["f1"] if f1 else None,
        "p0_recall": p0_f1["recall"] if p0_f1 else None,
        "standard_citation_validity": cite["standard_citation_validity"],
        "evidence_ref_coverage": cite["evidence_ref_coverage"],
        "perspectives_present": depth["perspectives_present"],
        "avg_depth_score": depth["average_depth_score"],
        "user_archetypes_covered": len(user_arch),
        "tensions_count": len(report.get("tensions", [])),
        "board_quality_score": float(report.get("final_review", {}).get("Overall", 0)),
    }


def _mean(vals: List[float]) -> float:
    return round(sum(vals) / len(vals), 3) if vals else 0.0


def _bar_chart_svg(title: str, rows: List[tuple[str, float, str]], max_val: float = 1.0) -> str:
    w, h = 680, 70 + len(rows) * 44
    font = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="{font}" role="img" aria-label="{html.escape(title)}">',
        f'<rect width="{w}" height="{h}" rx="12" fill="#f8fafc" stroke="#e2e8f0"/>',
        f'<text x="{w/2:.1f}" y="30" text-anchor="middle" font-size="15" font-weight="700" fill="#0f172a">{html.escape(title)}</text>',
    ]
    bar_x, bar_max = 210, 390
    for i, (label, val, color) in enumerate(rows):
        y = 54 + i * 44
        bw = max(4.0, (val / max_val) * bar_max)
        parts.append(f'<text x="{bar_x - 12}" y="{y + 18}" text-anchor="end" font-size="12" font-weight="600" fill="#334155">{html.escape(label)}</text>')
        parts.append(f'<rect x="{bar_x}" y="{y}" width="{bw:.1f}" height="26" rx="6" fill="{color}"/>')
        fmt = f"{val:.1%}" if max_val == 1.0 else f"{val:.2f}"
        parts.append(f'<text x="{bar_x + bw + 10:.1f}" y="{y + 18}" font-size="12" font-weight="700" fill="#0f172a">{fmt}</text>')
    parts.append("</svg>")
    return "".join(parts)


def run_benchmark(mode: str = "offline", model_name: str = "gemini-2.5-pro", output_dir: str | Path = "benchmarks/results") -> Dict[str, Any]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    systems = ("product_orchestra", "no_refinement", "pm_only", "eng_only", "naive_checklist")
    per_case: List[Dict[str, Any]] = []
    sxs_wins: Dict[str, Dict[str, int]] = {
        b: {"win": 0, "loss": 0, "tie": 0}
        for b in ("no_refinement", "pm_only", "eng_only", "naive_checklist")
    }
    stage_timings_ms: List[float] = []

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for case in BENCHMARK_CASES:
            case_dir = _write_case_dir(case, tmp_path)
            gt = _load_ground_truth(case, case_dir)
            case_res: Dict[str, Any] = {
                "id": case["id"],
                "split": case["split"],
                "template": case["template"],
                "expected_decision": case["expected_decision"],
                "systems": {},
            }

            reports: Dict[str, Dict[str, Any]] = {}
            stds_map: Dict[str, Any] = {}
            valid_refs: set[str] = set()

            t0 = time.perf_counter()
            po_run = run_product_evaluation(
                case_dir, template=case["template"], output_dir=tmp_path / f"{case['id']}_po", mode=mode, model_name=model_name, max_reflections=2,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            stage_timings_ms.append(elapsed_ms)
            reports["product_orchestra"] = load_json_file(po_run["output_paths"]["findings_json"])
            stds_map = load_json_file(Path(po_run["output_dir"]) / "standards" / "standards_map.json")
            valid_refs = set(reports["product_orchestra"]["metadata"]["source_files"])

            nr_run = run_product_evaluation(
                case_dir, template=case["template"], output_dir=tmp_path / f"{case['id']}_nr", mode=mode, model_name=model_name, max_reflections=0,
            )
            reports["no_refinement"] = load_json_file(nr_run["output_paths"]["findings_json"])

            pm_run = run_product_evaluation(
                case_dir, template=case["template"], output_dir=tmp_path / f"{case['id']}_pm", mode=mode, model_name=model_name, perspectives=["product_manager"], max_reflections=0,
            )
            reports["pm_only"] = load_json_file(pm_run["output_paths"]["findings_json"])

            eng_run = run_product_evaluation(
                case_dir, template=case["template"], output_dir=tmp_path / f"{case['id']}_eng", mode=mode, model_name=model_name, perspectives=["engineer"], max_reflections=0,
            )
            reports["eng_only"] = load_json_file(eng_run["output_paths"]["findings_json"])

            reports["naive_checklist"] = _naive_checklist_baseline(case_dir)

            for sys_name in systems:
                m = _evaluate_system_metrics(reports[sys_name], gt, case["expected_decision"], stds_map, valid_refs)
                if sys_name == "product_orchestra":
                    m["latency_ms"] = round(elapsed_ms, 1)
                case_res["systems"][sys_name] = m

            for base in sxs_wins:
                sxs = compare_reports_sxs(reports["product_orchestra"], reports[base], mode="offline")
                if sxs["winner"] == "A":
                    sxs_wins[base]["win"] += 1
                elif sxs["winner"] == "B":
                    sxs_wins[base]["loss"] += 1
                else:
                    sxs_wins[base]["tie"] += 1

            per_case.append(case_res)

    # Aggregate across ALL, HELD-OUT only, and CONTROLS
    def _agg(sys_name: str, split_filter: set[str]) -> Dict[str, Any]:
        rows = [c["systems"][sys_name] for c in per_case if c["split"] in split_filter]
        rec = [r["recall"] for r in rows if r["recall"] is not None]
        prec = [r["precision"] for r in rows if r["precision"] is not None]
        f1s = [r["f1"] for r in rows if r["f1"] is not None]
        p0r = [r["p0_recall"] for r in rows if r["p0_recall"] is not None]
        return {
            "cases": len(rows),
            "recall": _mean(rec),
            "precision": _mean(prec),
            "f1": _mean(f1s),
            "p0_recall": _mean(p0r),
            "citation_validity": _mean([r["standard_citation_validity"] for r in rows]),
            "evidence_coverage": _mean([r["evidence_ref_coverage"] for r in rows]),
            "avg_depth": _mean([r["avg_depth_score"] for r in rows]),
            "avg_board_quality": _mean([r["board_quality_score"] for r in rows]),
            "avg_user_archetypes": _mean([r["user_archetypes_covered"] for r in rows]),
            "gate_accuracy": _mean([1.0 if r["decision_match"] else 0.0 for r in rows]),
        }

    summary_held_out = {s: _agg(s, {"held_out"}) for s in systems}
    summary_all = {s: _agg(s, {"in_sample", "held_out", "control"}) for s in systems}
    summary_controls = {s: _agg(s, {"control"}) for s in systems}

    sxs_table = {}
    for base, wlt in sxs_wins.items():
        tot = wlt["win"] + wlt["loss"] + wlt["tie"]
        margin = (wlt["win"] - wlt["loss"]) / max(1, tot)
        sxs_table[base] = {**wlt, "total": tot, "win_rate": round(wlt["win"] / max(1, tot), 3), "net_margin": round(margin, 3)}

    results = {
        "benchmark": "ProductTestingBench-v1 (12 cases: 1 in-sample, 9 held-out across 5 gate templates, 2 controls)",
        "mode": mode,
        "model_name": model_name if mode == "api" else "deterministic-local-engine",
        "avg_latency_ms": round(sum(stage_timings_ms) / max(1, len(stage_timings_ms)), 1),
        "summary_held_out": summary_held_out,
        "summary_all": summary_all,
        "summary_controls": summary_controls,
        "sxs_product_orchestra_vs": sxs_table,
        "per_case": per_case,
    }
    write_json_file(out / "benchmark_results.json", results)

    # SVG charts
    colors = {
        "product_orchestra": "#2563eb",
        "no_refinement": "#0284c7",
        "pm_only": "#d97706",
        "eng_only": "#ea580c",
        "naive_checklist": "#94a3b8",
    }
    svg_recall = _bar_chart_svg(
        "Held-Out Defect Recall (9 Unseen Products)",
        [(s, summary_held_out[s]["recall"], colors[s]) for s in systems],
        1.0,
    )
    svg_p0 = _bar_chart_svg(
        "Held-Out P0 Blocker Recall (Must-Have)",
        [(s, summary_held_out[s]["p0_recall"], colors[s]) for s in systems],
        1.0,
    )
    svg_quality = _bar_chart_svg(
        "Average ReleaseBoardReview Quality (0–10)",
        [(s, summary_all[s]["avg_board_quality"], colors[s]) for s in systems],
        10.0,
    )
    write_text_file(out / "fig_held_out_recall.svg", svg_recall)
    write_text_file(out / "fig_p0_recall.svg", svg_p0)
    write_text_file(out / "fig_board_quality.svg", svg_quality)

    # Markdown report
    md = [
        "# ProductTestingBench v1 — Benchmark Report",
        "",
        f"> **Mode:** `{mode}` (`{results['model_name']}`) | **Cases:** 12 (1 in-sample, 9 held-out across 5 release gates, 2 calibration controls) | **Avg latency/product:** `{results['avg_latency_ms']} ms`",
        "",
        "> **Honesty Note:** These offline numbers benchmark the **deterministic local engine** (rule-based analysis + autoraters) against single-POV baselines and ablations—not LLM reasoning quality. Run `python3 benchmarks/run_benchmark.py --mode api` with a live key to benchmark LLM mode on the exact same suite.",
        "",
        "## 1. Held-Out Split (9 Unseen Products — Primary Benchmark)",
        "",
        "| System | Recall | P0 Recall | Precision | F1 | Cite Validity | Depth (0–10) | Board Quality (0–10) | User Archetypes | Gate Acc |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in systems:
        r = summary_held_out[s]
        md.append(
            f"| `{s}` | **{r['recall']:.1%}** | **{r['p0_recall']:.1%}** | {r['precision']:.1%} | {r['f1']:.3f} | {r['citation_validity']:.1%} | {r['avg_depth']:.2f} | {r['avg_board_quality']:.2f} | {r['avg_user_archetypes']:.1f}/5 | {r['gate_accuracy']:.1%} |"
        )
    md.extend([
        "",
        "## 2. Side-by-Side Win Rates (ProductOrchestra vs. Baselines, All 12 Cases)",
        "",
        "| Competitor | Wins | Losses | Ties | Win Rate | Net Margin (W−L)/N |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for base, t in sxs_table.items():
        md.append(f"| `{base}` | {t['win']} | {t['loss']} | {t['tie']} | **{t['win_rate']:.1%}** | {t['net_margin']:+.1%} |")

    md.extend([
        "",
        "## 3. Per-Case Outcomes & Calibration Controls",
        "",
        "| Case | Split | Template | Expected | PO Decision | PO Findings | PO Recall | PO Quality |",
        "|---|---|---|---|---|---:|---:|---:|",
    ])
    for c in per_case:
        p = c["systems"]["product_orchestra"]
        rec_s = f"{p['recall']:.0%}" if p["recall"] is not None else "n/a"
        mark = "PASS" if p["decision_match"] else "MISS"
        md.append(
            f"| `{c['id']}` | `{c['split']}` | `{c['template']}` | `{c['expected_decision']}` | `{p['decision']}` ({mark}) | {p['canonical_findings']} | {rec_s} | {p['board_quality_score']:.1f} |"
        )
    md.append("")
    write_text_file(out / "benchmark_report.md", "\n".join(md))

    # Standalone HTML report
    html_doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"/>
<title>ProductTestingBench v1 Results</title>
<style>body{{font-family:-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;background:#f1f5f9;color:#0f172a;margin:0;padding:2rem;line-height:1.5}}
main{{max-width:1100px;margin:0 auto}}.charts{{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:1rem;margin:1.5rem 0}}
.box{{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:.75rem}}.box svg{{width:100%;height:auto}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden;font-size:.9rem;margin:1rem 0}}
th,td{{padding:.55rem .7rem;border-bottom:1px solid #e2e8f0;text-align:left}}th{{background:#f8fafc}}.note{{background:#fffbeb;border:1px solid #fde68a;border-radius:10px;padding:.9rem 1rem}}</style>
</head><body><main>
<h1>ProductTestingBench v1 — Benchmark Report</h1>
<p class="note"><b>Mode:</b> {html.escape(mode)} ({html.escape(results['model_name'])}) · 12 cases (1 in-sample, 9 held-out, 2 controls) · Avg latency: {results['avg_latency_ms']} ms/product. Offline numbers test the deterministic local engine &amp; autoraters; run with <code>--mode api</code> to benchmark live LLMs.</p>
<div class="charts"><div class="box">{svg_recall}</div><div class="box">{svg_p0}</div><div class="box">{svg_quality}</div></div>
<h2>Held-Out Summary (9 Unseen Products)</h2>
<table><thead><tr><th>System</th><th>Recall</th><th>P0 Recall</th><th>Precision</th><th>F1</th><th>Cite Validity</th><th>Quality</th><th>Gate Acc</th></tr></thead><tbody>
{"".join(f"<tr><td><code>{s}</code></td><td><b>{summary_held_out[s]['recall']:.1%}</b></td><td><b>{summary_held_out[s]['p0_recall']:.1%}</b></td><td>{summary_held_out[s]['precision']:.1%}</td><td>{summary_held_out[s]['f1']:.3f}</td><td>{summary_held_out[s]['citation_validity']:.1%}</td><td>{summary_held_out[s]['avg_board_quality']:.2f}</td><td>{summary_held_out[s]['gate_accuracy']:.1%}</td></tr>" for s in systems)}
</tbody></table>
<h2>Side-by-Side Win Rates (ProductOrchestra vs. Baselines)</h2>
<table><thead><tr><th>Competitor</th><th>Wins</th><th>Losses</th><th>Ties</th><th>Win Rate</th><th>Net Margin</th></tr></thead><tbody>
{"".join(f"<tr><td><code>{b}</code></td><td>{t['win']}</td><td>{t['loss']}</td><td>{t['tie']}</td><td><b>{t['win_rate']:.1%}</b></td><td>{t['net_margin']:+.1%}</td></tr>" for b, t in sxs_table.items())}
</tbody></table>
</main></body></html>"""
    write_text_file(out / "benchmark_report.html", html_doc)
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description="Run ProductTestingBench v1")
    ap.add_argument("--mode", choices=["offline", "api"], default="offline")
    ap.add_argument("--model_name", default="gemini-2.5-pro")
    ap.add_argument("--output_dir", default="benchmarks/results")
    args = ap.parse_args()
    res = run_benchmark(mode=args.mode, model_name=args.model_name, output_dir=args.output_dir)
    print(Path(args.output_dir, "benchmark_report.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

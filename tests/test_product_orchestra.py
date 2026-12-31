# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Comprehensive end-to-end, unit, mocked-API & collector test suite (stdlib unittest)."""

from __future__ import annotations

import base64
import http.server
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import typing
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import methods.agents.refinement_agent as ref_mod
from autoraters.evidence_f1 import evaluate_citation_integrity
from autoraters.finding_dedup import deduplicate_and_cluster
from autoraters.perspective_depth import evaluate_perspective_depth
from autoraters.release_board_review import compute_release_decision
from autoraters.sxs_report_quality import compare_reports_sxs
from collectors import collect_browser_evidence, probe_http_target, scan_codebase_repo
from methods.auto_runner import (
    _auto_select_template,
    _normalize_git_clone_url,
    classify_target,
    run_target_evaluation,
)
from methods.agents.refinement_agent import _compare_scores
from methods.product_tester import run_batch_evaluations, run_product_evaluation
from schemas.contracts import (
    ALL_PERSPECTIVES,
    USER_ARCHETYPES,
    normalize_finding,
    validate_release_report,
    validate_standards_map,
    validate_test_plan,
)
from utils.common_utils import load_json_file, write_text_file
from utils.json_utils import parse_json_from_response, parse_worklog_and_payload
from utils.llm_backend_utils import call_llm, detect_provider, load_dotenv_file

SAMPLE_PULSEBOARD = REPO_ROOT / "examples" / "pulseboard_v1"
SAMPLE_LEDGER = REPO_ROOT / "examples" / "ledgerapi_v2"

# Minimal valid 1x1 PNG bytes for multimodal attachment tests
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def fake_persona_response(prompt: str) -> dict:
    """A persona answer: deliberately partial findings + a fake standard ref; user covers all 5 archetypes."""
    import re as _re
    m = _re.search(r"ASSIGNED PERSPECTIVE: `([a-z_]+)`", prompt)
    pov = m.group(1) if m else "engineer"
    if pov == "user":
        findings = [{"id": f"USR-{i}", "severity": "P2", "title": f"{a} journey friction", "user_archetype": a, "standard_refs": ["NNH-01"]}
                    for i, a in enumerate(USER_ARCHETYPES, 1)]
    else:
        findings = [{"id": f"{pov[:2].upper()}-1", "severity": "P0" if pov == "security_privacy" else "P2", "title": f"{pov} issue", "standard_refs": ["OWASP-A01", "BOGUS-1"]}]
    return {
        "perspective": pov, "readiness_score": 6, "findings": findings,
        # Same extra issue from several roles (must merge); one role-specific question.
        "additional_issues": {
            "user": ["Dashboard shows the wrong open-incident count (evidence/ux_walkthrough_notes.md)"],
            "ux_design": ["Dashboard shows the wrong open-incident count (evidence/ux_walkthrough_notes.md)"],
            "qa_sre": ["The dashboard open-incident count is wrong compared to the list (ux_walkthrough_notes.md)"],  # paraphrase
            "engineer": ["Webhook retries have no dead-letter queue"],  # distinct, must stay separate
        }.get(pov, []),
        "open_questions": [{
            "product_manager": "Which plan includes the AI triage quota?",
            "user": "Can novices find the sample incident without help?",
            "ux_design": "Does the empty queue state explain next steps?",
            "engineer": "Is the payout write wrapped in one transaction?",
            "qa_sre": "What p99 latency target applies to triage?",
            "security_privacy": "Are workspace tokens rotated after offboarding?",
            "ops_growth": "Who owns the launch status page?",
        }[pov]],
    }


def fake_call_llm(prompt, model_name=None, system_instruction="", **kwargs):
    si = (system_instruction or "").lower()
    if "ASSIGNED PERSPECTIVE: `" in prompt:
        return {"raw_response": "{}", "parsed_response": fake_persona_response(prompt)}
    if "test plan" in si:
        return {"raw_response": "{}", "parsed_response": {
            "product_name": "MockApp", "release_stage": "ga_launch", "summary": "s",
            "requirements": [{"id": "REQ-01", "title": "Core", "priority": "P0", "source_ref": "product_brief.md"}],
            "journeys": [{"id": "FLOW-01", "name": "Signup", "actors": ["u"], "risk_level": "high", "source_ref": "spec_and_flows.md"}],
            "visual_plan": [], "standards_plan": {"priority_standard_ids": ["OWASP-A01"]},
            "perspective_plans": {},
        }}
    if "standards & compliance" in si:
        return {"raw_response": "{}", "parsed_response": {"selected_standard_ids": ["OWASP-A01", "FAKE-999"], "rationale": {}}}
    if "visual quality critic" in si:
        return {"raw_response": "{}", "parsed_response": {"status": "PASS", "issues": []}}
    if "documentation qa auditor" in si:
        return {"raw_response": "{}", "parsed_response": {"checks_passed": True, "issues": [], "auto_fixed": []}}
    if "adversarial skeptic" in si or "defect refuter" in si:
        return {"raw_response": "{}", "parsed_response": {"finding_id": "SE-1", "verdict": "KEEP", "new_severity": "P0", "reason": "Verified against mock evidence.", "evidence_cited": []}}
    if "calibration architect" in si:
        return {"raw_response": '```json\n{"actions_taken":["refined"]}\n```\n```json\n{}\n```', "parsed_response": {}}
    if "board of" in si or "skeptic" in si or "vp of product" in si or "staff engineering" in si:
        return {"raw_response": "{}", "parsed_response": {
            "Summary": "ok", "Strengths": ["s"], "Weaknesses": ["w"], "Questions": [],
            "Coverage": 4, "Evidence_Grounding": 4, "Actionability": 4, "Severity_Calibration": 4,
            "Reproducibility": 4, "Persona_Fidelity": 4, "Risk_Blindspots": 4,
            "Overall": 9, "Confidence": 4, "Decision": "SHIP",
        }}
    return {"raw_response": "{}", "parsed_response": fake_persona_response(prompt)}



LLM_SITES = (
    "methods.agents.test_plan_agent.call_llm",
    "methods.agents.standards_agent.call_llm",
    "methods.agents.visual_evidence_agent.call_llm",
    "methods.agents.perspective_runner.call_llm",
    "methods.agents.refinement_agent.call_llm",
    "autoraters.release_board_review.call_llm",
)


class mock_llm:
    """Patch every call_llm site with fake_call_llm so tests never hit a real model."""
    def __enter__(self):
        self._patches = [mock.patch(site, side_effect=fake_call_llm) for site in LLM_SITES]
        for pt in self._patches:
            pt.start()
        return self

    def __exit__(self, *exc):
        for pt in self._patches:
            pt.stop()


class TestTypingAndUtils(unittest.TestCase):
    def test_refinement_agent_type_hints_resolve(self) -> None:
        hints = typing.get_type_hints(ref_mod.run_adversarial_refuter_pass)
        self.assertIn("return", hints)

    def test_parse_fenced_and_trailing_comma(self) -> None:
        raw = 'THOUGHT:\nchecking...\n```json\n{"a": 1, "b": [2, 3,],}\n```'
        self.assertEqual(parse_json_from_response(raw), {"a": 1, "b": [2, 3]})

    def test_parse_worklog_and_payload(self) -> None:
        raw = (
            '```json\n{"actions_taken": ["tightened repro"]}\n```\n'
            '```json\n{"canonical_findings": [{"id": "PM-01"}]}\n```'
        )
        res = parse_worklog_and_payload(raw)
        self.assertEqual(res["worklog"]["actions_taken"], ["tightened repro"])
        self.assertEqual(res["payload"]["canonical_findings"][0]["id"], "PM-01")

    def test_dotenv_loader(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text('# comment\nPO_TEST_KEY="hello_world"\nexport PO_TEST_TWO=abc\n')
            try:
                os.environ.pop("PO_TEST_KEY", None)
                os.environ.pop("PO_TEST_TWO", None)
                count = load_dotenv_file(env_file)
                self.assertEqual(count, 2)
                self.assertEqual(os.environ["PO_TEST_KEY"], "hello_world")
                self.assertEqual(os.environ["PO_TEST_TWO"], "abc")
            finally:
                os.environ.pop("PO_TEST_KEY", None)
                os.environ.pop("PO_TEST_TWO", None)

    def test_normalize_partial_finding_prevents_keyerror(self) -> None:
        norm = normalize_finding(
            {"id": "PM-99", "title": "Partial item", "standard_refs": ["OWASP-A01", "FAKE-999"]},
            perspective="product_manager",
            allowed_standard_ids={"OWASP-A01"},
        )
        self.assertEqual(norm["standard_refs"], ["OWASP-A01"])
        self.assertEqual(norm["verification_status"], "hypothesis_needs_verification")
        self.assertEqual(norm["severity"], "P2")


class TestDedupAndGates(unittest.TestCase):
    def test_dedup_links_cross_pov_duplicates_and_keeps_fallbacks_distinct(self) -> None:
        findings = [
            {
                "id": "SEC-01",
                "perspective": "security_privacy",
                "severity": "P0",
                "category": "Multi-Tenancy",
                "title": "Cross-tenant RBAC isolation unverified across exports",
                "evidence_refs": ["spec_and_flows.md"],
                "standard_refs": ["OWASP-A01"],
                "flow_ids": ["FLOW-02"],
            },
            {
                "id": "ENG-09",
                "perspective": "engineer",
                "severity": "P1",
                "category": "Multi-Tenancy",
                "title": "Cross-tenant RBAC isolation unverified across exports",
                "evidence_refs": ["engineering_context.md"],
                "standard_refs": ["OWASP-A01"],
                "flow_ids": ["FLOW-02"],
            },
            {
                "id": "PM-01",
                "perspective": "product_manager",
                "severity": "P2",
                "category": "Verification Coverage Gap",
                "title": "PM acceptance evidence incomplete",
                "is_fallback": True,
                "evidence_refs": ["product_brief.md"],
                "standard_refs": ["PM-JTBD"],
                "flow_ids": ["FLOW-01"],
            },
            {
                "id": "UX-01",
                "perspective": "ux_design",
                "severity": "P2",
                "category": "Verification Coverage Gap",
                "title": "UX acceptance evidence incomplete",
                "is_fallback": True,
                "evidence_refs": ["product_brief.md"],
                "standard_refs": ["PM-JTBD"],
                "flow_ids": ["FLOW-01"],
            },
        ]
        out, stats = deduplicate_and_cluster(findings)
        # SEC-01 + ENG-09 merged (1 dupe), PM-01 + UX-01 fallbacks kept DISTINCT!
        self.assertEqual(stats["canonical_count"], 3)
        self.assertEqual(stats["merged_duplicates"], 1)
        lead = next(f for f in out if f["id"] == "SEC-01")
        self.assertIn("engineer", lead["corroborated_by"])
        self.assertIn("engineering_context.md", lead["evidence_refs"])

    def test_monotonic_refinement_gate(self) -> None:
        base = {
            "Overall": 7,
            "Coverage": 3,
            "Evidence_Grounding": 3,
            "Actionability": 3,
            "Severity_Calibration": 3,
            "Reproducibility": 3,
            "Persona_Fidelity": 3,
            "Risk_Blindspots": 3,
        }
        self.assertEqual(_compare_scores(base, dict(base, Overall=8, Actionability=4))["outcome"], "ACCEPTED_SCORE_INCREASE")
        self.assertEqual(_compare_scores(base, dict(base, Overall=6, Actionability=4))["outcome"], "REJECTED_SCORE_DECREASE")
        self.assertEqual(_compare_scores(base, dict(base, Overall=7, Actionability=2, Coverage=2, Reproducibility=4))["outcome"], "REJECTED_DEGRADATION")
        self.assertEqual(_compare_scores(base, dict(base, Overall=7, Actionability=4))["outcome"], "ACCEPTED_NEUTRAL_IMPROVEMENT")

    def test_hard_p0_and_insufficient_evidence_block_invariants(self) -> None:
        self.assertEqual(compute_release_decision([{"severity": "P0", "duplicate_of": ""}], 10.0, {"block_on_p0": True}), "BLOCK")
        self.assertEqual(compute_release_decision([{"severity": "P1", "duplicate_of": ""}], 9.0, {"max_open_p1_for_ship": 0}), "SHIP_WITH_CONDITIONS")
        # Sparse all-fallback dossier must BLOCK, never SHIP
        all_fallback = [
            {"severity": "P2", "duplicate_of": "", "is_fallback": True, "verification_status": "hypothesis_needs_verification"}
            for _ in range(7)
        ]
        self.assertEqual(compute_release_decision(all_fallback, 9.0, {}), "BLOCK")
        self.assertEqual(compute_release_decision([{"severity": "P3", "duplicate_of": "", "verification_status": "verified_evidence"}], 9.0, {"ship_min_overall": 8.0}), "SHIP")


class TestMockedLlmBackendAndApiMode(unittest.TestCase):
    def test_detect_provider_no_hardcoded_default(self) -> None:
        keys = ("PO_PROVIDER", "PO_MODEL", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "OPENAI_BASE_URL")
        clean = {k: v for k, v in os.environ.items() if k not in keys}
        only = lambda *exes: (lambda name: f"/bin/{name}" if name in exes else None)
        with mock.patch.dict(os.environ, clean, clear=True):
            with mock.patch("shutil.which", side_effect=only()):
                self.assertIsNone(detect_provider())
            with mock.patch("shutil.which", side_effect=only("codex", "grok")):
                self.assertEqual(detect_provider(), "codex_cli")
                self.assertEqual(detect_provider("grok-4.7"), "grok_cli")
                with mock.patch.dict(os.environ, {"PO_PROVIDER": "grok_cli"}):
                    self.assertEqual(detect_provider(), "grok_cli")
                with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "k"}):
                    self.assertEqual(detect_provider("gpt-4o"), "openai")
            with self.assertRaises(ValueError):
                detect_provider(explicit_provider="nope")

    def test_gemini_json_mode_and_multimodal_attachment(self) -> None:
        captured: dict = {}

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self):
                return json.dumps({"candidates": [{"content": {"parts": [{"text": '{"ok": true}'}]}}]}).encode()

        def fake_urlopen(req, timeout=180):
            captured["url"] = req.full_url
            captured["payload"] = json.loads(req.data.decode())
            return FakeResp()

        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "shot.png"
            img.write_bytes(TINY_PNG)
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=False):
                with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                    res = call_llm(
                        prompt="Analyze shot",
                        model_name="gemini-2.5-pro",
                        return_json=True,
                        image_paths=[img],
                    )
        self.assertEqual(res["parsed_response"], {"ok": True})
        self.assertEqual(res["images_attached"], 1)
        self.assertEqual(captured["payload"]["generationConfig"]["responseMimeType"], "application/json")
        self.assertIn("inlineData", captured["payload"]["contents"][0]["parts"][1])

    def test_retry_after_and_http_error_body_preserved(self) -> None:
        attempts = {"n": 0}

        class FakeOk:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self):
                return json.dumps({"choices": [{"message": {"content": '{"status": "recovered"}'}}]}).encode()

        def fake_urlopen(req, timeout=180):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 429, "Too Many Requests",
                    hdrs={"Retry-After": "0"}, fp=io.BytesIO(b'{"error":"rate_limited"}'),
                )
            return FakeOk()

        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                res = call_llm(prompt="hi", model_name="gpt-4o", return_json=True)
        self.assertEqual(attempts["n"], 2)
        self.assertEqual(res["parsed_response"], {"status": "recovered"})

        def fake_400(req, timeout=180):
            raise urllib.error.HTTPError(
                req.full_url, 400, "Bad Request",
                hdrs={}, fp=io.BytesIO(b'{"error":"invalid_model_xyz"}'),
            )

        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key"}, clear=False):
            with mock.patch("urllib.request.urlopen", side_effect=fake_400):
                with self.assertRaises(RuntimeError) as ctx:
                    call_llm(prompt="hi", model_name="claude-3-5-sonnet", return_json=True, max_retries=3)
        self.assertIn("invalid_model_xyz", str(ctx.exception))

    def test_full_pipeline_api_mode_mocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "api_out"
            with mock_llm():
                res = run_product_evaluation(
                    SAMPLE_LEDGER, template="api_platform", output_dir=out, mode="api", max_reflections=1,
                )
            # Even though mock LLM returned SHIP, hard P0 invariant forces BLOCK!
            self.assertEqual(res["decision"], "BLOCK")
            self.assertEqual(res["schema_errors"], [])
            rep = load_json_file(out / "findings.json")
            self.assertEqual(rep["format_audit"]["citation_integrity"]["invalid_standard_refs"], [])


class TestLiveEvidenceCollectors(unittest.TestCase):
    def test_repo_scanner_detects_risks_and_redacts_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "sample_repo"
            ev = Path(tmp) / "ev"
            (repo / ".github" / "workflows").mkdir(parents=True)
            (repo / "tests").mkdir()
            (repo / ".github" / "workflows" / "ci.yml").write_text("name: ci\n")
            (repo / "tests" / "test_app.py").write_text("def test_ok(): pass\n")
            fake_key = "AKIA" + "1234567890ABCDEF"
            (repo / "app.py").write_text(
                f"KEY = '{fake_key}'\n"
                "def run(x): return eval(x)\n"
                "def health(): return '/healthz'\n"
            )
            summary = scan_codebase_repo(repo, ev)
            self.assertTrue(summary["signals"]["has_ci"])
            self.assertTrue(summary["signals"]["has_tests"])
            self.assertTrue(summary["signals"]["has_health_endpoint"])
            kinds = {h["kind"] for h in summary["hits"]}
            self.assertIn("secret_exposure", kinds)
            self.assertIn("code_execution", kinds)
            # Ensure raw secret value is REDACTED in emitted evidence!
            report_md = (ev / "repo_scan_report.md").read_text()
            self.assertNotIn(fake_key, report_md)
            self.assertIn("<REDACTED_SECRET>", report_md)

    def test_http_prober_against_local_ephemeral_server(self) -> None:
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if "404_probe" in self.path:
                    self.send_response(404)
                    self.send_header("Content-Type", "text/plain")
                    self.end_headers()
                    self.wfile.write(b"not found")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("X-Request-Id", "req-123")
                self.end_headers()
                self.wfile.write(b'{"ok": true}')
            def log_message(self, *args): pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                res = probe_http_target(f"http://127.0.0.1:{port}", tmp, samples=3)
                self.assertEqual(res["statuses"], [200, 200, 200])
                self.assertTrue(res["has_request_id_header"])
                self.assertIn("content-security-policy", res["missing_security_headers"])
                self.assertEqual(res["probe_404"]["status"], 404)
                self.assertFalse(res["probe_404"]["is_json"])
        finally:
            server.shutdown()
            server.server_close()

    def test_browser_collector_graceful_when_playwright_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = collect_browser_evidence("http://127.0.0.1:1", tmp)
            self.assertIn(res["status"], {"skipped_playwright_not_installed", "completed", "navigation_failed"})

    def test_browser_collector_handles_unsafe_port_when_playwright_installed(self) -> None:
        import types

        class FakePage:
            def on(self, *args, **kwargs): pass
            def goto(self, *args, **kwargs):
                raise RuntimeError("Page.goto: net::ERR_UNSAFE_PORT at http://127.0.0.1:1/")
            def screenshot(self, *args, **kwargs): pass
            def evaluate(self, *args, **kwargs): return {}

        class FakeContext:
            def new_page(self): return FakePage()
            def close(self): pass

        class FakeBrowser:
            def new_context(self, **kwargs): return FakeContext()
            def close(self): pass

        class FakeChromium:
            def launch(self): return FakeBrowser()

        class FakePW:
            chromium = FakeChromium()
            def __enter__(self): return self
            def __exit__(self, *args): return False

        fake_sync_mod = types.ModuleType("playwright.sync_api")
        fake_sync_mod.sync_playwright = lambda: FakePW()
        fake_root_mod = types.ModuleType("playwright")

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("importlib.util.find_spec", return_value=object()), \
                 mock.patch.dict(sys.modules, {"playwright": fake_root_mod, "playwright.sync_api": fake_sync_mod}):
                res = collect_browser_evidence("http://127.0.0.1:1", tmp)
            self.assertEqual(res["status"], "navigation_failed")
            self.assertTrue(res["errors"])
            self.assertIn("ERR_UNSAFE_PORT", res["errors"][0])
            self.assertTrue((Path(tmp) / "browser_capture.json").exists())
            self.assertTrue((Path(tmp) / "browser_walkthrough.md").exists())


class TestEndToEndPipeline(unittest.TestCase):
    def test_full_pulseboard_evaluation_all_artifacts_and_html_sections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "pulseboard_run"
            with mock_llm():
                res = run_product_evaluation(
                    dossier_dir=SAMPLE_PULSEBOARD,
                    template="ai_agent_product",
                    output_dir=out_dir,
                    mode="api",
                    max_reflections=2,
                )
            self.assertEqual(res["decision"], "BLOCK")
            self.assertEqual(res["schema_errors"], [])

            for fname in (
                "test_plan.json", "standards/standards_map.json", "standards/standards_matrix.md",
                "visuals/fig_pipeline_overview.svg", "visuals/fig_readiness_radar.svg",
                "visuals/fig_persona_scores.svg",
                "visuals/fig_findings_heatmap.svg", "visuals/fig_severity_breakdown.svg",
                "visuals/fig_score_progression.svg", "final_release_report.md",
                "final_release_report.html", "findings.json", "remediation_plan.md",
                "test_matrix.csv", "issues_export.json", "benchmark_defect_f1.json",
                "time_breakdown.json",
            ):
                self.assertTrue((out_dir / fname).exists(), f"Missing artifact: {fname}")

            # Parse every SVG as strict XML
            for svg in (out_dir / "visuals").glob("*.svg"):
                ET.fromstring(svg.read_text(encoding="utf-8"))

            self.assertEqual(validate_test_plan(load_json_file(out_dir / "test_plan.json")), [])
            standards_map = load_json_file(out_dir / "standards" / "standards_map.json")
            self.assertEqual(validate_standards_map(standards_map), [])

            report = load_json_file(out_dir / "findings.json")
            self.assertEqual(validate_release_report(report), [])
            self.assertEqual(set(report["perspectives"].keys()), set(ALL_PERSPECTIVES))
            self.assertTrue(len(report["exit_checklist"]) >= 4)

            user_arch = {f.get("user_archetype") for f in report["perspectives"]["user"]["findings"]}
            self.assertEqual(user_arch, set(USER_ARCHETYPES))

            cite = evaluate_citation_integrity(report["canonical_findings"], standards_map, set(report["metadata"]["source_files"]))
            self.assertEqual(cite["invalid_standard_refs"], [])
            self.assertEqual(cite["standard_citation_validity"], 1.0)

            html = (out_dir / "final_release_report.html").read_text(encoding="utf-8")
            md = (out_dir / "final_release_report.md").read_text(encoding="utf-8")
            for marker in ("<svg", "applyFilters", "Perspective Scorecards (0–10)", "Release Blockers", "Template Exit Criteria Checklist", "Benchmark Defect Evaluation", "Executable Test Matrix"):
                self.assertIn(marker, html)
            self.assertNotIn("Board Quality Score", html)
            self.assertNotIn("ReleaseBoardReview Refinement History", html)
            self.assertNotIn("ReleaseBoardReview Quality", md)
            self.assertIn("Perspective Readiness Scores", md)
            self.assertIn("5/5 archetypes", html)

            depth = evaluate_perspective_depth(report["perspectives"])
            self.assertEqual(depth["perspectives_present"], 7)

    def test_open_items_reach_every_report_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "open_items"
            with mock_llm():
                res = run_target_evaluation(str(SAMPLE_PULSEBOARD), output_dir=out_dir, mode="api", max_reflections=0)
            rep = load_json_file(out_dir / "findings.json")
            issues = rep["open_items"]["additional_issues"]
            self.assertEqual(len(issues), 2)  # three roles (one paraphrase) merge; the distinct one stays
            self.assertEqual(issues[0]["raised_by"], ["user", "ux_design", "qa_sre"])
            self.assertEqual(issues[1]["raised_by"], ["engineer"])
            self.assertEqual(len(rep["open_items"]["open_questions"]), 7)
            md = (out_dir / "final_release_report.md").read_text()
            html_txt = (out_dir / "final_release_report.html").read_text()
            for text in (md, html_txt):
                self.assertIn("wrong open-incident count", text)
                self.assertIn("Is the payout write wrapped in one transaction?", text)
            self.assertIn("## 5. Other Issues & Open Questions", md)
            self.assertIn("2 other issue(s) beyond the finding limit", res["summary_text"])

    def test_handoff_waits_for_agent_then_compiles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "handoff_run"
            h = out_dir / "handoff_prompts"
            run = lambda: run_product_evaluation(SAMPLE_PULSEBOARD, template="ga_launch", output_dir=out_dir, mode="handoff", max_reflections=1)

            # Step 1: persona prompts only, no report and no fake verdict.
            r1 = run()
            self.assertEqual(r1["status"], "awaiting_agent")
            self.assertEqual(set(r1["pending"]), set(ALL_PERSPECTIVES))
            self.assertTrue((h / "AGENT_TASKS.md").exists())
            self.assertFalse((out_dir / "findings.json").exists())
            for pov in ALL_PERSPECTIVES:
                prompt = (h / f"{pov}_prompt.md").read_text()
                (h / f"{pov}_response.json").write_text(json.dumps(fake_persona_response(prompt)))
            # Agents often wrap JSON in a code fence; that must still count as answered.
            ux = (h / "ux_design_response.json").read_text()
            (h / "ux_design_response.json").write_text("Here is my review:\n```json\n" + ux + "\n```\n")
            # Partial finding with a fake standard ref must be normalized, not crash.
            (h / "product_manager_response.json").write_text(json.dumps(
                {"findings": [{"id": "PM-99", "severity": "P0", "title": "Partial handoff item", "standard_refs": ["FAKE-001"]}]}))

            # Unparseable answers stay pending instead of crashing the run.
            (h / "engineer_response.json").write_text("not json at all")
            self.assertEqual(run()["pending"], ["engineer"])
            prompt = (h / "engineer_prompt.md").read_text()
            (h / "engineer_response.json").write_text(json.dumps(fake_persona_response(prompt)))

            # Step 2: refuter prompts, one per finding.
            r2 = run()
            self.assertEqual(r2["status"], "awaiting_agent")
            self.assertTrue(all(n.startswith("refuter_") for n in r2["pending"]))
            victim = next(n for n in r2["pending"] if n != "refuter_PM-99")[len("refuter_"):]
            for name in r2["pending"]:
                fid = name[len("refuter_"):]
                verdict = "KILL" if fid == victim else "KEEP"
                (h / f"{name}_response.json").write_text(json.dumps({"finding_id": fid, "verdict": verdict, "reason": "checked"}))

            # Step 3: final report; hard P0 gate still blocks.
            r3 = run()
            self.assertEqual(r3["status"], "complete")
            self.assertEqual(r3["decision"], "BLOCK")
            self.assertFalse((h / "AGENT_TASKS.md").exists())
            rep = load_json_file(out_dir / "findings.json")
            pm99 = next(f for f in rep["canonical_findings"] if f["id"] == "PM-99")
            self.assertEqual(pm99["standard_refs"], [])
            self.assertEqual([k["id"] for k in rep["refuter_kill_list"]], [victim])

    def test_batch_and_sxs_compare(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            batch_out = Path(tmp) / "batch_out"
            with mock_llm():
                res = run_batch_evaluations(REPO_ROOT / "examples", batch_out, template="ga_launch")
            self.assertEqual(res["total"], 2)
            self.assertEqual(res["succeeded"], 2)
            self.assertEqual(res["failed"], 0)

            rep_a = load_json_file(batch_out / "pulseboard_v1" / "findings.json")
            rep_b = load_json_file(batch_out / "ledgerapi_v2" / "findings.json")
            sxs = compare_reports_sxs(rep_a, rep_b)
            self.assertIn(sxs["winner"], {"A", "B", "TIE"})

            res2 = run_batch_evaluations(REPO_ROOT / "examples", batch_out, template="ga_launch")
            self.assertEqual(res2["processed_now"], 0)

    def test_cli_subcommands_including_collect(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            init_dir = Path(tmp) / "starter"
            out_dir = Path(tmp) / "cli_run"

            r_tpl = subprocess.run([sys.executable, str(REPO_ROOT / "product_testing_cli.py"), "templates"], capture_output=True, text=True, check=True)
            self.assertIn("ai_agent_product", r_tpl.stdout)

            subprocess.run([sys.executable, str(REPO_ROOT / "product_testing_cli.py"), "init", "--dir", str(init_dir)], capture_output=True, text=True, check=True)
            r_col = subprocess.run(
                [sys.executable, str(REPO_ROOT / "product_testing_cli.py"), "collect", "--dossier_dir", str(init_dir), "--repo", str(REPO_ROOT)],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("repo_scan", r_col.stdout)
            self.assertTrue((init_dir / "evidence" / "repo_scan_report.md").exists())

            r_run = subprocess.run(
                [sys.executable, str(REPO_ROOT / "product_testing_cli.py"), "run", "--dossier_dir", str(SAMPLE_PULSEBOARD), "--template", "ga_launch", "--mode", "handoff", "--out", str(out_dir)],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(r_run.stdout)["status"], "awaiting_agent")
            with mock_llm():
                run_product_evaluation(SAMPLE_PULSEBOARD, template="ga_launch", output_dir=out_dir, mode="api")

            r_val = subprocess.run(
                [sys.executable, str(REPO_ROOT / "product_testing_cli.py"), "validate", str(out_dir / "findings.json")],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("Validation PASSED", r_val.stdout)


class TestZeroConfigAutoRunner(unittest.TestCase):
    def test_classify_and_git_url_normalization(self) -> None:
        self.assertEqual(classify_target("https://github.com/google-research/paper-orchestra"), "git_url")
        self.assertEqual(classify_target("https://github.com/org/repo/tree/main"), "git_url")
        self.assertEqual(_normalize_git_clone_url("https://github.com/org/repo/tree/main"), "https://github.com/org/repo.git")
        self.assertEqual(classify_target("https://example.com"), "web_url")
        self.assertEqual(classify_target(str(SAMPLE_PULSEBOARD)), "dossier")
        self.assertEqual(classify_target(str(REPO_ROOT)), "local_repo")

    def test_auto_select_template(self) -> None:
        self.assertEqual(_auto_select_template("Uses OpenAI LLM and RAG prompts"), "ai_agent_product")
        self.assertEqual(_auto_select_template("REST API with OpenAPI and webhooks"), "api_platform")
        self.assertEqual(_auto_select_template("Next.js React web app"), "mobile_web_app")
        self.assertEqual(_auto_select_template("General software product"), "ga_launch")

    def test_direct_shorthand_local_repo_and_dossier(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_repo = Path(tmp) / "repo_eval"
            r_repo = subprocess.run(
                [
                    sys.executable, str(REPO_ROOT / "product_testing_cli.py"),
                    str(REPO_ROOT), "--mode", "handoff", "--out", str(out_repo),
                ],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("Waiting on your agent", r_repo.stdout)
            self.assertTrue((out_repo / "handoff_prompts" / "AGENT_TASKS.md").exists())

            out_dos = Path(tmp) / "dos_eval"
            r_dos = subprocess.run(
                [
                    sys.executable, str(REPO_ROOT / "product_testing_cli.py"),
                    str(SAMPLE_LEDGER), "--mode", "handoff", "--out", str(out_dos), "--json",
                ],
                capture_output=True, text=True, check=True,
            )
            parsed = json.loads(r_dos.stdout)
            self.assertEqual(parsed["status"], "awaiting_agent")
            self.assertEqual(parsed["target_type"], "dossier")
            self.assertEqual(parsed["template_selected"], "api_platform")

    def test_direct_live_url_against_loopback_server(self) -> None:
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.path == "/" else 404)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<html><body>Hello</body></html>")
            def log_message(self, *args): pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with mock_llm():
                    res = run_target_evaluation(
                    f"http://127.0.0.1:{port}",
                    output_dir=Path(tmp) / "url_out",
                    samples=2,
                    browser=False,
                )
                self.assertEqual(res["target_type"], "web_url")
                self.assertTrue(Path(res["output_paths"]["report_html"]).exists())
                self.assertIn("Target type : web_url", res["summary_text"])
        finally:
            server.shutdown()
            server.server_close()

    def test_git_url_clones_and_evaluates_mocked(self) -> None:
        def fake_clone(url, dest, timeout=120):
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "README.md").write_text("# DemoRepo\nA REST API with webhooks and OpenAPI spec.\n")
            (dest / "app.py").write_text("def handle(): return 'ok'\n")
            return dest

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("methods.auto_runner._clone_git_repo", side_effect=fake_clone), mock_llm():
                res = run_target_evaluation(
                    "https://github.com/acme/demo-api",
                    output_dir=Path(tmp) / "git_out",
                )
            self.assertEqual(res["target_type"], "git_url")
            self.assertEqual(res["template_selected"], "api_platform")
            self.assertTrue(Path(res["output_paths"]["report_html"]).exists())

    def test_repo_scanner_ignores_js_regexp_exec_but_catches_real_sinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "js_repo"
            ev = Path(tmp) / "ev"
            repo.mkdir()
            (repo / "parser.ts").write_text("export const m = /foo/.exec('foobar');\n")
            (repo / "danger.js").write_text("import cp from 'child_process'; cp.execSync('ls');\n")
            (repo / "script.py").write_text("exec('print(1)')\n")
            summary = scan_codebase_repo(repo, ev)
            flagged_files = {h["file"] for h in summary["hits"]}
            self.assertNotIn("parser.ts", flagged_files)
            self.assertIn("danger.js", flagged_files)
            self.assertIn("script.py", flagged_files)

    def test_exit_checklist_prompt_injection_avoids_unrelated_auth_hits(self) -> None:
        from methods.agents.refinement_agent import _evaluate_exit_checklist
        rep = {
            "canonical_findings": [
                {"id": "SEC-01", "severity": "P1", "category": "Auth", "title": "OAuth redirect mismatch", "description": "Missing auth header"},
                {"id": "SEC-05", "severity": "P2", "category": "AI", "title": "Indirect prompt injection risk", "description": "Untrusted input enters LLM"},
            ]
        }
        chk = _evaluate_exit_checklist(rep, {"exit_checks": ["Prompt injection red-team checks pass against untrusted inputs"]})
        self.assertEqual(len(chk), 1)
        self.assertEqual(chk[0]["status"], "CONDITIONAL")
        self.assertIn("SEC-05", chk[0]["note"])
        self.assertNotIn("SEC-01", chk[0]["note"])

    def test_dedup_synonym_canonicalization_merges_eslint_tsc_variants(self) -> None:
        from autoraters.finding_dedup import deduplicate_and_cluster
        items = [
            {
                "id": "QA-01", "perspective": "qa_sre", "severity": "P0",
                "category": "CI Quality",
                "title": "Frontend skips eslint/tsc on build",
                "standard_refs": ["ISO25010-REL"], "flow_ids": ["FLOW-06"], "requirement_ids": ["REQ-06"],
                "evidence_refs": ["next.config.ts"], "tags": ["ci", "eslint", "tsc"],
            },
            {
                "id": "ENG-02", "perspective": "engineer", "severity": "P1",
                "category": "Build Safety",
                "title": "Web builds disable ESLint and TypeScript checks",
                "standard_refs": ["ISO25010-REL"], "flow_ids": ["FLOW-06"], "requirement_ids": ["REQ-06"],
                "evidence_refs": ["next.config.ts"], "tags": ["build", "eslint", "typescript"],
            },
        ]
        canon, stats = deduplicate_and_cluster(items)
        self.assertEqual(stats["canonical_count"], 1)
        self.assertEqual(stats["merged_duplicates"], 1)
        self.assertEqual(canon[0]["id"], "QA-01")
        self.assertEqual(canon[0]["corroborated_by"], ["engineer"])

    def test_real_scanner_hits_always_reach_findings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "tiny_cli_tool"
            repo.mkdir()
            (repo / "README.md").write_text("# TinyCSV\nA free local CLI tool that sorts CSV files.\n")
            fake_key = "AKIA" + "9876543210FEDCBA"
            (repo / "cli.py").write_text(f"TOKEN = '{fake_key}'\ndef run(x): return eval(x)\n")
            out = Path(tmp) / "out"
            with mock_llm():
                res = run_target_evaluation(str(repo), output_dir=out, mode="api")
            rep = load_json_file(out / "findings.json")
            active = [f for f in rep["canonical_findings"] if not f.get("duplicate_of")]
            titles_low = " | ".join(f["title"].lower() for f in active)
            self.assertIn("secret", titles_low)
            self.assertIn("code/command execution", titles_low)
            self.assertIn("no ci workflow", titles_low)
            self.assertIn("no automated test files", titles_low)
            self.assertEqual(res["decision"], "BLOCK")
            # Raw secret must NEVER leak into report artifacts
            self.assertNotIn(fake_key, (out / "final_release_report.md").read_text())

    def test_refuter_excerpt_reaches_late_proof_and_marks_cuts(self) -> None:
        from methods.agents.refinement_agent import _collect_evidence_excerpt
        from methods.prompts.refinement_agent import REFUTER_SYSTEM_PROMPT
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            filler = [f"Walkthrough note {i}: screen loads fine." for i in range(1, 400)]
            filler[349] = "Note 350: Incidents tab badge says 12 but the list shows 9."
            (root / "notes.md").write_text("\n".join(filler))
            (root / "short.md").write_text("tiny file\nsecond line")
            dossier = {"root": str(root)}

            by_line = _collect_evidence_excerpt({"evidence_refs": ["notes.md:350"]}, dossier)
            self.assertIn("badge says 12", by_line)
            self.assertIn("PARTIAL", by_line)
            self.assertIn("[... lines 1-337 not shown ...]", by_line)

            by_quote = _collect_evidence_excerpt({"evidence_refs": ["notes.md"], "evidence_quotes": ["badge says 12 but the list shows 9"]}, dossier)
            self.assertIn("  350| Note 350", by_quote)

            no_anchor = _collect_evidence_excerpt({"evidence_refs": ["notes.md"]}, dossier)
            self.assertNotIn("badge says 12", no_anchor)
            self.assertIn("not shown", no_anchor)  # cut is announced, never silent

            whole = _collect_evidence_excerpt({"evidence_refs": ["short.md", "gone.md"]}, dossier)
            self.assertIn("short.md (complete, 2 lines)", whole)
            self.assertIn("Cited but not found in this prompt: gone.md", whole)
        self.assertIn("never choose `KILL` because of missing", REFUTER_SYSTEM_PROMPT)

    def test_adversarial_refuter_kills_disproved_and_downgrades_overstated(self) -> None:
        from methods.agents.refinement_agent import run_adversarial_refuter_pass
        candidates = [
            {"id": "FP-01", "perspective": "security_privacy", "severity": "P0", "category": "AI", "title": "Prompt injection bug", "description": "no llm", "evidence_refs": ["product_brief.md"], "verification_status": "hypothesis_needs_verification", "confidence": "low"},
            {"id": "OVR-01", "perspective": "engineer", "severity": "P0", "category": "Perf", "title": "Minor slowdown", "description": "slow", "evidence_refs": ["product_brief.md"], "verification_status": "dossier_gap", "confidence": "medium"},
            {"id": "REAL-01", "perspective": "security_privacy", "severity": "P0", "category": "Auth", "title": "Exposed secret key", "description": "real key", "evidence_refs": ["app.py:1"], "verification_status": "verified_evidence", "confidence": "high"},
        ]
        def fake_refuter(prompt, **kwargs):
            if "FP-01" in prompt:
                return {"parsed_response": {"finding_id": "FP-01", "verdict": "KILL", "new_severity": "P0", "reason": "No LLM in codebase.", "evidence_cited": ["product_brief.md"]}}
            if "OVR-01" in prompt:
                return {"parsed_response": {"finding_id": "OVR-01", "verdict": "DOWNGRADE", "new_severity": "P2", "reason": "Minor impact only.", "evidence_cited": ["product_brief.md"]}}
            return {"parsed_response": {"finding_id": "REAL-01", "verdict": "KEEP", "new_severity": "P0", "reason": "Confirmed leaked credential.", "evidence_cited": ["app.py:1"]}}

        with mock.patch("methods.agents.refinement_agent.call_llm", side_effect=fake_refuter):
            surviving, kill_list, _, summary = run_adversarial_refuter_pass(
                candidates, dossier={"root": "."}, mode="api", max_workers=2,
            )
        self.assertEqual(summary, {"checked": 3, "killed": 1, "downgraded": 1, "kept": 2, "pending": []})
        self.assertEqual([k["id"] for k in kill_list], ["FP-01"])
        by_id = {f["id"]: f for f in surviving}
        self.assertNotIn("FP-01", by_id)
        self.assertEqual(by_id["OVR-01"]["severity"], "P2")
        self.assertEqual(by_id["REAL-01"]["severity"], "P0")


if __name__ == "__main__":
    unittest.main()

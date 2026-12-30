#!/usr/bin/env python3
# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""ProductOrchestra CLI — Multi-Agent Product Testing & Release Readiness Framework.

Subcommands:
  test       Drop in ANY URL, GitHub/Git repo link, local repo, or dossier (also default!)
  run        Run the full 5-step multi-perspective evaluation on one dossier
  collect    Collect live evidence from a codebase repo and/or live HTTP/browser URL
  batch      Evaluate a directory of dossiers in parallel with resume support
  init       Scaffold a starter product dossier directory
  validate   Validate a generated findings.json against schema & gate invariants
  compare    Side-by-side comparison of two release reports (SxS autorater)
  templates  List built-in release gate templates
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from autoraters.sxs_report_quality import compare_reports_sxs
from collectors import collect_browser_evidence, probe_http_target, scan_codebase_repo
from methods.auto_runner import run_target_evaluation
from methods.product_tester import (
    TEMPLATES_DIR,
    run_batch_evaluations,
    run_product_evaluation,
)
from schemas.contracts import ALL_PERSPECTIVES, validate_release_report
from utils.common_utils import load_json_file, write_text_file
from utils.llm_backend_utils import PROVIDERS, detect_provider, load_dotenv_file

STARTER_FILES = {
    "product_brief.md": """# Product Brief: My Product

## Vision & Target Users
Describe who uses this product and the core job-to-be-done.

## Goals & Success Metrics (KPIs)
- Metric 1: activation rate target
- Metric 2: retention / quality target

## Pricing, Quotas & Packaging
Describe plans, trial limits, quota warnings, and overage behavior.

## Non-Goals
Explicitly list what is out of scope for this release.
""",
    "spec_and_flows.md": """# Specification & Critical Flows

## Requirements
- **REQ-01 (MUST):** Core user workflow end-to-end.
- **REQ-02 (MUST):** Multi-tenant workspace access control and RBAC.
- **REQ-03:** Self-serve data export and deletion.

## Critical Journeys
- **FLOW-01:** First-time onboarding and sample-data activation.
- **FLOW-02:** Core daily operator workflow (desktop + mobile).
- **FLOW-03:** Settings, billing, webhook integration, and error recovery.
""",
    "engineering_context.md": """# Engineering Context

## Architecture & Dependencies
Describe backend, frontend, database, queues, and external APIs/LLMs.

## Reliability, SLOs & Rollback
- Target availability / latency SLOs (p95/p99)
- Alerting, runbook, rollback procedure, feature flags

## Security & Privacy
- Authentication (SSO/MFA/session TTL)
- Authorization / tenant isolation
- Rate limiting, SSRF, PII logging & GDPR retention
""",
    "release_guidelines.md": """# Release Guidelines

Target gate: GA launch.
Highlight any regulatory, enterprise procurement, or deadline constraints.
""",
    "evidence/README.md": """# Evidence Folder

Place real logs, load-test summaries, UX walkthrough notes, screenshots,
HAR traces, or API error samples here so agents can ground findings with
`verification_status: "verified_evidence"`.
""",
}


def cmd_test(args: argparse.Namespace) -> int:
    perspectives = (
        [p.strip() for p in args.perspectives.split(",") if p.strip()]
        if args.perspectives
        else list(ALL_PERSPECTIVES)
    )
    res = run_target_evaluation(
        target=args.target,
        template=args.template,
        output_dir=args.output_dir,
        mode=args.mode,
        model_name=args.model_name,
        reflection_model_name=args.reflection_model_name,
        provider=args.provider,
        max_reflections=args.max_reflections,
        max_workers=args.max_workers,
        perspectives=perspectives,
        samples=args.samples,
        browser=not args.no_browser,
    )
    if args.json:
        out_obj = {k: v for k, v in res.items() if k != "summary_text"}
        print(json.dumps(out_obj, indent=2))
    else:
        print(res["summary_text"])
    if args.fail_on_block and res.get("decision") == "BLOCK":
        return 2
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.dir)
    if target.exists() and any(target.iterdir()) and not args.force:
        print(f"Error: Directory '{target}' is not empty (use --force to overwrite).", file=sys.stderr)
        return 1
    for rel, content in STARTER_FILES.items():
        write_text_file(target / rel, content)
    print(f"Initialized starter product dossier at: {target.resolve()}")
    return 0


def cmd_templates(_args: argparse.Namespace) -> int:
    print("Available ProductOrchestra release gate templates:")
    for d in sorted(TEMPLATES_DIR.iterdir()):
        if not d.is_dir():
            continue
        rubric = load_json_file(d / "rubric.json", default={})
        print(
            f"  - {d.name:<18} {rubric.get('name', d.name)} "
            f"(SHIP >= {rubric.get('ship_min_overall', 8.0)}, block_on_p0={rubric.get('block_on_p0', True)})"
        )
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    perspectives = (
        [p.strip() for p in args.perspectives.split(",") if p.strip()]
        if args.perspectives
        else list(ALL_PERSPECTIVES)
    )
    res = run_product_evaluation(
        dossier_dir=args.dossier_dir,
        template=args.template,
        output_dir=args.output_dir,
        mode=args.mode,
        model_name=args.model_name,
        reflection_model_name=args.reflection_model_name,
        provider=args.provider,
        max_reflections=args.max_reflections,
        max_workers=args.max_workers,
        perspectives=perspectives,
    )
    print(json.dumps(res, indent=2))
    if args.fail_on_block and res.get("decision") == "BLOCK":
        return 2
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    res = run_batch_evaluations(
        root_dossiers_dir=args.root_dir,
        output_dir=args.output_dir,
        template=args.template,
        mode=args.mode,
        model_name=args.model_name,
        provider=args.provider,
        max_reflections=args.max_reflections,
        max_workers=args.max_workers,
    )
    print(json.dumps(res, indent=2))
    return 0 if res["failed"] == 0 else 1


def cmd_validate(args: argparse.Namespace) -> int:
    path = Path(args.report_json)
    if not path.exists():
        print(f"Error: File not found: {path}", file=sys.stderr)
        return 1
    report = load_json_file(path)
    errors = validate_release_report(report)
    if errors:
        print("Validation FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"Validation PASSED: {path} (decision={report['executive_verdict']['decision']})")
    return 0


def cmd_collect(args: argparse.Namespace) -> int:
    dossier_dir = Path(args.dossier_dir)
    ev_dir = dossier_dir / "evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)
    results: dict = {"evidence_dir": str(ev_dir.resolve())}
    if args.repo:
        results["repo_scan"] = scan_codebase_repo(args.repo, ev_dir)
    if args.url:
        results["http_probe"] = probe_http_target(args.url, ev_dir, samples=args.samples)
        if args.browser:
            results["browser_capture"] = collect_browser_evidence(args.url, ev_dir)
    if not args.repo and not args.url:
        print("Error: Provide at least one of --repo or --url.", file=sys.stderr)
        return 1
    print(json.dumps(results, indent=2))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    rep_a = load_json_file(args.report_a)
    rep_b = load_json_file(args.report_b)
    res = compare_reports_sxs(
        rep_a,
        rep_b,
        mode=args.mode,
        model_name=args.model_name,
        provider=args.provider,
    )
    print(json.dumps(res, indent=2))
    return 0


def _add_llm_args(p: argparse.ArgumentParser, modes=("auto", "handoff")) -> None:
    p.add_argument("--mode", choices=[*modes, "llm", "api"], default="auto",
                   help="auto (default): run the personas through your signed-in claude/codex/grok CLI or an API key; "
                        "if none is found, fall back to handoff. handoff: write persona prompts for your own agent's subagents.")
    p.add_argument("--model", "--model_name", dest="model_name", default=None,
                   help="Model name (default: PO_MODEL, else the CLI's own configured default)")
    p.add_argument("--provider", default=None, choices=PROVIDERS, help="Force a backend (default: PO_PROVIDER, else auto-detect)")
    p.add_argument("--max_reflections", type=int, default=2, help="Refuter rounds (0 skips the refuter)")
    p.add_argument("--max_workers", type=int, default=4, help="Parallel perspective workers")


def _add_eval_args(p: argparse.ArgumentParser) -> None:
    _add_llm_args(p)
    p.add_argument("--out", "--output_dir", dest="output_dir", default=None, help="Output bundle directory")
    p.add_argument("--reflection_model_name", default=None, help="Optional separate model for the refuter/board review")
    p.add_argument("--perspectives", default=None, help="Comma-separated subset of perspectives")
    p.add_argument("--fail_on_block", action="store_true", help="Exit with code 2 if decision is BLOCK")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="product-orchestra",
        description="Multi-agent product testing. Usage: product-orchestra <url | git repo | local dir | dossier>",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_test = sub.add_parser("test", help="Test ANY URL, Git repo link, local repo, or dossier (default command)")
    p_test.add_argument("target", help="URL, Git repo link, local repo, or dossier dir")
    p_test.add_argument("--template", default="auto", help="Release template or 'auto' (default)")
    _add_eval_args(p_test)
    p_test.add_argument("--samples", type=int, default=5, help="HTTP latency probe sample count for URLs")
    p_test.add_argument("--no_browser", action="store_true", help="Skip optional Playwright check for URLs")
    p_test.add_argument("--json", action="store_true", help="Print JSON instead of terminal summary")
    p_test.set_defaults(func=cmd_test)

    p_init = sub.add_parser("init", help="Create a starter product dossier folder")
    p_init.add_argument("--dir", required=True, help="Target dossier directory")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing files")
    p_init.set_defaults(func=cmd_init)

    p_tpl = sub.add_parser("templates", help="List built-in release gate templates")
    p_tpl.set_defaults(func=cmd_templates)

    p_run = sub.add_parser("run", help="Run full multi-perspective product test pipeline on a dossier")
    p_run.add_argument("--dossier_dir", required=True, help="Path to raw product dossier directory")
    p_run.add_argument("--template", default="ga_launch", help="Release template name or directory path")
    _add_eval_args(p_run)
    p_run.set_defaults(func=cmd_run)

    p_batch = sub.add_parser("batch", help="Batch-evaluate multiple product dossiers")
    p_batch.add_argument("--root_dir", required=True, help="Folder containing product dossier subdirectories")
    p_batch.add_argument("--out", "--output_dir", dest="output_dir", required=True, help="Output folder for batch reports & resume log")
    p_batch.add_argument("--template", default="ga_launch")
    _add_llm_args(p_batch)
    p_batch.set_defaults(func=cmd_batch)

    p_val = sub.add_parser("validate", help="Validate a generated findings.json report")
    p_val.add_argument("report_json", help="Path to findings.json")
    p_val.set_defaults(func=cmd_validate)

    p_cmp = sub.add_parser("compare", help="Side-by-side comparison of two findings.json reports")
    p_cmp.add_argument("report_a", help="Baseline findings.json")
    p_cmp.add_argument("report_b", help="Candidate findings.json")
    _add_llm_args(p_cmp, modes=("auto",))
    p_cmp.set_defaults(func=cmd_compare)

    p_col = sub.add_parser("collect", help="Collect live evidence from a codebase repo and/or live HTTP/browser URL")
    p_col.add_argument("--dossier_dir", required=True, help="Target dossier directory (writes into <dir>/evidence/)")
    p_col.add_argument("--repo", default=None, help="Local codebase directory to statically scan")
    p_col.add_argument("--url", default=None, help="Live HTTP/HTTPS URL to probe")
    p_col.add_argument("--samples", type=int, default=5, help="HTTP latency probe sample count")
    p_col.add_argument("--browser", action="store_true", help="Also run optional Playwright desktop/mobile capture")
    p_col.set_defaults(func=cmd_collect)

    return parser


def _resolve_mode(args: argparse.Namespace) -> None:
    """Map auto/llm onto the internal modes and say which backend runs, so nothing is silent."""
    mode = getattr(args, "mode", None)
    if mode is None or mode == "handoff":
        return
    try:
        provider = detect_provider(args.model_name, args.provider)
    except ValueError as exc:
        raise SystemExit(f"Error: {exc}")
    if provider is None:
        if mode in ("llm", "api"):
            raise SystemExit("Error: no LLM found. Sign in to `claude`, `codex` or `grok`, or set an API key (see .env.example).")
        if args.command == "compare":
            args.mode = "heuristic"  # plain-code side-by-side scoring
            return
        print("No claude/codex/grok CLI or API key found -> handoff mode: writing persona prompts for your agent.\n", file=sys.stderr)
        args.mode = "handoff"
        return
    args.mode, args.provider = "api", provider
    print(f"Using {provider} ({args.model_name or os.environ.get('PO_MODEL') or 'its default model'}). "
          f"Inside an agent, pass --mode handoff to use its own subagents instead.\n", file=sys.stderr)


_KNOWN_COMMANDS = {"test", "run", "collect", "batch", "init", "validate", "compare", "templates", "-h", "--help"}


def main(argv: list[str] | None = None) -> int:
    load_dotenv_file()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    # Ergonomic drop-in shorthand: `product-orchestra https://...` or `product-orchestra .`
    if raw_argv and raw_argv[0] not in _KNOWN_COMMANDS and not raw_argv[0].startswith("-"):
        raw_argv = ["test", *raw_argv]
    parser = build_parser()
    args = parser.parse_args(raw_argv)
    _resolve_mode(args)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

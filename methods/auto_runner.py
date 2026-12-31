# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Zero-config target auto-runner: drop in ANY link, repo, or dossier path.

Automatically detects target type:
  1. GitHub / GitLab / Bitbucket / `*.git` URL -> shallow clones to temp dir,
     builds an auto-dossier from repo README/docs, runs static `repo_scanner`.
  2. Any other `http://` or `https://` URL -> builds an auto-dossier, runs
     read-only `http_prober` (+ optional Playwright `browser_collector` if installed).
  3. Local dossier directory (contains `product_brief.md` or `spec_and_flows.md`)
     -> evaluates directly.
  4. Any other local directory (codebase repo) -> builds an auto-dossier from
     README/docs, runs static `repo_scanner`.

Then auto-selects the best release gate template (`ai_agent_product`,
`api_platform`, `mobile_web_app`, or `ga_launch`) and executes the full
7-perspective + 5-user-archetype ProductOrchestra pipeline.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from collectors import collect_browser_evidence, probe_http_target, scan_codebase_repo
from methods.product_tester import run_product_evaluation
from utils.common_utils import load_json_file, slugify, timestamp_slug, write_text_file

_GIT_HOSTS = ("github.com", "gitlab.com", "bitbucket.org", "codeberg.org")


def classify_target(target: str) -> str:
    """Classify user input into: `git_url`, `web_url`, `dossier`, or `local_repo`."""
    t = target.strip()
    if t.startswith("git@") or t.endswith(".git"):
        return "git_url"
    if t.startswith(("http://", "https://")):
        parsed = urlparse(t)
        host = (parsed.hostname or "").lower()
        parts = [p for p in parsed.path.split("/") if p]
        if any(host == g or host.endswith("." + g) for g in _GIT_HOSTS) and len(parts) >= 2:
            return "git_url"
        return "web_url"
    p = Path(t)
    if p.exists() and p.is_dir():
        if (p / "product_brief.md").exists() or (p / "spec_and_flows.md").exists():
            return "dossier"
        return "local_repo"
    raise FileNotFoundError(
        f"Target not found or unsupported: '{target}'. Pass a URL (https://...), "
        f"a Git repo link (https://github.com/org/repo), a local repo path, or a dossier directory."
    )


def _normalize_git_clone_url(url: str) -> str:
    if url.startswith("git@") or url.endswith(".git"):
        return url
    parsed = urlparse(url)
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) >= 2:
        return f"{parsed.scheme}://{parsed.netloc}/{parts[0]}/{parts[1]}.git"
    return url


def _clone_git_repo(url: str, dest: Path, timeout: int = 120) -> Path:
    clone_url = _normalize_git_clone_url(url)
    res = subprocess.run(
        ["git", "clone", "--depth", "1", clone_url, str(dest)],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if res.returncode != 0:
        raise RuntimeError(f"git clone failed for '{clone_url}': {res.stderr.strip() or res.stdout.strip()}")
    return dest


def _extract_repo_overview(repo_dir: Path) -> Dict[str, str]:
    readme_text = ""
    for name in ("README.md", "readme.md", "README.rst", "README.txt"):
        p = repo_dir / name
        if p.exists():
            readme_text = p.read_text(encoding="utf-8", errors="replace")[:14000]
            break

    extra_docs: List[str] = []
    for name in ("ARCHITECTURE.md", "SECURITY.md", "CONTRIBUTING.md", "API.md", "CHANGELOG.md"):
        p = repo_dir / name
        if p.exists():
            extra_docs.append(f"## {name}\n\n" + p.read_text(encoding="utf-8", errors="replace")[:6000])

    # Inventory top-level manifests for quick engineering context
    manifests = [
        m
        for m in (
            "package.json", "pyproject.toml", "requirements.txt", "go.mod",
            "Cargo.toml", "pom.xml", "Gemfile", "Dockerfile", "docker-compose.yml",
            "openapi.json", "openapi.yaml", "swagger.json",
        )
        if (repo_dir / m).exists()
    ]
    return {
        "readme": readme_text,
        "extra_docs": "\n\n".join(extra_docs),
        "manifests": ", ".join(manifests) or "none detected at root",
    }


def _auto_select_template(
    blob: str,
    repo_scan: Optional[Dict[str, Any]] = None,
    http_probe: Optional[Dict[str, Any]] = None,
) -> str:
    """Pick the best release gate template automatically from real target signals."""
    bl = blob.lower()
    if (repo_scan and repo_scan.get("signals", {}).get("has_llm_calls")) or re.search(
        r"\b(llm|gpt|gemini|claude|openai|anthropic|rag|agentic|prompt injection|ai agent)\b", bl
    ):
        return "ai_agent_product"
    if (http_probe and http_probe.get("openapi_endpoint")) or (
        re.search(r"\b(rest api|graphql|sdk|openapi|swagger|webhook|endpoint)\b", bl)
        and not re.search(r"\b(react|next\.js|vue|svelte|ios|android|mobile app)\b", bl)
    ):
        return "api_platform"
    if re.search(r"\b(react|next\.js|vue|svelte|tailwind|wcag|lighthouse|ios|android|mobile)\b", bl):
        return "mobile_web_app"
    return "ga_launch"


def _build_repo_dossier(repo_dir: Path, dossier_dir: Path, source_label: str, repo_scan: Dict[str, Any]) -> None:
    overview = _extract_repo_overview(repo_dir)
    name = repo_dir.name if repo_dir.name != "repo" else slugify(source_label.split("/")[-1].replace(".git", ""))
    if source_label.startswith("http"):
        parts = [p for p in urlparse(source_label).path.split("/") if p]
        if len(parts) >= 2:
            name = f"{parts[0]}/{parts[1].replace('.git', '')}"

    brief = (
        f"# Product Brief: {name}\n\n"
        f"> Auto-generated from `{source_label}` by ProductOrchestra.\n\n"
        + (overview["readme"] or f"Repository `{name}` (no README found at root).")
    )
    sigs = repo_scan.get("signals", {})
    eng = (
        f"# Engineering Context: {name}\n\n"
        f"- **Source:** `{source_label}`\n"
        f"- **Detected manifests:** {overview['manifests']}\n"
        f"- **Files scanned:** {repo_scan.get('files_scanned', 0)}\n"
        f"- **Test files detected:** {repo_scan.get('test_files_count', 0)}\n"
        f"- **CI workflows detected:** {repo_scan.get('ci_files_count', 0)}\n"
        f"- **Static risk hits:** {repo_scan.get('risk_hits_count', 0)}\n"
        + "\n".join(f"- `{k}`: `{v}`" for k, v in sigs.items())
        + "\n\n"
        + overview["extra_docs"]
    )
    write_text_file(dossier_dir / "product_brief.md", brief)
    write_text_file(dossier_dir / "engineering_context.md", eng)
    write_text_file(
        dossier_dir / "spec_and_flows.md",
        f"# Auto-Extracted Specification: {name}\n\n"
        "- **REQ-01 (MUST):** Core product flows operate correctly and safely as documented.\n"
        "- **REQ-02 (MUST):** Security, authorization, secrets hygiene, and error handling meet production bar.\n"
        "- **FLOW-01:** Primary end-to-end onboarding and core user workflow.\n"
        "- **FLOW-02:** Error recovery, edge cases, and operational readiness.\n",
    )
    write_text_file(
        dossier_dir / "release_guidelines.md",
        f"# Release Guidelines: {name}\n\n"
        "Auto-evaluated via ProductOrchestra zero-config runner. "
        "Treat `hypothesis_needs_verification` items as follow-up live checks.\n",
    )


def _build_url_dossier(
    url: str,
    dossier_dir: Path,
    http_probe: Dict[str, Any],
    browser_cap: Optional[Dict[str, Any]],
) -> None:
    parsed = urlparse(url)
    host = parsed.hostname or url
    body_preview = http_probe.get("probe_404", {}).get("body_preview", "")
    missing_hdrs = http_probe.get("missing_security_headers", [])
    lat = http_probe.get("latency_ms", {})
    brief = (
        f"# Product Brief: {host}\n\n"
        f"> Auto-generated from live URL `{url}` by ProductOrchestra.\n\n"
        f"Live web/API product reachable at `{url}`.\n"
    )
    eng = (
        f"# Engineering Context: {host}\n\n"
        f"- **Target URL:** `{url}`\n"
        f"- **HTTPS enabled:** `{http_probe.get('https_enabled')}`\n"
        f"- **Latency (ms):** p50={lat.get('p50')} · p95={lat.get('p95')} · p99={lat.get('p99')}\n"
        f"- **Missing security headers:** {', '.join(missing_hdrs) or 'None'}\n"
        f"- **Cookie issues:** {', '.join(http_probe.get('cookie_issues', [])) or 'None observed'}\n"
        f"- **Request ID header present:** `{http_probe.get('has_request_id_header')}`\n"
        f"- **Rate-limit headers present:** `{http_probe.get('has_rate_limit_headers')}`\n"
        f"- **CORS Allow-Origin:** `{http_probe.get('cors_allow_origin') or 'not set'}`\n"
        f"- **OpenAPI endpoint:** `{http_probe.get('openapi_endpoint') or 'not detected'}`\n"
        f"- **404 contract:** HTTP `{http_probe.get('probe_404', {}).get('status')}` json=`{http_probe.get('probe_404', {}).get('is_json')}`\n"
    )
    if browser_cap:
        eng += f"- **Browser capture status:** `{browser_cap.get('status')}`\n"
    if body_preview:
        eng += f"\n## 404 Response Sample\n```\n{body_preview[:240]}\n```\n"

    write_text_file(dossier_dir / "product_brief.md", brief)
    write_text_file(dossier_dir / "engineering_context.md", eng)
    write_text_file(
        dossier_dir / "spec_and_flows.md",
        f"# Auto-Extracted Live Flows: {host}\n\n"
        "- **REQ-01 (MUST):** Production HTTPS, security headers, cookies, and error contracts meet release bar.\n"
        "- **REQ-02 (MUST):** Latency, mobile usability, accessibility, and user onboarding work smoothly.\n"
        "- **FLOW-01:** Cold-load landing / primary user entry point (desktop & mobile).\n"
        "- **FLOW-02:** Error / 404 handling and API/rate-limit resilience.\n",
    )
    write_text_file(
        dossier_dir / "release_guidelines.md",
        f"# Release Guidelines: {host}\n\n"
        "Auto-evaluated via read-only live HTTP probe (+ optional Playwright browser capture).\n",
    )


def format_terminal_summary(result: Dict[str, Any], report: Dict[str, Any]) -> str:
    """Format a crisp, immediately readable executive summary for chat/terminal."""
    verdict = report.get("executive_verdict", {})
    sev = verdict.get("severity_counts", {})
    ver = verdict.get("verification_counts", {})
    meta = report.get("metadata", {})
    perspectives = report.get("perspectives", {})
    short = {
        "product_manager": "PM",
        "user": "User",
        "ux_design": "UX",
        "engineer": "Eng",
        "qa_sre": "QA/SRE",
        "security_privacy": "Sec/Priv",
        "ops_growth": "Ops/Growth",
    }
    score_line = " | ".join(
        f"{short[p]}={float(perspectives[p].get('readiness_score', 0)):.1f}"
        for p in short
        if p in perspectives
    )
    r_sum = report.get("refuter_summary") or {}
    lines = [
        f"=== ProductOrchestra: {meta.get('product_name', 'Product')} ===",
        f"Target type : {result.get('target_type', 'dossier')}  |  Gate: {meta.get('template_id')}  |  Mode: {meta.get('mode')}",
        f"Decision    : {verdict.get('decision')}  |  Weighted Readiness: {verdict.get('product_readiness_score')}/10",
        f"Perspectives: {score_line}",
        f"Findings    : {verdict.get('total_canonical_findings')} canonical (P0={sev.get('P0', 0)}, P1={sev.get('P1', 0)}, P2={sev.get('P2', 0)}, P3={sev.get('P3', 0)})",
        f"Evidence    : verified={ver.get('verified_evidence', 0)}, dossier_gap={ver.get('dossier_gap', 0)}, needs_check={ver.get('hypothesis_needs_verification', 0)}",
    ]
    if r_sum.get("checked"):
        lines.append(
            f"Refuter     : {r_sum['checked']} checked -> {r_sum.get('killed', 0)} killed, {r_sum.get('downgraded', 0)} downgraded, {r_sum.get('kept', 0)} kept"
        )
    oi = report.get("open_items") or {}
    if oi.get("additional_issues") or oi.get("open_questions"):
        lines.append(
            f"Also raised: {len(oi.get('additional_issues', []))} other issue(s) beyond the finding limit, "
            f"{len(oi.get('open_questions', []))} open question(s) (see report section 5)"
        )
    if report.get("refuter_kill_list"):
        lines.append("\nRefuter Kill List:")
        for k in report["refuter_kill_list"][:6]:
            lines.append(f"  - KILLED [{k['id']}] {k['title']} ({k['reason']})")
    if verdict.get("blockers"):
        lines.append("\nRelease Blockers (P0):")
        for b in verdict["blockers"][:8]:
            lines.append(f"  - [{b['id']}] {b['title']}")
    if verdict.get("conditions_for_ship"):
        lines.append("\nTop Conditions (P1):")
        for c in verdict["conditions_for_ship"][:6]:
            lines.append(f"  - [{c['id']}] ({c.get('owner') or 'TBD'}) {c['title']}")
    lines.extend([
        "\nOutputs:",
        f"  HTML report : {result['output_paths']['report_html']}",
        f"  MD report   : {result['output_paths']['report_md']}",
        f"  Findings    : {result['output_paths']['findings_json']}",
        f"  Remediation : {result['output_paths']['remediation_md']}",
        f"  Test matrix : {result['output_paths']['test_matrix_csv']}",
    ])
    return "\n".join(lines)


def run_target_evaluation(
    target: str,
    template: str = "auto",
    output_dir: Optional[str | Path] = None,
    mode: str = "api",
    model_name: Optional[str] = None,
    reflection_model_name: Optional[str] = None,
    provider: Optional[str] = None,
    max_reflections: int = 2,
    max_workers: int = 4,
    perspectives: Optional[List[str]] = None,
    samples: int = 5,
    browser: bool = True,
) -> Dict[str, Any]:
    """One-command entry point: accepts ANY URL, Git repo link, local repo, or dossier."""
    target_type = classify_target(target)
    label = slugify(target.replace("https://", "").replace("http://", ""), max_len=36)
    out = Path(output_dir) if output_dir else Path.cwd() / "product_test_runs" / f"{label}_{timestamp_slug()}"
    out.mkdir(parents=True, exist_ok=True)

    repo_scan: Optional[Dict[str, Any]] = None
    http_probe: Optional[Dict[str, Any]] = None
    browser_cap: Optional[Dict[str, Any]] = None
    code_dir: Optional[str] = None

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        if target_type == "dossier":
            dossier_dir = Path(target)
            blob = "\n".join(
                (dossier_dir / f).read_text(encoding="utf-8", errors="replace")[:8000]
                for f in ("product_brief.md", "spec_and_flows.md", "engineering_context.md")
                if (dossier_dir / f).exists()
            )
        elif target_type == "git_url":
            # Handoff keeps the clone so subagents can read the real code (and reruns skip cloning).
            dest = (out / "repo") if mode == "handoff" else (tmp_path / "repo")
            cloned = dest if (dest / ".git").exists() else _clone_git_repo(target, dest)
            code_dir = str(cloned)
            dossier_dir = tmp_path / "auto_dossier"
            dossier_dir.mkdir(parents=True, exist_ok=True)
            repo_scan = scan_codebase_repo(cloned, dossier_dir / "evidence")
            _build_repo_dossier(cloned, dossier_dir, target, repo_scan)
            blob = (dossier_dir / "product_brief.md").read_text(encoding="utf-8") + "\n" + (dossier_dir / "engineering_context.md").read_text(encoding="utf-8")
        elif target_type == "local_repo":
            repo_path = Path(target).resolve()
            code_dir = str(repo_path)
            dossier_dir = tmp_path / "auto_dossier"
            dossier_dir.mkdir(parents=True, exist_ok=True)
            repo_scan = scan_codebase_repo(repo_path, dossier_dir / "evidence")
            _build_repo_dossier(repo_path, dossier_dir, str(repo_path), repo_scan)
            blob = (dossier_dir / "product_brief.md").read_text(encoding="utf-8") + "\n" + (dossier_dir / "engineering_context.md").read_text(encoding="utf-8")
        else:  # web_url
            dossier_dir = tmp_path / "auto_dossier"
            dossier_dir.mkdir(parents=True, exist_ok=True)
            http_probe = probe_http_target(target, dossier_dir / "evidence", samples=samples)
            if browser:
                browser_cap = collect_browser_evidence(target, dossier_dir / "evidence")
            _build_url_dossier(target, dossier_dir, http_probe, browser_cap)
            blob = (dossier_dir / "product_brief.md").read_text(encoding="utf-8") + "\n" + (dossier_dir / "engineering_context.md").read_text(encoding="utf-8")

        chosen_template = (
            _auto_select_template(blob, repo_scan=repo_scan, http_probe=http_probe)
            if template == "auto"
            else template
        )

        res = run_product_evaluation(
            dossier_dir=dossier_dir,
            template=chosen_template,
            output_dir=out,
            mode=mode,
            model_name=model_name,
            reflection_model_name=reflection_model_name,
            provider=provider,
            max_reflections=max_reflections,
            max_workers=max_workers,
            perspectives=perspectives,
            code_dir=code_dir,
        )

    res["target"] = target
    res["target_type"] = target_type
    res["template_selected"] = chosen_template
    if browser_cap is not None:
        res["browser_capture_status"] = browser_cap.get("status")
    if res["status"] != "complete":
        res["summary_text"] = (
            f"Waiting on your agent: {len(res['pending'])} {res['stage']} to run.\n"
            f"Open {res['tasks_file']}, spawn one subagent per prompt, save each JSON response,\n"
            f"then re-run this exact same command (same flags, same --out {out})."
        )
        return res
    report = load_json_file(res["output_paths"]["findings_json"])
    res["summary_text"] = format_terminal_summary(res, report)
    return res

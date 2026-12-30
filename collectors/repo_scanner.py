# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Static codebase evidence collector (pure Python stdlib).

Scans a source repository for real security, reliability, privacy, AI-safety,
observability, and test-hygiene signals and emits dossier evidence artifacts.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from utils.common_utils import write_json_file, write_text_file

IGNORE_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
    ".next", ".pytest_cache", "coverage", ".mypy_cache", "demo_run", "runs",
}
SCAN_EXTS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb", ".php",
    ".sql", ".yaml", ".yml", ".json", ".toml", ".sh", ".env",
}
MAX_FILE_BYTES = 512_000

_RISK_PATTERNS: List[Tuple[str, str, str, re.Pattern[str], set[str] | None]] = [
    ("P0", "secret_exposure", "Possible hardcoded secret / API key", re.compile(r"(AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"), None),
    ("P0", "code_execution", "Dynamic code execution (`eval`/`exec`)", re.compile(r"(?<![\w.])(?:eval|exec)\s*\("), {".py", ".sh", ".rb", ".php"}),
    ("P0", "code_execution", "Dynamic JS code/command execution (`eval`/`new Function`/`child_process.exec`)", re.compile(r"(?:(?<![\w.])eval\s*\(|new\s+Function\s*\(|(?:child_process\.)?execSync\s*\(|child_process\.exec\s*\()"), {".js", ".ts", ".tsx", ".jsx"}),
    ("P0", "unsafe_deserialize", "Unsafe deserialization (`pickle.loads` / `yaml.load`)", re.compile(r"(pickle\.loads?\s*\(|yaml\.load\s*\([^)]*\))"), None),
    ("P1", "command_injection", "Shell execution with `shell=True`", re.compile(r"shell\s*=\s*True"), None),
    ("P1", "xss_sink", "Raw HTML injection sink (`innerHTML`/`dangerouslySetInnerHTML`)", re.compile(r"(dangerouslySetInnerHTML|\.innerHTML\s*=)"), None),
    ("P1", "tls_disabled", "TLS certificate verification disabled (`verify=False`)", re.compile(r"verify\s*=\s*False"), None),
    ("P2", "cors_wildcard", "Wildcard CORS origin (`*`)", re.compile(r"(Access-Control-Allow-Origin['\"]?\s*[:=]\s*['\"]\*['\"]|allow_origins\s*=\s*\[\s*['\"]\*['\"]\s*\])"), None),
    ("P2", "sql_interp", "Possible string-interpolated SQL query", re.compile(r"\b(?:SELECT\b.{1,50}\bFROM|INSERT\b.{1,30}\bINTO|UPDATE\b.{1,30}\bSET|DELETE\b.{1,30}\bFROM)\b.{0,40}(?:f['\"]|\{\w+\}|%\s|\+\s*\w+)", re.I), None),
]


def scan_codebase_repo(
    repo_dir: str | Path,
    evidence_dir: str | Path,
    max_files: int = 1000,
) -> Dict[str, Any]:
    """Scan a local repository and emit `repo_scan_findings.json` & `.md`."""
    root = Path(repo_dir).resolve()
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Repository directory not found: {root}")

    ev_dir = Path(evidence_dir)
    ev_dir.mkdir(parents=True, exist_ok=True)

    files_scanned = 0
    hits: List[Dict[str, Any]] = []
    test_files: List[str] = []
    ci_files: List[str] = []
    signal_flags = {
        "has_tests": False,
        "has_ci": False,
        "has_health_endpoint": False,
        "has_idempotency_key": False,
        "has_rate_limit": False,
        "has_request_id": False,
        "has_llm_calls": False,
        "has_timeout_config": False,
    }

    for path in sorted(root.rglob("*")):
        if files_scanned >= max_files:
            break
        if any(part in IGNORE_DIRS for part in path.relative_to(root).parts):
            continue
        if not path.is_file():
            continue
        rel = str(path.relative_to(root))
        if ".github/workflows" in rel or rel.endswith((".gitlab-ci.yml", "Jenkinsfile")):
            ci_files.append(rel)
            signal_flags["has_ci"] = True
        if re.search(r"(^|/)(test_|tests/|\.spec\.|_test\.)", rel.lower()):
            test_files.append(rel)
            signal_flags["has_tests"] = True
        if path.suffix.lower() not in SCAN_EXTS or path.stat().st_size > MAX_FILE_BYTES:
            continue

        # Skip scanning our own collector pattern file to avoid self-matching noise
        if rel.endswith("collectors/repo_scanner.py"):
            continue
        files_scanned += 1
        text = path.read_text(encoding="utf-8", errors="replace")
        tl = text.lower()
        if "/health" in tl or "healthz" in tl or "readiness" in tl:
            signal_flags["has_health_endpoint"] = True
        if "idempotency-key" in tl or "idempotency_key" in tl:
            signal_flags["has_idempotency_key"] = True
        if "rate_limit" in tl or "ratelimit" in tl or "429" in tl:
            signal_flags["has_rate_limit"] = True
        if "x-request-id" in tl or "request_id" in tl or "correlation_id" in tl:
            signal_flags["has_request_id"] = True
        if any(k in tl for k in ("openai", "anthropic", "google.genai", "generativelanguage", "chat/completions")):
            signal_flags["has_llm_calls"] = True
        if "timeout=" in tl or "timeout:" in tl:
            signal_flags["has_timeout_config"] = True

        # Skip test files for risk pattern alerts to minimize fixture noise
        is_test = rel in test_files
        if is_test:
            continue
        suffix = path.suffix.lower()
        for lineno, line in enumerate(text.splitlines(), 1):
            if len(hits) >= 200:
                break
            for sev, kind, label, pattern, exts in _RISK_PATTERNS:
                if exts is not None and suffix not in exts:
                    continue
                m = pattern.search(line)
                if m:
                    # Skip backtick-quoted documentation/rule labels (e.g. "uses `shell=True`")
                    if kind in {"command_injection", "tls_disabled", "xss_sink", "code_execution"}:
                        if re.search(rf"`[^`]*{re.escape(m.group(0))}[^`]*`", line):
                            continue
                    # Redact matched secret values in evidence output!
                    preview = line.strip()[:120]
                    if kind == "secret_exposure":
                        preview = pattern.sub("<REDACTED_SECRET>", preview)
                    hits.append(
                        {
                            "severity": sev,
                            "kind": kind,
                            "label": label,
                            "file": rel,
                            "line": lineno,
                            "snippet": preview,
                        }
                    )

    summary = {
        "repo_dir": str(root),
        "files_scanned": files_scanned,
        "test_files_count": len(test_files),
        "ci_files_count": len(ci_files),
        "risk_hits_count": len(hits),
        "signals": signal_flags,
        "hits": hits,
    }
    write_json_file(ev_dir / "repo_scan_findings.json", summary)

    md_lines = [
        f"# Codebase Static Evidence Scan: `{root.name}`",
        "",
        f"- **Files scanned:** {files_scanned}",
        f"- **Test files detected:** {len(test_files)} | **CI workflows:** {len(ci_files)}",
        f"- **Potential risk hits:** {len(hits)}",
        "",
        "## Readiness Signals",
        "",
    ]
    for k, v in signal_flags.items():
        md_lines.append(f"- `{k}`: **{v}**")
    md_lines.extend(["", "## Top Risk Hits (Secrets Redacted)", ""])
    if hits:
        for h in hits[:40]:
            md_lines.append(f"- **`{h['severity']}`** `{h['file']}:{h['line']}` — {h['label']}: `{h['snippet']}`")
    else:
        md_lines.append("- No static risk pattern hits detected.")
    write_text_file(ev_dir / "repo_scan_report.md", "\n".join(md_lines) + "\n")
    return summary

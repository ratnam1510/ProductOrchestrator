# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Common filesystem, logging, and dossier-parsing helpers (pure stdlib)."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def timestamp_slug() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def slugify(text: str, max_len: int = 48) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return s[:max_len].strip("_") or "item"


def load_text_file(path: str | Path, default: str = "") -> str:
    p = Path(path)
    if not p.exists() or not p.is_file():
        return default
    return p.read_text(encoding="utf-8", errors="replace")


def load_json_file(path: str | Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists() or not p.is_file():
        return {} if default is None else default
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json_file(path: str | Path, data: Any) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, p)
    return p


def write_text_file(path: str | Path, content: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, p)
    return p


def load_dossier(dossier_dir: str | Path) -> Dict[str, Any]:
    """Load all raw product dossier files and evidence inventory.

    Expected canonical filenames (all optional except at least one core doc):
      - product_brief.md
      - spec_and_flows.md
      - engineering_context.md
      - release_guidelines.md
      - evidence/*
    Any extra `.md`, `.txt`, or `.json` files in the root are also ingested.
    """
    root = Path(dossier_dir)
    if not root.exists():
        raise FileNotFoundError(f"Dossier directory does not exist: {root}")

    canonical = {
        "product_brief": "product_brief.md",
        "spec_and_flows": "spec_and_flows.md",
        "engineering_context": "engineering_context.md",
        "release_guidelines": "release_guidelines.md",
    }
    docs: Dict[str, str] = {}
    doc_paths: Dict[str, str] = {}
    for key, fname in canonical.items():
        p = root / fname
        if p.exists():
            docs[key] = load_text_file(p)
            doc_paths[key] = fname
        else:
            docs[key] = ""

    # Ingest any extra top-level docs (excluding ground truth cheat sheet!)
    extras: Dict[str, str] = {}
    ignored_names = set(canonical.values()) | {
        "ground_truth_defects.json",
        "expected_findings.json",
    }
    for entry in sorted(root.iterdir()):
        if entry.is_file() and entry.name not in ignored_names:
            if entry.suffix.lower() in {".md", ".txt", ".json", ".yaml", ".yml"}:
                extras[entry.name] = load_text_file(entry)[:20000]

    # Evidence directory inventory
    evidence_dir = root / "evidence"
    evidence_files: List[Dict[str, Any]] = []
    evidence_texts: Dict[str, str] = {}
    collector_texts: Dict[str, str] = {}
    collector_artifacts: Dict[str, Any] = {
        "repo_scans": [],
        "http_probe": None,
        "browser_capture": None,
    }
    collector_meta_names = {
        "repo_scan_findings.json",
        "repo_scan_report.md",
        "http_probe_results.json",
        "http_probe_report.md",
        "browser_capture.json",
    }
    if evidence_dir.exists() and evidence_dir.is_dir():
        for entry in sorted(evidence_dir.rglob("*")):
            if not entry.is_file():
                continue
            rel = str(entry.relative_to(root))
            ext = entry.suffix.lower()
            kind = (
                "image"
                if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif"}
                else "har_trace"
                if ext in {".har", ".trace"}
                else "structured"
                if ext in {".json", ".csv", ".yaml", ".yml"}
                else "text"
            )
            info: Dict[str, Any] = {
                "path": rel,
                "name": entry.name,
                "kind": kind,
                "size_bytes": entry.stat().st_size,
            }
            evidence_files.append(info)
            if entry.name == "repo_scan_findings.json":
                parsed = load_json_file(entry, default=None)
                if isinstance(parsed, dict):
                    collector_artifacts["repo_scans"].append({"source_ref": rel, "data": parsed})
                if entry.stat().st_size <= 200_000:
                    collector_texts[rel] = load_text_file(entry)[:20000]
                continue
            if entry.name == "http_probe_results.json":
                parsed = load_json_file(entry, default=None)
                if isinstance(parsed, dict):
                    collector_artifacts["http_probe"] = {"source_ref": rel, "data": parsed}
                if entry.stat().st_size <= 200_000:
                    collector_texts[rel] = load_text_file(entry)[:20000]
                continue
            if entry.name == "browser_capture.json":
                parsed = load_json_file(entry, default=None)
                if isinstance(parsed, dict):
                    collector_artifacts["browser_capture"] = {"source_ref": rel, "data": parsed}
                if entry.stat().st_size <= 200_000:
                    collector_texts[rel] = load_text_file(entry)[:20000]
                continue
            if entry.name in collector_meta_names:
                if entry.stat().st_size <= 200_000:
                    collector_texts[rel] = load_text_file(entry)[:20000]
                continue
            if kind in {"text", "structured"} and entry.stat().st_size <= 200_000:
                evidence_texts[rel] = load_text_file(entry)[:20000]

    # Detect product title from first H1 in product_brief or directory name
    product_name = root.name.replace("_", " ").replace("-", " ").title()
    brief = docs.get("product_brief", "")
    for line in brief.splitlines():
        m = re.match(r"^#\s+(.+?)\s*$", line)
        if m:
            raw_title = m.group(1).strip()
            raw_title = re.sub(r"^Product Brief:\s*", "", raw_title, flags=re.I)
            raw_title = re.sub(r"^PRD:\s*", "", raw_title, flags=re.I)
            if raw_title:
                product_name = raw_title
            break

    return {
        "root": str(root.resolve()),
        "product_name": product_name,
        "docs": docs,
        "doc_paths": doc_paths,
        "extras": extras,
        "evidence_files": evidence_files,
        "evidence_texts": evidence_texts,
        "collector_texts": collector_texts,
        "collector_artifacts": collector_artifacts,
        "all_source_refs": sorted(
            list(doc_paths.values())
            + list(extras.keys())
            + [e["path"] for e in evidence_files]
        ),
    }


def combined_dossier_text(
    dossier: Dict[str, Any],
    max_chars: int = 80_000,
    include_collector_reports: bool = True,
) -> str:
    """Serialize loaded dossier into a single labeled context string."""
    parts: List[str] = []
    for key, fname in (
        ("product_brief", "product_brief.md"),
        ("spec_and_flows", "spec_and_flows.md"),
        ("engineering_context", "engineering_context.md"),
        ("release_guidelines", "release_guidelines.md"),
    ):
        text = dossier.get("docs", {}).get(key, "")
        if text.strip():
            parts.append(f"=== FILE: {fname} ===\n{text.strip()}")
    for fname, text in dossier.get("extras", {}).items():
        if text.strip():
            parts.append(f"=== FILE: {fname} ===\n{text.strip()}")
    for rel, text in dossier.get("evidence_texts", {}).items():
        if text.strip():
            parts.append(f"=== EVIDENCE: {rel} ===\n{text.strip()}")
    if include_collector_reports:
        for rel, text in dossier.get("collector_texts", {}).items():
            if text.strip():
                parts.append(f"=== COLLECTOR EVIDENCE: {rel} ===\n{text.strip()}")
    image_refs = [
        e["path"] for e in dossier.get("evidence_files", []) if e["kind"] == "image"
    ]
    if image_refs:
        parts.append(
            "=== VISUAL EVIDENCE INVENTORY ===\n"
            + "\n".join(f"- {p}" for p in image_refs)
        )
    joined = "\n\n".join(parts)
    if len(joined) > max_chars:
        return joined[:max_chars] + "\n\n[...truncated for context budget...]"
    return joined


def extract_markdown_headings(text: str) -> List[str]:
    headings: List[str] = []
    for line in text.splitlines():
        m = re.match(r"^(#{1,4})\s+(.+?)\s*$", line)
        if m:
            headings.append(m.group(2).strip())
    return headings


def create_log_folder(base_output: str | Path, prefix: str = "run") -> Path:
    folder = Path(base_output) / f"{prefix}_{timestamp_slug()}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder

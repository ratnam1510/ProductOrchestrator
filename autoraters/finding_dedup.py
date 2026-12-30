# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Cross-perspective deduplication, root-cause clustering & tension detection."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set, Tuple

from schemas.contracts import SEVERITIES

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "when", "are",
    "not", "but", "can", "all", "any", "has", "have", "was", "were", "will",
    "their", "there", "must", "should", "without", "over", "under", "across",
    "using", "user", "users", "product", "system", "missing", "lack", "no",
    "unverified", "unspecified", "documented", "undocumented", "path", "flow",
    "cannot", "fails", "risk", "issue", "check", "verify", "needs", "only",
    "detected", "scanned", "repository", "repo", "pattern", "hits", "hit",
    "live", "static", "service", "codebase", "file", "files",
}

_META_TAGS = {"source:collector", "repo-scan", "http-probe", "browser", "verification"}


_SYNONYMS: Dict[str, str] = {
    "tsc": "typescript",
    "skip": "disable",
    "omit": "disable",
    "absent": "missing",
    "a11y": "accessibility",
    "authz": "authorization",
    "authn": "authentication",
    "vocab": "jargon",
    "vocabulary": "jargon",
    "terminology": "jargon",
    "wording": "jargon",
    "tracing": "requestid",
    "correlation": "requestid",
    "chat": "ai",
    "llm": "ai",
    "outlines": "focus",
    "outline": "focus",
    "ring": "focus",
    "rings": "focus",
    "hang": "wait",
    "latency": "wait",
    "unbounded": "unlimited",
}


def _stem(word: str) -> str:
    """Lightweight deterministic suffix stemmer (zero external dependencies)."""
    for suffix in ("ization", "ation", "ition", "ment", "ness", "able", "ible", "ing", "ies", "ion", "ers", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            word = word[: -len(suffix)]
            break
    return _SYNONYMS.get(word, word)


def _tokens(text: str) -> Set[str]:
    norm = text.lower()
    norm = re.sub(r"x[-_\s]?request[-_\s]?id", "requestid", norm)
    norm = re.sub(r"request[-_\s]?id", "requestid", norm)
    norm = re.sub(r"focus[-_\s]?(?:outline|ring)s?", "focus", norm)
    norm = re.sub(r"type\s?check(?:ing|s)?", "typescript", norm)
    words = re.findall(r"[a-z0-9]{3,}", norm)
    return {_stem(w) for w in words if w not in STOPWORDS}


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _overlap_coeff(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def deduplicate_and_cluster(
    findings: List[Dict[str, Any]],
    similarity_threshold: float = 0.36,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Cluster duplicate/paraphrased findings across POVs while preserving corroboration.

    Uses stemmed token Jaccard + overlap coefficient + shared standard/flow/requirement/
    evidence boosts so paraphrased duplicates collapse cleanly across perspectives.
    """
    sev_rank = {s: i for i, s in enumerate(SEVERITIES)}
    ordered = sorted(
        (dict(f) for f in findings),
        key=lambda x: (
            sev_rank.get(x.get("severity", "P3"), 3),
            -len(x.get("evidence_refs", [])),
            x.get("id", ""),
        ),
    )

    canonical_list: List[Dict[str, Any]] = []
    canonical_tokens: List[Set[str]] = []
    clusters: Dict[str, List[str]] = {}

    for item in ordered:
        item.setdefault("duplicate_of", "")
        item.setdefault("corroborated_by", [])
        item_tok = _tokens(f"{item.get('title', '')} {item.get('category', '')}")
        item_stds = set(item.get("standard_refs", []))
        item_tags = set(item.get("tags", []))
        item_root_tags = {_stem(t.lower()) for t in item_tags if t not in _META_TAGS}
        item_flows = set(item.get("flow_ids", []))
        item_reqs = set(item.get("requirement_ids", []))
        item_evs = set(item.get("evidence_refs", []))

        best_idx = -1
        best_score = 0.0
        for idx, lead in enumerate(canonical_list):
            if lead.get("perspective") == item.get("perspective"):
                continue  # never collapse distinct items inside the same POV
            # Never collapse distinct perspectives' generic coverage-gap fallback items
            if item.get("category") == "Verification Coverage Gap" or lead.get("category") == "Verification Coverage Gap":
                continue
            if item.get("is_fallback") or lead.get("is_fallback"):
                continue
            lead_tags = set(lead.get("tags", []))
            if (
                "source:collector" in item_tags
                and "source:collector" in lead_tags
                and item.get("category") != lead.get("category")
            ):
                continue  # distinct collector defect classes (e.g., CI vs secret exposure)
            lead_tok = canonical_tokens[idx]
            jac = _jaccard(item_tok, lead_tok)
            ovl = _overlap_coeff(item_tok, lead_tok)
            sim = 0.65 * jac + 0.35 * ovl
            std_overlap = len(item_stds & set(lead.get("standard_refs", [])))
            lead_root_tags = {_stem(t.lower()) for t in lead_tags if t not in _META_TAGS}
            tag_overlap = len(item_root_tags & lead_root_tags)
            flow_overlap = bool(item_flows & set(lead.get("flow_ids", [])))
            req_overlap = bool(item_reqs & set(lead.get("requirement_ids", [])))
            ev_overlap = bool(item_evs & set(lead.get("evidence_refs", [])))
            boost = 0.0
            if sim >= 0.14:
                boost += min(0.16, 0.08 * std_overlap)
                boost += min(0.10, 0.05 * tag_overlap)
                boost += 0.05 if flow_overlap else 0.0
                boost += 0.05 if req_overlap else 0.0
                boost += 0.04 if ev_overlap else 0.0
            combined = sim + boost
            if combined >= similarity_threshold and combined > best_score:
                best_score = combined
                best_idx = idx

        if best_idx >= 0:
            lead = canonical_list[best_idx]
            item["duplicate_of"] = lead["id"]
            item["cluster_id"] = lead["cluster_id"]
            if item["perspective"] not in lead["corroborated_by"]:
                lead["corroborated_by"].append(item["perspective"])
            for ref in item.get("evidence_refs", []):
                if ref not in lead.setdefault("evidence_refs", []):
                    lead["evidence_refs"].append(ref)
            clusters[lead["cluster_id"]].append(item["id"])
        else:
            cid = f"CLU-{len(clusters) + 1:02d}"
            item["cluster_id"] = cid
            canonical_list.append(item)
            canonical_tokens.append(item_tok)
            clusters[cid] = [item["id"]]

    # Return canonical items first, followed by linked duplicates for full audit trail
    linked = [f for f in ordered if f.get("duplicate_of")]
    stats = {
        "raw_count": len(ordered),
        "canonical_count": len(canonical_list),
        "merged_duplicates": len(linked),
        "multi_pov_clusters": sum(1 for ids in clusters.values() if len(ids) > 1),
        "clusters": clusters,
    }
    return canonical_list + linked, stats


def detect_inter_perspective_tensions(
    findings: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Surface real product trade-offs where perspectives pull in opposite directions."""
    canonical = [f for f in findings if not f.get("duplicate_of")]
    joined_by_pov: Dict[str, str] = {}
    ids_by_pov: Dict[str, List[Dict[str, Any]]] = {}
    for f in canonical:
        p = f.get("perspective", "")
        joined_by_pov[p] = joined_by_pov.get(p, "") + " " + f"{f.get('title', '')} {f.get('description', '')} {f.get('recommendation', '')}".lower()
        ids_by_pov.setdefault(p, []).append(f)

    def _find_ids(povs: List[str], keywords: List[str]) -> List[str]:
        matched = []
        for p in povs:
            for f in ids_by_pov.get(p, []):
                blob = f"{f.get('title', '')} {f.get('description', '')} {f.get('recommendation', '')}".lower()
                if any(kw in blob for kw in keywords):
                    matched.append(f["id"])
        return matched[:4]

    tension_rules = [
        {
            "id": "TEN-01",
            "title": "Security Friction vs. Fast First-Run Activation",
            "pov_a": "security_privacy",
            "pov_b": "user",
            "kw_a": ["mfa", "sso", "auth", "permission", "confirm", "rbac", "rate limit", "prompt"],
            "kw_b": ["onboarding", "first-time", "friction", "signup", "activation", "simple", "quick"],
            "tradeoff": "Stronger auth/authorization and confirmation gates protect enterprise trust, while extra steps slow novice activation.",
            "resolution": "Use progressive security: frictionless sandbox/read-only trial with step-up auth/confirmation before destructive or external actions.",
        },
        {
            "id": "TEN-02",
            "title": "Power-User Density vs. Novice Comprehension",
            "pov_a": "user",
            "pov_b": "ux_design",
            "kw_a": ["power", "bulk", "shortcut", "filter", "keyboard", "batch"],
            "kw_b": ["novice", "clutter", "cognitive", "jargon", "hierarchy", "onboarding", "empty"],
            "tradeoff": "High-volume operators want dense controls and shortcuts immediately, while novices need progressive disclosure and clear defaults.",
            "resolution": "Default to a calm guided primary flow and layer command palette, keyboard shortcuts, and saved bulk views underneath.",
        },
        {
            "id": "TEN-03",
            "title": "AI Automation Speed vs. Human-in-the-Loop Reliability",
            "pov_a": "product_manager",
            "pov_b": "qa_sre",
            "kw_a": ["ai", "auto", "triage", "summary", "agent", "llm", "latency", "value"],
            "kw_b": ["human", "override", "hallucination", "fallback", "timeout", "eval", "confidence"],
            "tradeoff": "Aggressive automation drives headline value, while unverified AI actions amplify customer-trust and incident blast radius.",
            "resolution": "Gate irreversible actions behind confidence thresholds and explicit one-click human approval with deterministic fallbacks.",
        },
        {
            "id": "TEN-04",
            "title": "Strict Rate Limiting / Cost Caps vs. Surge Reliability",
            "pov_a": "security_privacy",
            "pov_b": "engineer",
            "kw_a": ["rate limit", "quota", "429", "cost", "throttle", "abuse"],
            "kw_b": ["retry", "outage", "surge", "incident", "backoff", "idempot", "sla"],
            "tradeoff": "Aggressive throttling prevents abuse and runaway LLM spend, but tight caps can drop legitimate traffic during real incident spikes.",
            "resolution": "Apply tenant-scoped burst allowances, priority lanes for critical endpoints, standard Retry-After headers, and graceful degradation.",
        },
        {
            "id": "TEN-05",
            "title": "Monetization / Paywall Transparency vs. Trial Conversion",
            "pov_a": "product_manager",
            "pov_b": "user",
            "kw_a": ["pricing", "tier", "quota", "upgrade", "paywall", "overage", "plan"],
            "kw_b": ["buyer", "trust", "cost", "surprise", "lock-in", "export", "budget"],
            "tradeoff": "Early gating captures expansion revenue, while opaque limits and missing exports trigger skeptical-buyer churn.",
            "resolution": "Publish clear usage meters, 80%/100% soft warnings, self-serve export, and predictable overage caps before launch.",
        },
    ]

    detected: List[Dict[str, Any]] = []
    for rule in tension_rules:
        ids_a = _find_ids([rule["pov_a"]], rule["kw_a"])
        ids_b = _find_ids([rule["pov_b"]], rule["kw_b"])
        if ids_a and ids_b:
            detected.append(
                {
                    "id": rule["id"],
                    "title": rule["title"],
                    "perspectives": [rule["pov_a"], rule["pov_b"]],
                    "linked_findings": sorted(set(ids_a + ids_b)),
                    "tradeoff": rule["tradeoff"],
                    "recommended_resolution": rule["resolution"],
                }
            )
    return detected

# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Evidence & citation F1 autorater (mirrors PaperOrchestra/autoraters/citation_f1.py)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set


def _kw_set(text: str) -> Set[str]:
    return {
        w
        for w in re.findall(r"[a-z0-9]{3,}", text.lower())
        if w not in {"the", "and", "for", "with", "that", "this", "from", "not", "are", "missing"}
    }


def evaluate_citation_integrity(
    findings: List[Dict[str, Any]],
    standards_map: Dict[str, Any],
    valid_source_refs: Set[str],
) -> Dict[str, Any]:
    """Audit whether every standard_ref and evidence_ref resolves cleanly."""
    total_std_refs = 0
    valid_std_refs = 0
    invalid_std_refs: List[str] = []
    total_ev_refs = 0
    valid_ev_refs = 0
    findings_with_evidence = 0

    for f in findings:
        if f.get("duplicate_of"):
            continue
        s_refs = f.get("standard_refs", [])
        e_refs = f.get("evidence_refs", [])
        if e_refs:
            findings_with_evidence += 1
        for s in s_refs:
            total_std_refs += 1
            if s in standards_map:
                valid_std_refs += 1
            else:
                invalid_std_refs.append(f"{f.get('id')}:{s}")
        for e in e_refs:
            total_ev_refs += 1
            norm = e.split("#")[0].split(":")[0].strip()
            if (
                not valid_source_refs
                or norm in valid_source_refs
                or any(r.endswith(norm) or norm in r for r in valid_source_refs)
            ):
                valid_ev_refs += 1

    active = [f for f in findings if not f.get("duplicate_of")]
    return {
        "canonical_findings": len(active),
        "evidence_ref_coverage": round(findings_with_evidence / max(1, len(active)), 3),
        "standard_citation_validity": round(valid_std_refs / max(1, total_std_refs), 3),
        "evidence_ref_validity": round(valid_ev_refs / max(1, total_ev_refs), 3),
        "invalid_standard_refs": invalid_std_refs,
    }


def evaluate_defect_f1(
    findings: List[Dict[str, Any]],
    ground_truth_defects: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute Recall / Precision / F1 against a seeded ground-truth defect list."""
    active = [f for f in findings if not f.get("duplicate_of")]
    if not ground_truth_defects:
        return {"recall": 0.0, "precision": 0.0, "f1": 0.0, "matched": [], "missed": []}

    matched_gt: List[Dict[str, Any]] = []
    missed_gt: List[Dict[str, Any]] = []
    matched_finding_ids: Set[str] = set()

    for gt in ground_truth_defects:
        gt_kws = [k.lower() for k in gt.get("match_keywords", [])]
        if not gt_kws:
            gt_kws = list(_kw_set(gt.get("title", "")))
        hit_ids = []
        for f in active:
            blob = f"{f.get('title', '')} {f.get('description', '')} {f.get('category', '')} {' '.join(f.get('tags', []))}".lower()
            hits = sum(1 for kw in gt_kws if kw in blob)
            if hits >= min(2, len(gt_kws)) or (len(gt_kws) == 1 and hits == 1):
                hit_ids.append(f["id"])
                matched_finding_ids.add(f["id"])
        if hit_ids:
            matched_gt.append({"gt_id": gt.get("id"), "title": gt.get("title"), "matched_by": hit_ids})
        else:
            missed_gt.append({"gt_id": gt.get("id"), "title": gt.get("title"), "severity": gt.get("severity")})

    recall = len(matched_gt) / len(ground_truth_defects)
    precision = len(matched_finding_ids) / max(1, len(active))
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    return {
        "ground_truth_total": len(ground_truth_defects),
        "matched_count": len(matched_gt),
        "missed_count": len(missed_gt),
        "recall": round(recall, 3),
        "precision": round(precision, 3),
        "f1": round(f1, 3),
        "matched": matched_gt,
        "missed": missed_gt,
    }

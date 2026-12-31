# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Step 5: Multi-format Report Compiler.

Outputs the complete submission-ready release package:
  - `final_release_report.md` (executive + deep multi-POV report + exit checklist + F1)
  - `final_release_report.html` (self-contained interactive dashboard w/ SVG charts,
    blockers, exit criteria, filterable backlog, benchmark F1, test matrix, tensions,
    traceability, standards links, and refinement history)
  - `findings.json` (canonical machine-readable defect ledger)
  - `test_matrix.csv` (importable executable test plan)
  - `remediation_plan.md` (sprint-ready P0->P3 fix sequencing & exit criteria)
  - `issues_export.json` (ready for Jira / Linear / GitHub Issues creation)
"""

from __future__ import annotations

import csv
import html
import io
from pathlib import Path
from typing import Any, Dict, List

from autoraters.finding_dedup import _jaccard, _tokens
from schemas.contracts import ALL_PERSPECTIVES, PERSPECTIVE_LABELS, SEVERITIES
from utils.common_utils import write_json_file, write_text_file


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fg(f: Dict[str, Any], key: str, default: Any = "") -> Any:
    val = f.get(key)
    return default if val is None else val


# Calibrated on live persona output: every pair at or above this was a true repeat.
OPEN_ITEM_MERGE_JACCARD = 0.35


def collect_open_items(report: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """Each role's extra issues and open questions, with repeats (incl. paraphrases) merged across roles."""
    out: Dict[str, List[Dict[str, Any]]] = {}
    for key in ("additional_issues", "open_questions"):
        entries: List[Dict[str, Any]] = []
        for pov in ALL_PERSPECTIVES:
            for item in (report.get("perspectives", {}).get(pov) or {}).get(key, []) or []:
                text = str(item).strip()
                toks = _tokens(text)
                if not text:
                    continue
                match = next((e for e in entries if e["text"].lower() == text.lower()
                              or _jaccard(e["_toks"], toks) >= OPEN_ITEM_MERGE_JACCARD), None)
                if match is None:
                    entries.append({"text": text, "raised_by": [pov], "_toks": toks})
                elif pov not in match["raised_by"]:
                    match["raised_by"].append(pov)
        out[key] = [{"text": e["text"], "raised_by": e["raised_by"]}
                    for e in sorted(entries, key=lambda e: -len(e["raised_by"]))]
    return out


def _open_items_markdown(items: Dict[str, List[Dict[str, Any]]]) -> List[str]:
    lines = ["## 5. Other Issues & Open Questions", ""]
    for key, title, empty in (
        ("additional_issues", "### Other issues raised (beyond each role's finding limit; not yet in the backlog)", "- None."),
        ("open_questions", "### Open questions (need stakeholder or live verification)", "- None."),
    ):
        lines.extend([title, ""])
        for e in items.get(key, []):
            who = ", ".join(PERSPECTIVE_LABELS.get(p, p) for p in e["raised_by"])
            lines.append(f"- {e['text']} *({who})*")
        if not items.get(key):
            lines.append(empty)
        lines.append("")
    return lines


def compile_markdown_report(report: Dict[str, Any], standards_map: Dict[str, Any]) -> str:
    meta = report.get("metadata", {})
    verdict = report.get("executive_verdict", {})
    dedup = report.get("dedup_stats", {})
    active = [f for f in report.get("canonical_findings", []) if not f.get("duplicate_of")]
    sev_c = verdict.get("severity_counts", {s: 0 for s in SEVERITIES})
    ver_c = verdict.get("verification_counts", {})

    lines: List[str] = [
        f"# {meta.get('product_name', 'Product')} — ProductOrchestra Release Readiness Report",
        "",
        f"> **Template Gate:** `{meta.get('template_id', 'ga_launch')}` | **Execution Mode:** `{meta.get('mode', '')}` | **Generated:** `{meta.get('generated_at', '')}`",
        "",
    ]
    lines.extend([
        "## 1. Executive Verdict",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| **Release Decision** | **`{verdict.get('decision', 'BLOCK')}`** |",
        f"| **Weighted Product Readiness** | **{verdict.get('product_readiness_score', 0)} / 10** |",
        f"| **Perspectives Evaluated** | {sum(1 for p in ALL_PERSPECTIVES if p in report.get('perspectives', {}))} / {len(ALL_PERSPECTIVES)} |",
        f"| **Canonical Findings** | {verdict.get('total_canonical_findings', len(active))} unique ({verdict.get('total_linked_duplicates', 0)} linked duplicates across {dedup.get('multi_pov_clusters', 0)} multi-POV clusters) |",
        f"| **Severity Breakdown** | P0: **{sev_c.get('P0', 0)}** · P1: **{sev_c.get('P1', 0)}** · P2: **{sev_c.get('P2', 0)}** · P3: **{sev_c.get('P3', 0)}** |",
        f"| **Evidence Tagging** | Verified Evidence: {ver_c.get('verified_evidence', 0)} · Dossier Gap: {ver_c.get('dossier_gap', 0)} · Needs Verification: {ver_c.get('hypothesis_needs_verification', 0)} |",
        "",
        str(verdict.get("rationale", "")),
        "",
        "### Perspective Readiness Scores",
        "",
        "| Perspective | Score | Verdict | P0 | P1 | P2 | P3 |",
        "|---|---:|---|---:|---:|---:|---:|",
    ])

    for pov in ALL_PERSPECTIVES:
        rep = report.get("perspectives", {}).get(pov)
        if not rep:
            continue
        p_findings = [f for f in rep.get("findings", []) if not f.get("duplicate_of")]
        p_counts = {s: sum(1 for f in p_findings if f.get("severity") == s) for s in SEVERITIES}
        arch_note = ""
        if pov == "user":
            archs = sorted({f.get("user_archetype") for f in rep.get("findings", []) if f.get("user_archetype")})
            arch_note = f" *({len(archs)}/5 archetypes)*"
        lines.append(
            f"| {PERSPECTIVE_LABELS[pov]}{arch_note} | **{float(rep.get('readiness_score', 0)):.1f} / 10** | `{rep.get('verdict', 'SHIP_WITH_CONDITIONS')}` | {p_counts['P0']} | {p_counts['P1']} | {p_counts['P2']} | {p_counts['P3']} |"
        )
    lines.append("")

    if verdict.get("blockers"):
        lines.extend(["### Release Blockers (P0)", ""])
        for b in verdict["blockers"]:
            lines.append(f"- **`{b.get('id')}`** ({PERSPECTIVE_LABELS.get(b.get('perspective', ''), b.get('perspective', ''))}): {b.get('title', '')}")
        lines.append("")

    if verdict.get("conditions_for_ship"):
        lines.extend(["### Conditions Before GA (P1)", ""])
        for c in verdict["conditions_for_ship"]:
            lines.append(f"- **`{c.get('id')}`** [{c.get('owner', '')}]: {c.get('title', '')}")
        lines.append("")

    exit_checks = report.get("exit_checklist", [])
    if exit_checks:
        lines.extend(["### Template Exit Criteria Checklist", "", "| Status | Criterion | Notes |", "|---|---|---|"])
        for chk in exit_checks:
            lines.append(f"| `{chk.get('status')}` | {chk.get('criterion')} | {chk.get('note', '')} |")
        lines.append("")

    if report.get("benchmark_defect_f1"):
        bm = report["benchmark_defect_f1"]
        lines.extend([
            "### Benchmark Defect Evaluation (vs. `ground_truth_defects.json`)",
            "",
            f"- **Recall:** {bm.get('recall')} ({bm.get('matched_count')}/{bm.get('ground_truth_total')}) · **Precision:** {bm.get('precision')} · **F1:** {bm.get('f1')}",
            "",
        ])

    lines.extend([
        "## 2. Visual Overview",
        "",
        "- Pipeline Diagram: `visuals/fig_pipeline_overview.svg`",
        "- Perspective Readiness Radar: `visuals/fig_readiness_radar.svg`",
        "- Perspective Readiness Scores: `visuals/fig_persona_scores.svg`",
        "- Findings Heatmap (POV x Severity): `visuals/fig_findings_heatmap.svg`",
        "- Severity Breakdown: `visuals/fig_severity_breakdown.svg`",
        "",
        "## 3. Canonical Prioritized Defect Backlog",
        "",
        "| ID | Sev | Perspective | Title | Status | Owner | Effort | Standards |",
        "|---|---|---|---|---|---|---|---|",
    ])
    for f in active:
        stds = ", ".join(f"`{s}`" for s in _fg(f, "standard_refs", [])) or "—"
        corrob_list = _fg(f, "corroborated_by", [])
        corrob = f" *(+{len(corrob_list)} POV)*" if corrob_list else ""
        lines.append(
            f"| `{_fg(f, 'id')}` | **`{_fg(f, 'severity', 'P2')}`** | {PERSPECTIVE_LABELS.get(_fg(f, 'perspective'), _fg(f, 'perspective'))} | {_fg(f, 'title')}{corrob} | `{_fg(f, 'verification_status', 'hypothesis_needs_verification')}` | {_fg(f, 'owner_role', '—') or '—'} | {_fg(f, 'effort', '—') or '—'} | {stds} |"
        )
    lines.append("")

    lines.extend(["## 4. Inter-Perspective Tensions & Trade-Offs", ""])
    tensions = report.get("tensions", [])
    if tensions:
        for t in tensions:
            povs = " vs. ".join(PERSPECTIVE_LABELS.get(p, p) for p in t.get("perspectives", []))
            lines.extend([
                f"### {t.get('id')}: {t.get('title')} ({povs})",
                f"- **Trade-Off:** {t.get('tradeoff')}",
                f"- **Linked Findings:** {', '.join(f'`{i}`' for i in t.get('linked_findings', []))}",
                f"- **Recommended Resolution:** {t.get('recommended_resolution')}",
                "",
            ])
    else:
        lines.extend(["No conflicting trade-offs detected.", ""])

    r_sum = report.get("refuter_summary") or {}
    k_list = report.get("refuter_kill_list") or []
    if r_sum.get("checked"):
        lines.extend([
            "### Adversarial Refuter Kill List",
            "",
            f"- **Checked:** {r_sum.get('checked', 0)} · **Killed:** {r_sum.get('killed', 0)} · **Downgraded:** {r_sum.get('downgraded', 0)} · **Kept:** {r_sum.get('kept', 0)}",
            "",
        ])
        for k in k_list:
            lines.append(f"- **KILLED `{k.get('id')}`** (`{k.get('severity')}`, {PERSPECTIVE_LABELS.get(k.get('perspective', ''), k.get('perspective', ''))}): {k.get('title')} — {k.get('reason')}")
        if not k_list:
            lines.append("- No findings disproved/killed in this pass.")
        lines.append("")

    lines.extend(_open_items_markdown(collect_open_items(report)))

    lines.extend(["## 6. Perspective-by-Perspective Deep Reviews", ""])
    for pov in ALL_PERSPECTIVES:
        rep = report.get("perspectives", {}).get(pov)
        if not rep:
            continue
        lines.extend([
            f"### {PERSPECTIVE_LABELS[pov]} — Score: {rep.get('readiness_score', 0)}/10 (`{rep.get('verdict', 'SHIP_WITH_CONDITIONS')}`)",
            "",
            str(rep.get("executive_summary", "")),
            "",
        ])
        for f in rep.get("findings", []):
            arch = f" · Archetype: `{f['user_archetype']}`" if f.get("user_archetype") else ""
            dupe_note = f" *(Merged into `{f['duplicate_of']}`)*" if f.get("duplicate_of") else ""
            lines.extend([
                f"#### `{_fg(f, 'id')}` [{_fg(f, 'severity', 'P2')}] {_fg(f, 'title')}{dupe_note}",
                f"- **Category:** {_fg(f, 'category', 'General')} · **Status:** `{_fg(f, 'verification_status', 'hypothesis_needs_verification')}` · **Confidence:** `{_fg(f, 'confidence', 'medium')}`{arch}",
                f"- **Observation:** {_fg(f, 'description')}",
                f"- **Impact:** {_fg(f, 'impact')}",
                f"- **Expected vs. Actual:** Expected — {_fg(f, 'expected')} | Actual — {_fg(f, 'actual')}",
                "- **Reproduction / Verification Steps:**",
            ])
            for idx, step in enumerate(_fg(f, "repro_steps", []), 1):
                lines.append(f"  {idx}. {step}")
            lines.extend([
                f"- **Recommendation:** {_fg(f, 'recommendation')} (Owner: `{_fg(f, 'owner_role', '—')}`, Effort: `{_fg(f, 'effort', '—')}`)",
                f"- **Automation Hint:** {_fg(f, 'automation_hint', '—') or '—'}",
                f"- **Evidence Refs:** {', '.join(f'`{r}`' for r in _fg(f, 'evidence_refs', [])) or '—'} | **Standards:** {', '.join(f'`{r}`' for r in _fg(f, 'standard_refs', [])) or '—'}",
                "",
            ])

    lines.extend([
        "## 7. Requirements Traceability Matrix",
        "",
        "| Req ID | Priority | Requirement | Flows | Findings | Highest Sev | Gate Status |",
        "|---|---|---|---|---|---|---|",
    ])
    for row in report.get("traceability_matrix", []):
        lines.append(
            f"| `{row.get('requirement_id')}` | {row.get('priority')} | {row.get('title')} | {', '.join(row.get('flow_ids', [])) or '—'} | {', '.join(row.get('finding_ids', [])) or '—'} | `{row.get('highest_severity')}` | `{row.get('status')}` |"
        )
    lines.append("")

    lines.extend([
        "## 8. Verified Standards Referenced",
        "",
    ])
    used_stds = sorted({s for f in active for s in _fg(f, "standard_refs", [])})
    for sid in used_stds:
        info = standards_map.get(sid)
        if info:
            lines.append(f"- **`{sid}`** — {info['framework']}: [{info['title']}]({info['url']})")
    lines.append("")
    return "\n".join(lines)


def compile_remediation_plan(report: Dict[str, Any]) -> str:
    active = [f for f in report.get("canonical_findings", []) if not f.get("duplicate_of")]
    lines = [
        f"# {report.get('metadata', {}).get('product_name', 'Product')} — Prioritized Remediation Plan",
        "",
        f"**Current Gate Decision:** `{report.get('executive_verdict', {}).get('decision', 'BLOCK')}`",
        "",
    ]
    labels = {
        "P0": "Wave 0 — Immediate Release Blockers (Must Fix Before Any Launch)",
        "P1": "Wave 1 — Pre-GA / Within 14 Days (Owners & Workarounds Required)",
        "P2": "Wave 2 — Fast Follow (30-Day Hardening Sprint)",
        "P3": "Wave 3 — Polish & Continuous Improvement Backlog",
    }
    for sev in SEVERITIES:
        items = [f for f in active if _fg(f, "severity", "P2") == sev]
        lines.extend([f"## {labels[sev]} ({len(items)})", ""])
        if not items:
            lines.extend(["- None.", ""])
            continue
        for f in items:
            lines.extend([
                f"- [ ] **`{_fg(f, 'id')}`** ({_fg(f, 'owner_role', 'TBD') or 'TBD'}, Effort `{_fg(f, 'effort', 'M')}`): **{_fg(f, 'title')}**",
                f"  - Action: {_fg(f, 'recommendation')}",
                f"  - Exit Test: {_fg(f, 'automation_hint', 'Verify manually in staging.') or 'Verify manually in staging.'}",
            ])
        lines.append("")
    return "\n".join(lines)


def compile_test_matrix_csv(report: Dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["test_case_id", "perspective", "priority", "type", "flow_id", "title", "preconditions", "steps", "expected_result"]
    )
    for pov in ALL_PERSPECTIVES:
        rep = report.get("perspectives", {}).get(pov)
        if not rep:
            continue
        for tc in rep.get("test_cases", []):
            writer.writerow(
                [
                    tc.get("id", ""),
                    pov,
                    tc.get("priority", ""),
                    tc.get("type", ""),
                    tc.get("flow_id", ""),
                    tc.get("title", ""),
                    tc.get("preconditions", ""),
                    " | ".join(tc.get("steps", [])),
                    tc.get("expected_result", ""),
                ]
            )
    return buf.getvalue()


def compile_issues_export(report: Dict[str, Any]) -> List[Dict[str, Any]]:
    active = [f for f in report.get("canonical_findings", []) if not f.get("duplicate_of")]
    exported = []
    for f in active:
        sev = _fg(f, "severity", "P2")
        pov = _fg(f, "perspective", "engineer")
        vstat = _fg(f, "verification_status", "hypothesis_needs_verification")
        exported.append(
            {
                "external_key": _fg(f, "id"),
                "title": f"[{sev}] {_fg(f, 'title')}",
                "priority": sev,
                "labels": sorted(
                    {
                        f"pov:{pov}",
                        f"severity:{sev}",
                        f"status:{vstat}",
                        f"effort:{_fg(f, 'effort', 'M')}",
                    }
                    | {f"std:{s}" for s in _fg(f, "standard_refs", [])[:3]}
                ),
                "assignee_role": _fg(f, "owner_role", "PM") or "PM",
                "body_markdown": (
                    f"**Perspective:** {PERSPECTIVE_LABELS.get(pov, pov)}\n\n"
                    f"**Description:** {_fg(f, 'description')}\n\n"
                    f"**Impact:** {_fg(f, 'impact')}\n\n"
                    f"**Expected:** {_fg(f, 'expected')}\n\n"
                    f"**Actual:** {_fg(f, 'actual')}\n\n"
                    f"**Recommendation:** {_fg(f, 'recommendation')}\n\n"
                    f"**Automated Check:** {_fg(f, 'automation_hint')}\n\n"
                    f"**Evidence:** {', '.join(_fg(f, 'evidence_refs', []))}\n"
                ),
            }
        )
    return exported


def compile_html_report(
    report: Dict[str, Any],
    inline_svgs: Dict[str, str],
    standards_map: Dict[str, Any] | None = None,
) -> str:
    meta = report.get("metadata", {})
    verdict = report.get("executive_verdict", {})
    active = [f for f in report.get("canonical_findings", []) if not f.get("duplicate_of")]
    sev_c = verdict.get("severity_counts", {s: 0 for s in SEVERITIES})
    dec = verdict.get("decision", "BLOCK")
    dec_class = "badge-block" if dec == "BLOCK" else "badge-cond" if dec == "SHIP_WITH_CONDITIONS" else "badge-ship"
    standards_map = standards_map or {}

    blockers_html = ""
    if verdict.get("blockers") or verdict.get("conditions_for_ship"):
        b_items = "".join(
            f'<li><span class="sev sev-P0">P0</span> <code>{_esc(b.get("id"))}</code> '
            f'<b>{_esc(b.get("title"))}</b> <span class="muted">({_esc(PERSPECTIVE_LABELS.get(b.get("perspective", ""), b.get("perspective", "")))})</span></li>'
            for b in verdict.get("blockers", [])
        )
        c_items = "".join(
            f'<li><span class="sev sev-P1">P1</span> <code>{_esc(c.get("id"))}</code> '
            f'{_esc(c.get("title"))} <span class="muted">[{_esc(c.get("owner", "TBD"))}]</span></li>'
            for c in verdict.get("conditions_for_ship", [])
        )
        blockers_html = (
            '<section><h2>Release Blockers &amp; Ship Conditions</h2><div class="grid-2">'
            f'<div class="callout callout-red"><h3>Release Blockers ({len(verdict.get("blockers", []))})</h3><ul>{b_items or "<li class=muted>None.</li>"}</ul></div>'
            f'<div class="callout callout-amber"><h3>Conditions Before GA ({len(verdict.get("conditions_for_ship", []))})</h3><ul>{c_items or "<li class=muted>None.</li>"}</ul></div>'
            '</div></section>'
        )

    exit_checks = report.get("exit_checklist", [])
    exit_html = ""
    if exit_checks:
        rows = "".join(
            f'<tr><td><span class="chk chk-{_esc(c.get("status", "NEEDS_VERIFICATION"))}">{_esc(c.get("status"))}</span></td>'
            f'<td>{_esc(c.get("criterion"))}</td><td class="muted">{_esc(c.get("note", ""))}</td></tr>'
            for c in exit_checks
        )
        exit_html = (
            '<section><h2>Template Exit Criteria Checklist</h2>'
            f'<table><thead><tr><th>Status</th><th>Criterion</th><th>Notes</th></tr></thead><tbody>{rows}</tbody></table></section>'
        )

    bm = report.get("benchmark_defect_f1")
    bm_html = ""
    if isinstance(bm, dict) and bm.get("ground_truth_total"):
        bm_html = (
            '<section><h2>Benchmark Defect Evaluation (vs. Ground Truth)</h2>'
            '<div class="kpis">'
            f'<div class="kpi"><div class="lbl">Recall</div><div class="val">{bm.get("recall", 0):.1%}</div></div>'
            f'<div class="kpi"><div class="lbl">Precision</div><div class="val">{bm.get("precision", 0):.1%}</div></div>'
            f'<div class="kpi"><div class="lbl">F1 Score</div><div class="val">{bm.get("f1", 0):.3f}</div></div>'
            f'<div class="kpi"><div class="lbl">Matched / Total</div><div class="val">{bm.get("matched_count", 0)} / {bm.get("ground_truth_total", 0)}</div></div>'
            '</div>'
            '<p class="muted">Scored against the dossier ground_truth_defects.json.</p></section>'
        )

    finding_cards = []
    for f in active:
        stds_html = []
        for s in _fg(f, "standard_refs", []):
            url = standards_map.get(s, {}).get("url")
            if url:
                stds_html.append(f'<a class="chip" href="{_esc(url)}" target="_blank" rel="noopener">{_esc(s)}</a>')
            else:
                stds_html.append(f'<span class="chip">{_esc(s)}</span>')
        evs = ", ".join(_esc(r) for r in _fg(f, "evidence_refs", []))
        steps_html = "".join(f"<li>{_esc(s)}</li>" for s in _fg(f, "repro_steps", []))
        corrob_list = _fg(f, "corroborated_by", [])
        corrob = (
            f'<span class="chip chip-blue">+{len(corrob_list)} corroborated ({_esc(", ".join(corrob_list))})</span>'
            if corrob_list
            else ""
        )
        arch = f'<span class="chip">{_esc(f["user_archetype"])}</span>' if f.get("user_archetype") else ""
        sev = _fg(f, "severity", "P2")
        pov = _fg(f, "perspective", "engineer")
        vstat = _fg(f, "verification_status", "hypothesis_needs_verification")
        finding_cards.append(
            f'<article class="finding-card" data-pov="{_esc(pov)}" data-sev="{_esc(sev)}" data-status="{_esc(vstat)}">'
            f'<header><span class="sev sev-{_esc(sev)}">{_esc(sev)}</span>'
            f'<code>{_esc(_fg(f, "id"))}</code>'
            f'<strong>{_esc(_fg(f, "title"))}</strong>'
            f'<div class="chips"><span class="chip">{_esc(PERSPECTIVE_LABELS.get(pov, pov))}</span>'
            f'<span class="chip">{_esc(vstat)}</span>{arch}{corrob}</div></header>'
            f'<p>{_esc(_fg(f, "description"))}</p>'
            f'<div class="grid-2"><div><b>Impact</b><p>{_esc(_fg(f, "impact"))}</p></div>'
            f'<div><b>Recommendation</b><p>{_esc(_fg(f, "recommendation"))}</p></div></div>'
            f'<details><summary>Reproduction, Evidence &amp; Automation</summary>'
            f'<ol>{steps_html}</ol>'
            f'<p><b>Expected:</b> {_esc(_fg(f, "expected"))}<br><b>Actual:</b> {_esc(_fg(f, "actual"))}<br>'
            f'<b>Automation:</b> {_esc(_fg(f, "automation_hint", "—") or "—")}<br>'
            f'<b>Evidence:</b> {evs or "—"}<br><b>Owner / Effort:</b> {_esc(_fg(f, "owner_role") or "—")} / {_esc(_fg(f, "effort") or "—")}</p>'
            f'<div class="chips">{"".join(stds_html)}</div></details></article>'
        )

    tensions_html = "".join(
        f'<div class="tension-card"><h4>{_esc(t.get("id"))}: {_esc(t.get("title"))}</h4>'
        f'<p><b>Perspectives:</b> {_esc(" vs. ".join(PERSPECTIVE_LABELS.get(p, p) for p in t.get("perspectives", [])))}</p>'
        f'<p><b>Trade-off:</b> {_esc(t.get("tradeoff"))}</p>'
        f'<p><b>Resolution:</b> {_esc(t.get("recommended_resolution"))}</p>'
        f'<p class="muted">Linked: {_esc(", ".join(t.get("linked_findings", [])))}</p></div>'
        for t in report.get("tensions", [])
    ) or "<p class='muted'>No cross-perspective tensions flagged.</p>"

    r_sum = report.get("refuter_summary") or {}
    k_list = report.get("refuter_kill_list") or []
    refuter_html = ""
    open_items = collect_open_items(report)
    open_blocks = []
    for key, title in (("additional_issues", "Other issues raised (beyond each role&#x27;s finding limit)"),
                       ("open_questions", "Open questions (need stakeholder or live verification)")):
        rows = "".join(
            f'<li>{_esc(e["text"])} <span class="muted">({_esc(", ".join(PERSPECTIVE_LABELS.get(p, p) for p in e["raised_by"]))})</span></li>'
            for e in open_items[key]
        ) or '<li class="muted">None.</li>'
        open_blocks.append(f"<h3>{title} ({len(open_items[key])})</h3><ul>{rows}</ul>")
    open_items_html = "<section><h2>Other Issues &amp; Open Questions</h2>" + "".join(open_blocks) + "</section>"
    if r_sum.get("checked"):
        k_rows = "".join(
            f'<li><span class="sev sev-{_esc(k.get("severity", "P2"))}">{_esc(k.get("severity", "P2"))}</span> '
            f'<code>{_esc(k.get("id"))}</code> <b>{_esc(k.get("title"))}</b> '
            f'<span class="muted">({ _esc(PERSPECTIVE_LABELS.get(k.get("perspective", ""), k.get("perspective", ""))) })</span> — {_esc(k.get("reason"))}</li>'
            for k in k_list
        )
        refuter_html = (
            f'<section><h2>Adversarial Refuter Kill List ({len(k_list)} disproved / {r_sum.get("checked", 0)} checked)</h2>'
            f'<p class="muted">Killed: <b>{r_sum.get("killed", 0)}</b> · Downgraded: <b>{r_sum.get("downgraded", 0)}</b> · Kept: <b>{r_sum.get("kept", 0)}</b></p>'
            f'<details {"open" if k_list else ""}><summary style="cursor:pointer;font-weight:600;color:#2563eb;margin-bottom:.5rem">Show / hide disproved findings</summary>'
            f'<ul>{k_rows or "<li class=muted>No findings disproved/killed in this pass.</li>"}</ul></details></section>'
        )

    trace_rows = "".join(
        f'<tr><td><code>{_esc(r.get("requirement_id"))}</code></td><td>{_esc(r.get("priority"))}</td>'
        f'<td>{_esc(r.get("title"))}</td><td>{_esc(", ".join(r.get("flow_ids", [])) or "—")}</td>'
        f'<td>{_esc(", ".join(r.get("finding_ids", [])) or "—")}</td>'
        f'<td><span class="sev sev-{_esc(r.get("highest_severity"))}">{_esc(r.get("highest_severity"))}</span></td>'
        f'<td><code>{_esc(r.get("status"))}</code></td></tr>'
        for r in report.get("traceability_matrix", [])
    )

    tc_rows = []
    for pov in ALL_PERSPECTIVES:
        rep = report.get("perspectives", {}).get(pov)
        if not rep:
            continue
        for tc in rep.get("test_cases", []):
            tc_rows.append(
                f'<tr><td><code>{_esc(tc.get("id"))}</code></td>'
                f'<td><span class="sev sev-{_esc(tc.get("priority", "P2"))}">{_esc(tc.get("priority", "P2"))}</span></td>'
                f'<td>{_esc(PERSPECTIVE_LABELS.get(pov, pov))}</td>'
                f'<td>{_esc(tc.get("type", ""))}</td>'
                f'<td><code>{_esc(tc.get("flow_id", ""))}</code></td>'
                f'<td>{_esc(tc.get("title", ""))}</td></tr>'
            )

    pov_options = "".join(
        f'<option value="{p}">{_esc(PERSPECTIVE_LABELS[p])}</option>' for p in ALL_PERSPECTIVES
    )

    pov_cards = []
    for pov in ALL_PERSPECTIVES:
        rep = report.get("perspectives", {}).get(pov)
        if not rep:
            continue
        sc = max(0.0, min(10.0, float(rep.get("readiness_score", 0))))
        pv = rep.get("verdict", "SHIP_WITH_CONDITIONS")
        pv_cls = "badge-block" if pv == "BLOCK" else "badge-cond" if pv == "SHIP_WITH_CONDITIONS" else "badge-ship"
        bar_col = "#dc2626" if sc < 4.5 else "#d97706" if sc < 7.5 else "#16a34a"
        p_findings = rep.get("findings", [])
        p_counts = {s: sum(1 for f in p_findings if f.get("severity") == s) for s in SEVERITIES}
        arch_html = ""
        if pov == "user":
            archs = sorted({f.get("user_archetype") for f in p_findings if f.get("user_archetype")})
            arch_html = f'<div class="muted" style="margin-top:.3rem">{len(archs)}/5 archetypes covered</div>'
        pov_cards.append(
            f'<div class="pov-card">'
            f'<div class="pov-top"><span class="pov-name">{_esc(PERSPECTIVE_LABELS[pov])}</span>'
            f'<span class="pov-score" style="color:{bar_col}">{sc:.1f}<span class="muted">/10</span></span></div>'
            f'<div class="bar-bg"><div class="bar-fill" style="width:{sc*10:.1f}%;background:{bar_col}"></div></div>'
            f'<div class="pov-meta"><span class="badge-sm {pv_cls}">{_esc(pv)}</span>'
            f'<span class="muted">P0:{p_counts["P0"]} · P1:{p_counts["P1"]} · P2:{p_counts["P2"]} · P3:{p_counts["P3"]}</span></div>'
            f'{arch_html}</div>'
        )
    pov_grid_html = "".join(pov_cards)

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{_esc(meta.get('product_name', 'Product'))} — ProductOrchestra Release Report</title>
<style>
  :root {{ --bg:#f1f5f9; --card:#ffffff; --ink:#0f172a; --muted:#475569; --line:#e2e8f0; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,sans-serif; background:var(--bg); color:var(--ink); line-height:1.5; }}
  .hero {{ background:linear-gradient(135deg,#0f172a 0%,#1e3a8a 100%); color:#fff; padding:2.2rem 2rem; }}
  .hero-inner, main {{ max-width:1200px; margin:0 auto; }}
  main {{ padding:1.5rem 2rem 3rem; }}
  .hero h1 {{ margin:0 0 .4rem; font-size:1.85rem; }}
  .hero p {{ margin:0; color:#cbd5e1; font-size:.95rem; }}
  .badge {{ display:inline-block; padding:.35rem .85rem; border-radius:999px; font-weight:800; font-size:.85rem; letter-spacing:.04em; margin-top:.9rem; }}
  .badge-block {{ background:#dc2626; color:#fff; }}
  .badge-cond {{ background:#d97706; color:#fff; }}
  .badge-ship {{ background:#16a34a; color:#fff; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(175px,1fr)); gap:1rem; margin:1.25rem 0; }}
  .kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:1rem; }}
  .kpi .lbl {{ font-size:.78rem; text-transform:uppercase; color:var(--muted); font-weight:700; letter-spacing:.04em; }}
  .kpi .val {{ font-size:1.65rem; font-weight:800; margin-top:.2rem; }}
  section {{ margin-top:2rem; }}
  h2 {{ font-size:1.25rem; border-bottom:2px solid var(--line); padding-bottom:.45rem; margin-bottom:1rem; }}
  .grid-2 {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:1rem; }}
  .callout {{ background:var(--card); border:1px solid var(--line); border-left:4px solid #64748b; border-radius:10px; padding:.9rem 1.1rem; }}
  .callout h3 {{ margin:0 0 .5rem; font-size:1rem; }}
  .callout ul {{ margin:0; padding-left:1.1rem; font-size:.9rem; }}
  .callout li {{ margin-bottom:.35rem; }}
  .callout-red {{ border-left-color:#dc2626; }}
  .callout-amber {{ border-left-color:#d97706; }}
  .chart-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(360px,1fr)); gap:1rem; }}
  .chart-box {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:.75rem; overflow-x:auto; }}
  .chart-box svg {{ width:100%; height:auto; display:block; }}
  .filters {{ display:flex; flex-wrap:wrap; gap:.6rem; margin-bottom:1rem; }}
  .filters select, .filters input {{ padding:.45rem .65rem; border:1px solid #cbd5e1; border-radius:8px; background:#fff; font-size:.9rem; }}
  .finding-card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:1rem 1.15rem; margin-bottom:.85rem; }}
  .finding-card header {{ display:flex; flex-wrap:wrap; align-items:center; gap:.5rem; margin-bottom:.45rem; }}
  .finding-card details {{ margin-top:.55rem; font-size:.88rem; color:#334155; }}
  .finding-card summary {{ cursor:pointer; font-weight:600; color:var(--accent); }}
  .sev {{ display:inline-block; padding:.15rem .5rem; border-radius:6px; font-weight:800; font-size:.75rem; color:#fff; background:#64748b; }}
  .sev-P0 {{ background:#dc2626; }} .sev-P1 {{ background:#ea580c; }} .sev-P2 {{ background:#d97706; }} .sev-P3 {{ background:#0284c7; }}
  .chk {{ display:inline-block; padding:.15rem .5rem; border-radius:6px; font-weight:700; font-size:.74rem; }}
  .chk-PASS {{ background:#dcfce7; color:#166534; }}
  .chk-FAIL {{ background:#fee2e2; color:#991b1b; }}
  .chk-CONDITIONAL {{ background:#fef3c7; color:#92400e; }}
  .chk-NEEDS_VERIFICATION {{ background:#e2e8f0; color:#334155; }}
  .chips {{ display:flex; flex-wrap:wrap; gap:.35rem; margin-left:auto; }}
  .chip {{ font-size:.74rem; background:#f1f5f9; border:1px solid #cbd5e1; padding:.12rem .45rem; border-radius:999px; color:#334155; text-decoration:none; }}
  a.chip:hover {{ border-color:var(--accent); color:var(--accent); }}
  .chip-blue {{ background:#dbeafe; border-color:#93c5fd; color:#1e3a8a; }}
  .tension-card {{ background:#fffbeb; border:1px solid #fde68a; border-radius:12px; padding:1rem; margin-bottom:.8rem; }}
  .tension-card h4 {{ margin:0 0 .35rem; }}
  table {{ width:100%; border-collapse:collapse; background:var(--card); border-radius:12px; overflow:hidden; border:1px solid var(--line); font-size:.88rem; }}
  th, td {{ padding:.6rem .75rem; text-align:left; border-bottom:1px solid var(--line); vertical-align:top; }}
  th {{ background:#f8fafc; font-weight:700; }}
  .muted {{ color:var(--muted); font-size:.86rem; }}
  .pov-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:.9rem; }}
  .pov-card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:.95rem 1.05rem; }}
  .pov-top {{ display:flex; justify-content:space-between; align-items:baseline; gap:.5rem; margin-bottom:.45rem; }}
  .pov-name {{ font-weight:700; font-size:.93rem; }}
  .pov-score {{ font-size:1.35rem; font-weight:800; white-space:nowrap; }}
  .bar-bg {{ height:8px; background:#e2e8f0; border-radius:999px; overflow:hidden; margin-bottom:.55rem; }}
  .bar-fill {{ height:100%; border-radius:999px; }}
  .pov-meta {{ display:flex; justify-content:space-between; align-items:center; gap:.4rem; flex-wrap:wrap; }}
  .badge-sm {{ display:inline-block; padding:.14rem .48rem; border-radius:999px; font-size:.7rem; font-weight:800; letter-spacing:.03em; }}
  code {{ background:#f1f5f9; padding:.1rem .3rem; border-radius:4px; font-size:.82rem; }}
  @media print {{ .filters {{ display:none; }} body {{ background:#fff; }} }}
</style>
</head>
<body>
<div class="hero"><div class="hero-inner">
  <h1>{_esc(meta.get('product_name', 'Product'))} — Release Readiness Report</h1>
  <p>ProductOrchestra Multi-Agent Evaluation · Gate: <b>{_esc(meta.get('template_id', 'ga_launch'))}</b> · Mode: <b>{_esc(meta.get('mode', ''))}</b> · {_esc(meta.get('generated_at', ''))}</p>
  <span class="badge {dec_class}">{_esc(dec)}</span>
</div></div>
<main>
  <div class="kpis">
    <div class="kpi"><div class="lbl">Product Readiness</div><div class="val">{verdict.get('product_readiness_score', 0)}/10</div></div>
    <div class="kpi"><div class="lbl">Perspectives</div><div class="val">{len(pov_cards)}/{len(ALL_PERSPECTIVES)}</div></div>
    <div class="kpi"><div class="lbl">P0 Blockers</div><div class="val" style="color:#dc2626">{sev_c.get('P0', 0)}</div></div>
    <div class="kpi"><div class="lbl">P1 Conditions</div><div class="val" style="color:#ea580c">{sev_c.get('P1', 0)}</div></div>
    <div class="kpi"><div class="lbl">Canonical Findings</div><div class="val">{verdict.get('total_canonical_findings', len(active))}</div></div>
    <div class="kpi"><div class="lbl">Tensions Found</div><div class="val">{len(report.get('tensions', []))}</div></div>
  </div>
  <p class="muted">{_esc(verdict.get('rationale', ''))}</p>

  <section><h2>Perspective Scorecards (0–10)</h2>
    <div class="pov-grid">{pov_grid_html}</div>
  </section>

  {blockers_html}
  {exit_html}
  {bm_html}

  <section><h2>Visual Dashboards</h2>
    <div class="chart-box" style="margin-bottom:1rem">{inline_svgs.get('fig_pipeline_overview.svg', '')}</div>
    <div class="chart-grid">
      <div class="chart-box">{inline_svgs.get('fig_readiness_radar.svg', '')}</div>
      <div class="chart-box">{inline_svgs.get('fig_persona_scores.svg', '')}</div>
      <div class="chart-box">{inline_svgs.get('fig_findings_heatmap.svg', '')}</div>
      <div class="chart-box">{inline_svgs.get('fig_severity_breakdown.svg', '')}</div>
    </div>
  </section>

  <section><h2>Canonical Findings Backlog (<span id="shown-count">{len(active)}</span>/{len(active)})</h2>
    <div class="filters">
      <select id="f-pov"><option value="">All Perspectives</option>{pov_options}</select>
      <select id="f-sev"><option value="">All Severities</option><option>P0</option><option>P1</option><option>P2</option><option>P3</option></select>
      <select id="f-status"><option value="">All Verification States</option><option value="verified_evidence">verified_evidence</option><option value="dossier_gap">dossier_gap</option><option value="hypothesis_needs_verification">hypothesis_needs_verification</option></select>
      <input id="f-q" type="search" placeholder="Search findings..."/>
    </div>
    <div id="findings-list">{"".join(finding_cards)}</div>
  </section>

  <section><h2>Inter-Perspective Tensions &amp; Trade-Offs</h2>{tensions_html}</section>
  {refuter_html}
  {open_items_html}

  <section><h2>Requirements Traceability Matrix</h2>
    <table><thead><tr><th>Req</th><th>Priority</th><th>Title</th><th>Flows</th><th>Findings</th><th>Highest Sev</th><th>Status</th></tr></thead>
    <tbody>{trace_rows}</tbody></table>
  </section>

  <section><h2>Executable Test Matrix ({len(tc_rows)} cases)</h2>
    <details><summary style="cursor:pointer;font-weight:600;color:#2563eb;margin-bottom:.75rem">Show / hide full executable test matrix (also exported as <code>test_matrix.csv</code>)</summary>
    <table><thead><tr><th>ID</th><th>Priority</th><th>Perspective</th><th>Type</th><th>Flow</th><th>Test Case</th></tr></thead>
    <tbody>{"".join(tc_rows)}</tbody></table></details>
  </section>
</main>
<script>
const applyFilters = () => {{
  const pov = document.getElementById('f-pov').value;
  const sev = document.getElementById('f-sev').value;
  const st = document.getElementById('f-status').value;
  const q = document.getElementById('f-q').value.trim().toLowerCase();
  let shown = 0;
  for (const el of document.querySelectorAll('.finding-card')) {{
    const ok = (!pov || el.dataset.pov === pov)
      && (!sev || el.dataset.sev === sev)
      && (!st || el.dataset.status === st)
      && (!q || el.innerText.toLowerCase().includes(q));
    el.style.display = ok ? '' : 'none';
    if (ok) shown++;
  }}
  document.getElementById('shown-count').textContent = shown;
}};
for (const id of ['f-pov','f-sev','f-status','f-q']) {{
  document.getElementById(id).addEventListener('input', applyFilters);
}}
</script>
</body></html>"""


def compile_all_outputs(
    report: Dict[str, Any],
    standards_map: Dict[str, Any],
    inline_svgs: Dict[str, str],
    output_dir: str | Path,
) -> Dict[str, str]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, str] = {}
    report["open_items"] = collect_open_items(report)
    paths["findings_json"] = str(write_json_file(out / "findings.json", report))
    paths["report_md"] = str(write_text_file(out / "final_release_report.md", compile_markdown_report(report, standards_map)))
    paths["report_html"] = str(write_text_file(out / "final_release_report.html", compile_html_report(report, inline_svgs, standards_map=standards_map)))
    paths["remediation_md"] = str(write_text_file(out / "remediation_plan.md", compile_remediation_plan(report)))
    paths["test_matrix_csv"] = str(write_text_file(out / "test_matrix.csv", compile_test_matrix_csv(report)))
    paths["issues_export_json"] = str(write_json_file(out / "issues_export.json", compile_issues_export(report)))
    return paths

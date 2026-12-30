# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Pure-Python SVG chart & diagram generator (zero external dependencies).

Produces crisp, accessible, vector visualizations analogous to PaperOrchestra's
`PlottingAgent` (PaperBanana) figures—ready to embed directly in HTML reports,
view standalone, or inspect in CI artifacts.
"""

from __future__ import annotations

import html
import math
from typing import Dict, List, Sequence, Tuple

from schemas.contracts import ALL_PERSPECTIVES, PERSPECTIVE_LABELS, SEVERITIES

SEVERITY_COLORS: Dict[str, str] = {
    "P0": "#dc2626",
    "P1": "#ea580c",
    "P2": "#d97706",
    "P3": "#0284c7",
}

POV_SHORT_LABELS: Dict[str, str] = {
    "product_manager": "PM",
    "user": "User",
    "ux_design": "UX",
    "engineer": "Eng",
    "qa_sre": "QA/SRE",
    "security_privacy": "Sec/Priv",
    "ops_growth": "Ops/Growth",
}


FONT_STACK = "-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"

def _esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def render_radar_svg(
    scores: Dict[str, float],
    max_val: float = 10.0,
    title: str = "Perspective Readiness Radar",
    width: int = 560,
    height: int = 410,
) -> str:
    cx, cy = width / 2, height / 2 + 12
    radius = min(width, height) * 0.33
    keys = [k for k in ALL_PERSPECTIVES if k in scores] or list(scores.keys())
    n = max(3, len(keys))

    def point(idx: int, val: float) -> Tuple[float, float]:
        angle = -math.pi / 2 + (2 * math.pi * idx / n)
        r = radius * (max(0.0, min(max_val, val)) / max_val)
        return cx + r * math.cos(angle), cy + r * math.sin(angle)

    rings = []
    for frac in (0.25, 0.5, 0.75, 1.0):
        pts = " ".join(
            f"{cx + radius * frac * math.cos(-math.pi/2 + 2*math.pi*i/n):.1f},"
            f"{cy + radius * frac * math.sin(-math.pi/2 + 2*math.pi*i/n):.1f}"
            for i in range(n)
        )
        rings.append(
            f'<polygon points="{pts}" fill="none" stroke="#cbd5e1" stroke-width="1" stroke-dasharray="3,3"/>'
        )
        val_lbl = f"{max_val * frac:.0f}"
        rings.append(
            f'<text x="{cx + 6:.1f}" y="{cy - radius * frac + 12:.1f}" font-size="9.5" fill="#64748b">{val_lbl}</text>'
        )

    spokes = []
    labels = []
    poly_pts = []
    dots = []
    for i, k in enumerate(keys):
        ox, oy = point(i, max_val)
        spokes.append(
            f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{ox:.1f}" y2="{oy:.1f}" stroke="#cbd5e1" stroke-width="1"/>'
        )
        lx, ly = point(i, max_val * 1.30)
        anchor = "middle"
        if lx < cx - 20:
            anchor = "end"
        elif lx > cx + 20:
            anchor = "start"
        if abs(lx - cx) <= 20 and ly < cy:
            ly -= 6
        short = POV_SHORT_LABELS.get(k, k)
        val = float(scores.get(k, 0))
        labels.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="11.5" font-weight="600" fill="#0f172a">{_esc(short)} ({val:.1f})</text>'
        )
        px, py = point(i, val)
        poly_pts.append(f"{px:.1f},{py:.1f}")
        dots.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="#2563eb" stroke="#ffffff" stroke-width="1.5"/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="{FONT_STACK}" role="img" aria-label="{_esc(title)}">'
        f'<rect width="{width}" height="{height}" rx="12" fill="#f8fafc" stroke="#e2e8f0"/>'
        f'<text x="{width/2:.1f}" y="28" text-anchor="middle" font-size="15" font-weight="700" fill="#0f172a">{_esc(title)}</text>'
        + "".join(rings)
        + "".join(spokes)
        + f'<polygon points="{" ".join(poly_pts)}" fill="rgba(37,99,235,0.20)" stroke="#2563eb" stroke-width="2.5"/>'
        + "".join(dots)
        + "".join(labels)
        + "</svg>"
    )


def render_heatmap_svg(
    findings: List[Dict],
    title: str = "Findings Heatmap (Perspective x Severity)",
    width: int = 580,
    height: int = 360,
) -> str:
    matrix: Dict[str, Dict[str, int]] = {
        p: {s: 0 for s in SEVERITIES} for p in ALL_PERSPECTIVES
    }
    for f in findings:
        if f.get("duplicate_of"):
            continue
        p = f.get("perspective", "")
        s = f.get("severity", "")
        if p in matrix and s in matrix[p]:
            matrix[p][s] += 1

    max_count = max(
        (c for row in matrix.values() for c in row.values()),
        default=1,
    ) or 1

    left = 140
    top = 74
    cell_w = 95
    cell_h = 34
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="{FONT_STACK}" role="img" aria-label="{_esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="#f8fafc" stroke="#e2e8f0"/>',
        f'<text x="{width/2:.1f}" y="28" text-anchor="middle" font-size="15" font-weight="700" fill="#0f172a">{_esc(title)}</text>',
    ]
    for c_idx, sev in enumerate(SEVERITIES):
        x = left + c_idx * cell_w + cell_w / 2
        parts.append(
            f'<text x="{x:.1f}" y="{top - 12}" text-anchor="middle" font-size="12" font-weight="700" fill="{SEVERITY_COLORS[sev]}">{sev}</text>'
        )

    for r_idx, pov in enumerate(ALL_PERSPECTIVES):
        y = top + r_idx * cell_h
        parts.append(
            f'<text x="{left - 10}" y="{y + cell_h/2 + 4:.1f}" text-anchor="end" font-size="12" font-weight="600" fill="#334155">{_esc(POV_SHORT_LABELS[pov])}</text>'
        )
        for c_idx, sev in enumerate(SEVERITIES):
            x = left + c_idx * cell_w
            cnt = matrix[pov][sev]
            intensity = cnt / max_count if cnt else 0.0
            fill = "#ffffff"
            text_color = "#94a3b8"
            if cnt > 0:
                alpha = round(0.18 + 0.72 * intensity, 2)
                base_hex = SEVERITY_COLORS[sev]
                r = int(base_hex[1:3], 16)
                g = int(base_hex[3:5], 16)
                b = int(base_hex[5:7], 16)
                fill = f"rgba({r},{g},{b},{alpha})"
                text_color = "#ffffff" if intensity > 0.55 else "#0f172a"
            parts.append(
                f'<rect x="{x+2}" y="{y+2}" width="{cell_w-4}" height="{cell_h-4}" rx="6" fill="{fill}" stroke="#e2e8f0"/>'
            )
            parts.append(
                f'<text x="{x + cell_w/2:.1f}" y="{y + cell_h/2 + 5:.1f}" text-anchor="middle" font-size="13" font-weight="700" fill="{text_color}">{cnt}</text>'
            )

    parts.append("</svg>")
    return "".join(parts)


def render_severity_bar_svg(
    findings: List[Dict],
    title: str = "Canonical Findings by Severity",
    width: int = 560,
    height: int = 230,
) -> str:
    counts = {s: 0 for s in SEVERITIES}
    for f in findings:
        if f.get("duplicate_of"):
            continue
        s = f.get("severity", "P2")
        if s in counts:
            counts[s] += 1
    max_c = max(counts.values(), default=1) or 1
    bar_x = 80
    bar_max_w = width - 160
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="{FONT_STACK}" role="img" aria-label="{_esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="#f8fafc" stroke="#e2e8f0"/>',
        f'<text x="{width/2:.1f}" y="28" text-anchor="middle" font-size="15" font-weight="700" fill="#0f172a">{_esc(title)}</text>',
    ]
    for i, sev in enumerate(SEVERITIES):
        y = 58 + i * 38
        w = (counts[sev] / max_c) * bar_max_w if counts[sev] else 4
        parts.append(
            f'<text x="{bar_x - 12}" y="{y + 18}" text-anchor="end" font-size="12" font-weight="700" fill="{SEVERITY_COLORS[sev]}">{sev}</text>'
        )
        parts.append(
            f'<rect x="{bar_x}" y="{y}" width="{w:.1f}" height="24" rx="5" fill="{SEVERITY_COLORS[sev]}"/>'
        )
        parts.append(
            f'<text x="{bar_x + w + 10:.1f}" y="{y + 17}" font-size="12" font-weight="700" fill="#0f172a">{counts[sev]}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def render_score_progression_svg(
    review_history: Sequence[Dict],
    title: str = "ReleaseBoardReview Score Progression",
    width: int = 560,
    height: int = 240,
) -> str:
    points = []
    for entry in review_history:
        label = entry.get("label", f"v{len(points)}")
        score = float(entry.get("overall", 0))
        outcome = entry.get("outcome", "BASELINE")
        points.append((label, score, outcome))
    if not points:
        points = [("v0", 0.0, "BASELINE")]

    left, right, top, bottom = 56, width - 36, 54, height - 44
    span_x = max(1, len(points) - 1)
    span_y = bottom - top

    def coord(idx: int, score: float) -> Tuple[float, float]:
        x = left + (idx / span_x) * (right - left) if len(points) > 1 else (left + right) / 2
        y = bottom - (max(0.0, min(10.0, score)) / 10.0) * span_y
        return x, y

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="{FONT_STACK}" role="img" aria-label="{_esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="#f8fafc" stroke="#e2e8f0"/>',
        f'<text x="{width/2:.1f}" y="28" text-anchor="middle" font-size="15" font-weight="700" fill="#0f172a">{_esc(title)}</text>',
    ]
    for g in (0, 2, 4, 6, 8, 10):
        _, gy = coord(0, g)
        parts.append(
            f'<line x1="{left}" y1="{gy:.1f}" x2="{right}" y2="{gy:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 10}" y="{gy + 4:.1f}" text-anchor="end" font-size="10" fill="#64748b">{g}</text>'
        )

    line_coords = []
    for i, (lbl, sc, outcome) in enumerate(points):
        x, y = coord(i, sc)
        if "REJECT" not in outcome:
            line_coords.append(f"{x:.1f},{y:.1f}")
        dot_color = (
            "#dc2626"
            if "REJECT" in outcome
            else "#16a34a"
            if "INCREASE" in outcome
            else "#2563eb"
        )
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="{dot_color}" stroke="#ffffff" stroke-width="1.5"/>')
        parts.append(
            f'<text x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle" font-size="11" font-weight="700" fill="#0f172a">{sc:.1f}</text>'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{bottom + 18}" text-anchor="middle" font-size="11" fill="#334155">{_esc(lbl)}</text>'
        )

    if len(line_coords) >= 2:
        parts.insert(
            3,
            f'<polyline points="{" ".join(line_coords)}" fill="none" stroke="#2563eb" stroke-width="2.5"/>',
        )
    parts.append("</svg>")
    return "".join(parts)


def render_persona_scores_bar_svg(
    scores: Dict[str, float],
    max_val: float = 10.0,
    title: str = "Perspective Readiness Scores (0–10)",
    width: int = 560,
    height: int = 330,
) -> str:
    keys = [k for k in ALL_PERSPECTIVES if k in scores] or list(scores.keys())
    left = 126
    right = width - 58
    bar_area = max(80, right - left)
    top = 56
    row_h = max(30, min(38, (height - top - 28) / max(1, len(keys))))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="{FONT_STACK}" role="img" aria-label="{_esc(title)}">',
        f'<rect width="{width}" height="{height}" rx="12" fill="#f8fafc" stroke="#e2e8f0"/>',
        f'<text x="{width/2:.1f}" y="28" text-anchor="middle" font-size="15" font-weight="700" fill="#0f172a">{_esc(title)}</text>',
    ]
    for tick in (0, 2.5, 5, 7.5, 10):
        tx = left + (tick / max_val) * bar_area
        parts.append(
            f'<line x1="{tx:.1f}" y1="{top - 6:.1f}" x2="{tx:.1f}" y2="{top + len(keys)*row_h - 6:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        t_lbl = f"{tick:g}"
        parts.append(
            f'<text x="{tx:.1f}" y="{top + len(keys)*row_h + 10:.1f}" text-anchor="middle" font-size="10" fill="#64748b">{t_lbl}</text>'
        )
    for i, k in enumerate(keys):
        val = max(0.0, min(max_val, float(scores.get(k, 0.0))))
        y = top + i * row_h
        bw = (val / max_val) * bar_area
        color = "#dc2626" if val < 4.5 else "#d97706" if val < 7.5 else "#16a34a"
        label = POV_SHORT_LABELS.get(k, k)
        parts.append(
            f'<text x="{left - 10}" y="{y + 15:.1f}" text-anchor="end" font-size="11.5" font-weight="600" fill="#0f172a">{_esc(label)}</text>'
        )
        parts.append(
            f'<rect x="{left}" y="{y + 2:.1f}" width="{bar_area}" height="18" rx="4" fill="#e2e8f0"/>'
        )
        parts.append(
            f'<rect x="{left}" y="{y + 2:.1f}" width="{bw:.1f}" height="18" rx="4" fill="{color}"/>'
        )
        parts.append(
            f'<text x="{right + 8}" y="{y + 15:.1f}" font-size="11.5" font-weight="700" fill="#0f172a">{val:.1f}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def render_pipeline_diagram_svg(
    title: str = "ProductOrchestra Multi-Agent Verification Pipeline",
    width: int = 860,
    height: int = 190,
) -> str:
    boxes = [
        ("Raw Dossier", "Brief, Specs,\nEng, Evidence", "#e2e8f0", "#0f172a"),
        ("Step 1", "TestPlanAgent\n(test_plan.json)", "#dbeafe", "#1e3a8a"),
        ("Step 2 (Parallel)", "StandardsAgent +\nVisualEvidence", "#e0e7ff", "#312e81"),
        ("Step 3 (Parallel)", "7 POV Agents +\n5 User Archetypes", "#fef3c7", "#78350f"),
        ("Step 4 (Loop)", "ReleaseBoard +\nRefinement Gate", "#fce7f3", "#831843"),
        ("Step 5", "Report Compiler\n(MD/HTML/CSV)", "#dcfce7", "#14532d"),
    ]
    bw = 120
    gap = 18
    total_w = len(boxes) * bw + (len(boxes) - 1) * gap
    start_x = (width - total_w) / 2
    y = 62
    bh = 82
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="{FONT_STACK}" role="img" aria-label="{_esc(title)}">',
        '<defs><marker id="arr" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#64748b"/></marker></defs>',
        f'<rect width="{width}" height="{height}" rx="12" fill="#f8fafc" stroke="#e2e8f0"/>',
        f'<text x="{width/2:.1f}" y="28" text-anchor="middle" font-size="15" font-weight="700" fill="#0f172a">{_esc(title)}</text>',
    ]
    for i, (top_lbl, sub, fill, fg) in enumerate(boxes):
        x = start_x + i * (bw + gap)
        parts.append(
            f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="10" fill="{fill}" stroke="#94a3b8" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{x + bw/2:.1f}" y="{y + 24}" text-anchor="middle" font-size="11" font-weight="700" fill="{fg}">{_esc(top_lbl)}</text>'
        )
        for j, line in enumerate(sub.split("\n")):
            parts.append(
                f'<text x="{x + bw/2:.1f}" y="{y + 46 + j*15}" text-anchor="middle" font-size="10.5" fill="{fg}">{_esc(line)}</text>'
            )
        if i < len(boxes) - 1:
            x1 = x + bw
            x2 = x + bw + gap - 2
            parts.append(
                f'<line x1="{x1}" y1="{y + bh/2}" x2="{x2}" y2="{y + bh/2}" stroke="#64748b" stroke-width="1.8" marker-end="url(#arr)"/>'
            )
    parts.append("</svg>")
    return "".join(parts)

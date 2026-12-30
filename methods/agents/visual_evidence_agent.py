# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Step 2b & Post-Step VisualEvidenceAgent (mirrors PaperOrchestra's PlottingAgent).

Generates clean vector SVG charts & diagrams plus a visual critique log
(checking non-empty SVG validity, ARIA labels, and count fidelity).
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional

from methods.prompts.visual_evidence_agent import VISUAL_CRITIC_PROMPT
from utils.common_utils import write_json_file, write_text_file
from utils.llm_backend_utils import call_llm
from utils.svg_charts import (
    render_heatmap_svg,
    render_persona_scores_bar_svg,
    render_pipeline_diagram_svg,
    render_radar_svg,
    render_score_progression_svg,
    render_severity_bar_svg,
)


def _audit_svg(
    svg_text: str,
    name: str,
    mode: str = "heuristic",
    model_name: Optional[str] = None,
    provider: Optional[str] = None,
    metrics_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    issues: List[str] = []
    if not svg_text.startswith("<svg") or not svg_text.endswith("</svg>"):
        issues.append("SVG root element malformed.")
    else:
        try:
            ET.fromstring(svg_text)
        except ET.ParseError as exc:
            issues.append(f"Invalid SVG XML: {exc}")
    if 'role="img"' not in svg_text or "aria-label=" not in svg_text:
        issues.append("Missing accessibility role/aria-label.")
    if len(svg_text) < 200:
        issues.append("SVG payload unexpectedly small.")

    llm_critic: Dict[str, Any] = {}
    if mode == "api" and not issues:
        try:
            prompt = (
                f"FIGURE: {name}\nMETRICS:\n{json.dumps(metrics_summary or {})}\n\n"
                f"SVG SOURCE:\n{svg_text[:12000]}"
            )
            res = call_llm(
                prompt=prompt,
                model_name=model_name,
                system_instruction=VISUAL_CRITIC_PROMPT,
                temperature=0.1,
                provider=provider,
                return_json=True,
            )
            llm_critic = res.get("parsed_response") or {}
            if llm_critic.get("status") == "REVISE":
                for iss in llm_critic.get("issues", []):
                    if isinstance(iss, str):
                        issues.append(f"[critic] {iss}")
        except Exception as exc:
            llm_critic = {"warning": f"Visual critic skipped: {exc}"}

    return {
        "figure": name,
        "status": "PASS" if not issues else "REVISE",
        "issues": issues,
        **({"llm_critic": llm_critic} if llm_critic else {}),
    }


class VisualEvidenceAgent:
    def __init__(
        self,
        output_dir: str | Path,
        mode: str = "api",
        model_name: Optional[str] = None,
        provider: Optional[str] = None,
    ):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.mode = mode
        self.model_name = model_name
        self.provider = provider

    def generate_planning_visuals(self, dossier: Dict[str, Any]) -> Dict[str, Any]:
        pipeline_svg = render_pipeline_diagram_svg()
        write_text_file(self.output_dir / "fig_pipeline_overview.svg", pipeline_svg)
        manifest = {
            "pipeline_diagram": "visuals/fig_pipeline_overview.svg",
            "dossier_visual_evidence": [
                e["path"] for e in dossier.get("evidence_files", []) if e["kind"] == "image"
            ],
            "critic_log": [_audit_svg(pipeline_svg, "fig_pipeline_overview.svg", mode=self.mode, model_name=self.model_name, provider=self.provider)],
        }
        write_json_file(self.output_dir / "visual_manifest_plan.json", manifest)
        return manifest

    def generate_report_visuals(
        self,
        perspective_scores: Dict[str, float],
        canonical_findings: List[Dict[str, Any]],
        review_history: List[Dict[str, Any]],
        dossier: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        svgs = {
            "fig_pipeline_overview.svg": render_pipeline_diagram_svg(),
            "fig_readiness_radar.svg": render_radar_svg(perspective_scores),
            "fig_persona_scores.svg": render_persona_scores_bar_svg(perspective_scores),
            "fig_findings_heatmap.svg": render_heatmap_svg(canonical_findings),
            "fig_severity_breakdown.svg": render_severity_bar_svg(canonical_findings),
            "fig_score_progression.svg": render_score_progression_svg(review_history),
        }
        active = [f for f in canonical_findings if not f.get("duplicate_of")]
        metrics = {
            "perspective_scores": perspective_scores,
            "canonical_count": len(active),
            "history_len": len(review_history),
        }
        critic_log = []
        for fname, content in svgs.items():
            write_text_file(self.output_dir / fname, content)
            critic_log.append(
                _audit_svg(
                    content,
                    fname,
                    mode=self.mode,
                    model_name=self.model_name,
                    provider=self.provider,
                    metrics_summary=metrics,
                )
            )

        manifest = {
            "figures": {k.replace(".svg", ""): f"visuals/{k}" for k in svgs},
            "inline_svgs": svgs,
            "dossier_images": [
                e["path"]
                for e in (dossier or {}).get("evidence_files", [])
                if e.get("kind") == "image"
            ],
            "critic_log": critic_log,
        }
        write_json_file(self.output_dir / "visual_manifest.json", manifest)
        return manifest

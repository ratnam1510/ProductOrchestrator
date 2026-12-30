# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Step 3: Parallel multi-perspective testing runner.

Dispatches all 7 stakeholder POV agents (including the 5-archetype User Cohort)
in parallel—analogous to PaperOrchestra's parallel drafting stage, with strict
persona isolation and schema validation on every returned report.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

from methods.prompts.perspective_agents import build_perspective_system_prompt
from schemas.contracts import (
    ALL_PERSPECTIVES,
    PERSPECTIVE_LABELS,
    normalize_finding,
    validate_perspective_report,
)
from utils.common_utils import (
    combined_dossier_text,
    load_json_file,
    write_json_file,
    write_text_file,
)
from utils.llm_backend_utils import call_llm
from utils.offline_engine import build_offline_perspective_report
from utils.standards_kb import get_standards_for_perspective


class PerspectiveTestingOrchestrator:
    def __init__(
        self,
        mode: str = "offline",
        model_name: str = "gemini-2.5-pro",
        provider: Optional[str] = None,
        max_workers: int = 4,
    ):
        self.mode = mode
        self.model_name = model_name
        self.provider = provider
        self.max_workers = max_workers

    def _build_user_prompt(
        self,
        perspective: str,
        dossier: Dict[str, Any],
        test_plan: Dict[str, Any],
        standards_map: Dict[str, Dict[str, Any]],
        template_guidelines: str,
    ) -> str:
        pov_standards = get_standards_for_perspective(standards_map, perspective)
        pov_plan = test_plan.get("perspective_plans", {}).get(perspective, {})
        return (
            f"ASSIGNED PERSPECTIVE: `{perspective}` ({PERSPECTIVE_LABELS[perspective]})\n\n"
            f"FOCUS PLAN:\n```json\n{json.dumps(pov_plan, indent=2)}\n```\n\n"
            f"CRITICAL JOURNEYS:\n```json\n{json.dumps(test_plan.get('journeys', []), indent=2)}\n```\n\n"
            f"REQUIREMENTS:\n```json\n{json.dumps(test_plan.get('requirements', []), indent=2)}\n```\n\n"
            f"VERIFIED STANDARDS SUBSET (cite ONLY these IDs):\n"
            f"```json\n{json.dumps(pov_standards, indent=2)}\n```\n\n"
            f"RELEASE GATE GUIDELINES:\n{template_guidelines}\n\n"
            f"PRODUCT DOSSIER & EVIDENCE:\n{combined_dossier_text(dossier)}"
        )

    def _run_one(
        self,
        perspective: str,
        dossier: Dict[str, Any],
        test_plan: Dict[str, Any],
        standards_map: Dict[str, Dict[str, Any]],
        template_guidelines: str,
        output_dir: Path,
        handoff_dir: Optional[Path] = None,
    ) -> Dict[str, Any]:
        dossier_images = [
            str(Path(dossier["root"]) / e["path"])
            for e in dossier.get("evidence_files", [])
            if e.get("kind") == "image"
        ]
        # In handoff mode, emit prompt packs and consume any completed JSON files
        if self.mode == "handoff" and handoff_dir is not None:
            sys_prompt = build_perspective_system_prompt(perspective)
            user_prompt = self._build_user_prompt(
                perspective, dossier, test_plan, standards_map, template_guidelines
            )
            write_text_file(
                handoff_dir / f"{perspective}_prompt.md",
                f"# SYSTEM\n\n{sys_prompt}\n\n# USER\n\n{user_prompt}\n",
            )
            expected_file = handoff_dir / f"{perspective}_response.json"
            if expected_file.exists():
                report = load_json_file(expected_file)
            else:
                report = build_offline_perspective_report(
                    perspective, dossier, test_plan, standards_map
                )
                report["_handoff_status"] = "pending_external_agent_response"
        elif self.mode == "api":
            sys_prompt = build_perspective_system_prompt(perspective)
            user_prompt = self._build_user_prompt(
                perspective, dossier, test_plan, standards_map, template_guidelines
            )
            res = call_llm(
                prompt=user_prompt,
                model_name=self.model_name,
                system_instruction=sys_prompt,
                temperature=0.25,
                provider=self.provider,
                return_json=True,
                image_paths=dossier_images or None,
            )
            report = res["parsed_response"]
        else:
            report = build_offline_perspective_report(
                perspective, dossier, test_plan, standards_map
            )

        # Defensively normalize report + every finding so partial LLM/handoff responses never crash
        if not isinstance(report, dict):
            report = {}
        report.setdefault("perspective", perspective)
        report.setdefault("role_title", PERSPECTIVE_LABELS[perspective])
        report.setdefault("executive_summary", f"{PERSPECTIVE_LABELS[perspective]} evaluation completed.")
        score = report.get("readiness_score", 5.0)
        try:
            report["readiness_score"] = max(0.0, min(10.0, float(score)))
        except (TypeError, ValueError):
            report["readiness_score"] = 5.0
        if report.get("verdict") not in {"SHIP", "SHIP_WITH_CONDITIONS", "BLOCK"}:
            report["verdict"] = "SHIP_WITH_CONDITIONS"
        report.setdefault("strengths", [])
        report.setdefault("open_questions", [])
        report.setdefault("test_cases", [])

        allowed = set(standards_map.keys())
        raw_findings = report.get("findings") if isinstance(report.get("findings"), list) else []
        report["findings"] = [
            normalize_finding(
                f,
                perspective=perspective,
                allowed_standard_ids=allowed,
                fallback_id=f"{perspective[:3].upper()}-{idx:02d}",
            )
            for idx, f in enumerate(raw_findings, 1)
        ]

        errs = validate_perspective_report(report, allowed_standard_ids=allowed)
        if errs:
            report.setdefault("_validation_warnings", errs)

        write_json_file(output_dir / f"{perspective}.json", report)
        return report

    def run(
        self,
        dossier: Dict[str, Any],
        test_plan: Dict[str, Any],
        standards_map: Dict[str, Dict[str, Any]],
        template_guidelines: str,
        output_dir: str | Path,
        perspectives: Optional[List[str]] = None,
        handoff_dir: Optional[str | Path] = None,
    ) -> Dict[str, Dict[str, Any]]:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        h_dir = Path(handoff_dir) if handoff_dir else None
        if h_dir:
            h_dir.mkdir(parents=True, exist_ok=True)

        targets = [p for p in (perspectives or list(ALL_PERSPECTIVES)) if p in ALL_PERSPECTIVES]
        results: Dict[str, Dict[str, Any]] = {}

        if len(targets) <= 1 or self.mode == "offline":
            for pov in targets:
                results[pov] = self._run_one(
                    pov, dossier, test_plan, standards_map, template_guidelines, out, h_dir
                )
        else:
            with ThreadPoolExecutor(max_workers=min(self.max_workers, len(targets))) as ex:
                futures = {
                    ex.submit(
                        self._run_one,
                        pov,
                        dossier,
                        test_plan,
                        standards_map,
                        template_guidelines,
                        out,
                        h_dir,
                    ): pov
                    for pov in targets
                }
                for fut in as_completed(futures):
                    pov = futures[fut]
                    results[pov] = fut.result()

        # Preserve canonical ordering
        return {pov: results[pov] for pov in ALL_PERSPECTIVES if pov in results}

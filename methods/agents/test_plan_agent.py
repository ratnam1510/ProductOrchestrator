# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Step 1: TestPlanAgent (mirrors PaperOrchestra's OutlineAgent)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from methods.prompts.test_plan_agent import TEST_PLAN_SYSTEM_PROMPT
from schemas.contracts import validate_test_plan
from utils.common_utils import (
    combined_dossier_text,
    load_json_file,
    write_json_file,
    write_text_file,
)
from utils.llm_backend_utils import call_llm
from utils.offline_engine import build_offline_test_plan


class TestPlanAgent:
    def __init__(
        self,
        mode: str = "offline",
        model_name: str = "gemini-2.5-pro",
        provider: Optional[str] = None,
    ):
        self.mode = mode
        self.model_name = model_name
        self.provider = provider

    def run(
        self,
        dossier: Dict[str, Any],
        template_id: str,
        template_guidelines: str,
        rubric: Dict[str, Any],
        output_path: Optional[str | Path] = None,
        handoff_dir: Optional[str | Path] = None,
    ) -> Dict[str, Any]:
        prompt = (
            f"TARGET RELEASE TEMPLATE: {template_id}\n\n"
            f"RELEASE GUIDELINES:\n{template_guidelines}\n\n"
            f"RUBRIC:\n{json.dumps(rubric, indent=2)}\n\n"
            f"PRODUCT DOSSIER:\n{combined_dossier_text(dossier)}"
        )
        dossier_images = [
            str(Path(dossier["root"]) / e["path"])
            for e in dossier.get("evidence_files", [])
            if e.get("kind") == "image"
        ]
        if self.mode == "handoff" and handoff_dir is not None:
            h_dir = Path(handoff_dir)
            h_dir.mkdir(parents=True, exist_ok=True)
            write_text_file(
                h_dir / "test_plan_prompt.md",
                f"# SYSTEM\n\n{TEST_PLAN_SYSTEM_PROMPT}\n\n# USER\n\n{prompt}\n",
            )
            resp_path = h_dir / "test_plan_response.json"
            if resp_path.exists():
                plan = load_json_file(resp_path)
            else:
                plan = build_offline_test_plan(dossier, template_id, rubric)
        elif self.mode == "api":
            res = call_llm(
                prompt=prompt,
                model_name=self.model_name,
                system_instruction=TEST_PLAN_SYSTEM_PROMPT,
                temperature=0.2,
                provider=self.provider,
                return_json=True,
                image_paths=dossier_images or None,
            )
            plan = res["parsed_response"]
        else:
            plan = build_offline_test_plan(dossier, template_id, rubric)

        if not isinstance(plan, dict):
            plan = {}
        errors = validate_test_plan(plan)
        if errors:
            # Repair deterministically if an LLM/handoff omitted minor keys
            fallback = build_offline_test_plan(dossier, template_id, rubric)
            for k, v in fallback.items():
                plan.setdefault(k, v)
            if isinstance(plan.get("perspective_plans"), dict):
                for pk, pv in fallback["perspective_plans"].items():
                    plan["perspective_plans"].setdefault(pk, pv)

        if output_path:
            write_json_file(output_path, plan)
        return plan

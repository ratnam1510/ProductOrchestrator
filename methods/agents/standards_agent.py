# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Step 2a: BenchmarkStandardsAgent (mirrors PaperOrchestra's HybridLiteratureAgent).

Grounds every finding in verified, immutable standard IDs from `STANDARDS_KB`
(WCAG 2.2, OWASP Top 10/LLM, Core Web Vitals, Nielsen 10, ISO 25010, RFC 9457,
GDPR/SOC 2, Google SRE, JTBD/Telemetry)—eliminating hallucinated citations.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from methods.prompts.standards_agent import STANDARDS_AGENT_PROMPT
from utils.common_utils import (
    combined_dossier_text,
    load_json_file,
    write_json_file,
    write_text_file,
)
from utils.llm_backend_utils import call_llm
from utils.standards_kb import STANDARDS_KB, select_standards_for_dossier


class BenchmarkStandardsAgent:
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
        test_plan: Dict[str, Any],
        template_id: str,
        output_dir: str | Path,
        handoff_dir: Optional[str | Path] = None,
    ) -> Dict[str, Dict[str, Any]]:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        full_text = combined_dossier_text(dossier)
        selected = select_standards_for_dossier(full_text, template_id=template_id)

        # Ensure every priority standard requested by test_plan exists in KB
        for sid in test_plan.get("standards_plan", {}).get("priority_standard_ids", []):
            if sid in STANDARDS_KB and sid not in selected:
                entry = dict(STANDARDS_KB[sid])
                entry["matched_keywords"] = ["template_required"]
                entry["relevance_score"] = 0.9
                entry["verified"] = True
                selected[sid] = entry

        catalog_preview = {
            k: {"title": v["title"], "framework": v["framework"]}
            for k, v in STANDARDS_KB.items()
        }
        prompt = (
            f"TEST PLAN STANDARDS:\n{json.dumps(test_plan.get('standards_plan', {}), indent=2)}\n\n"
            f"VERIFIED CATALOG (pick ONLY from these IDs):\n{json.dumps(catalog_preview, indent=2)}\n\n"
            f"DOSSIER EXCERPT:\n{full_text[:18000]}"
        )

        if self.mode == "handoff" and handoff_dir is not None:
            h_dir = Path(handoff_dir)
            h_dir.mkdir(parents=True, exist_ok=True)
            write_text_file(
                h_dir / "standards_prompt.md",
                f"# SYSTEM\n\n{STANDARDS_AGENT_PROMPT}\n\n# USER\n\n{prompt}\n",
            )
            resp_path = h_dir / "standards_response.json"
            if resp_path.exists():
                h_pick = load_json_file(resp_path, default={})
                if isinstance(h_pick, dict):
                    rationale_map = h_pick.get("rationale", {})
                    for sid in h_pick.get("selected_standard_ids", []):
                        if sid in STANDARDS_KB:
                            entry = dict(STANDARDS_KB[sid])
                            entry["verified"] = True
                            entry["rationale"] = rationale_map.get(sid, "")
                            entry.setdefault("matched_keywords", ["handoff_verified"])
                            entry["relevance_score"] = max(selected.get(sid, {}).get("relevance_score", 0.0), 0.85)
                            selected[sid] = entry
        elif self.mode == "api":
            try:
                res = call_llm(
                    prompt=prompt,
                    model_name=self.model_name,
                    system_instruction=STANDARDS_AGENT_PROMPT,
                    temperature=0.1,
                    provider=self.provider,
                    return_json=True,
                )
                llm_pick = res["parsed_response"] or {}
                rationale_map = llm_pick.get("rationale", {})
                for sid in llm_pick.get("selected_standard_ids", []):
                    if sid in STANDARDS_KB:  # Anti-hallucination verification!
                        entry = dict(STANDARDS_KB[sid])
                        entry["verified"] = True
                        entry["rationale"] = rationale_map.get(sid, "")
                        entry.setdefault("matched_keywords", ["llm_verified"])
                        entry["relevance_score"] = max(selected.get(sid, {}).get("relevance_score", 0.0), 0.85)
                        selected[sid] = entry
            except Exception:
                pass  # Retain verified deterministic baseline

        write_json_file(out / "standards_map.json", selected)

        md_lines = [
            "# Verified Standards & Benchmark Matrix",
            "",
            "| ID | Framework | Title | Perspectives | Severity Floor |",
            "|---|---|---|---|---|",
        ]
        for sid, entry in sorted(selected.items()):
            povs = ", ".join(entry.get("perspectives", []))
            md_lines.append(
                f"| `{sid}` | {entry['framework']} | [{entry['title']}]({entry['url']}) | {povs} | `{entry.get('severity_floor', 'P2')}` |"
            )
        write_text_file(out / "standards_matrix.md", "\n".join(md_lines) + "\n")
        return selected

# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Main ProductOrchestra multi-agent orchestrator (mirrors PaperOrchestra/methods/paper_writer.py)."""

from __future__ import annotations

import shutil
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

from autoraters.evidence_f1 import evaluate_defect_f1
from methods.agents.perspective_runner import PerspectiveTestingOrchestrator
from methods.agents.refinement_agent import CalibrationRefinementAgent
from methods.agents.report_compiler import compile_all_outputs
from methods.agents.standards_agent import BenchmarkStandardsAgent
from methods.agents.test_plan_agent import TestPlanAgent
from methods.agents.visual_evidence_agent import VisualEvidenceAgent
from schemas.contracts import ALL_PERSPECTIVES, validate_release_report
from utils.common_utils import (
    create_log_folder,
    load_dossier,
    load_json_file,
    load_text_file,
    utc_now_iso,
    write_json_file,
    write_text_file,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = REPO_ROOT / "templates"


def resolve_template_dir(template_name_or_path: str | Path) -> Path:
    p = Path(template_name_or_path)
    if p.exists() and p.is_dir():
        return p
    candidate = TEMPLATES_DIR / str(template_name_or_path)
    if candidate.exists() and candidate.is_dir():
        return candidate
    available = sorted(d.name for d in TEMPLATES_DIR.iterdir() if d.is_dir())
    raise FileNotFoundError(
        f"Template '{template_name_or_path}' not found. Available templates: {', '.join(available)}"
    )


def _awaiting_agent(out: Path, handoff_dir: Path, stage: str, prompts: List[str], code_dir: Optional[str]) -> Dict[str, Any]:
    """Write the host agent's to-do list and stop: no report until every answer is in."""
    lines = [
        f"# Agent tasks: {stage}",
        "",
        "Spawn one fresh subagent per prompt below, in parallel. Give each subagent the whole prompt file.",
        "Each subagent must inspect the real product with its own tools before answering"
        + (f" (code: `{code_dir}`)." if code_dir else "."),
        "Each subagent writes ONLY the JSON object the prompt asks for to the response path.",
        "When every response file exists, re-run the same product-orchestra command.",
        "A listed response file that already exists could not be parsed as JSON: rewrite it.",
        "",
        "| Prompt | Write response to |",
        "|---|---|",
    ]
    for name in prompts:
        lines.append(f"| `{handoff_dir / (name + '_prompt.md')}` | `{handoff_dir / (name + '_response.json')}` |")
    tasks = handoff_dir / "AGENT_TASKS.md"
    write_text_file(tasks, "\n".join(lines) + "\n")
    return {"status": "awaiting_agent", "stage": stage, "pending": prompts, "tasks_file": str(tasks), "output_dir": str(out)}


def run_product_evaluation(
    dossier_dir: str | Path,
    template: str | Path = "ga_launch",
    output_dir: Optional[str | Path] = None,
    mode: str = "api",
    model_name: Optional[str] = None,
    reflection_model_name: Optional[str] = None,
    provider: Optional[str] = None,
    max_reflections: int = 2,
    max_workers: int = 4,
    perspectives: Optional[List[str]] = None,
    code_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Run the full pipeline on one product dossier.

    mode="api": every stage calls the configured LLM.
    mode="handoff": writes prompts for the host agent's subagents and returns
    {"status": "awaiting_agent", ...} until all persona and refuter answers exist.
    """
    t_start = time.time()
    time_log: Dict[str, float] = {}

    tpl_dir = resolve_template_dir(template)
    template_id = tpl_dir.name
    template_guidelines = load_text_file(tpl_dir / "guidelines.md")
    template_md = load_text_file(tpl_dir / "template.md")
    rubric = load_json_file(tpl_dir / "rubric.json", default={})
    checklist = load_json_file(tpl_dir / "checklist.json", default={})

    dossier = load_dossier(dossier_dir)
    dossier["code_dir"] = code_dir  # lets refuters open cited source files, not just dossier docs
    out = Path(output_dir) if output_dir else create_log_folder(Path.cwd() / "product_test_runs", prefix=dossier["product_name"].lower().replace(" ", "_")[:24])
    out.mkdir(parents=True, exist_ok=True)
    handoff_dir = (out / "handoff_prompts") if mode == "handoff" else None

    # Snapshot raw dossier inside output bundle (just like PaperOrchestra copies raw_materials/)
    snapshot_dir = out / "raw_dossier"
    if Path(dossier_dir).resolve() != snapshot_dir.resolve():
        if snapshot_dir.exists():
            shutil.rmtree(snapshot_dir)
        shutil.copytree(dossier_dir, snapshot_dir)

    # Step 1: TestPlanAgent
    t0 = time.time()
    plan_agent = TestPlanAgent(mode=mode, model_name=model_name, provider=provider)
    test_plan = plan_agent.run(
        dossier=dossier,
        template_id=template_id,
        template_guidelines=template_guidelines,
        rubric=rubric,
        output_path=out / "test_plan.json",
        handoff_dir=handoff_dir,
    )
    time_log["TestPlanAgent"] = round(time.time() - t0, 3)

    # Step 2 (Parallel!): BenchmarkStandardsAgent + VisualEvidenceAgent
    t1 = time.time()
    std_agent = BenchmarkStandardsAgent(mode=mode, model_name=model_name, provider=provider)
    vis_agent = VisualEvidenceAgent(
        output_dir=out / "visuals",
        mode=mode,
        model_name=reflection_model_name or model_name,
        provider=provider,
    )
    with ThreadPoolExecutor(max_workers=2) as ex:
        fut_std = ex.submit(std_agent.run, dossier, test_plan, template_id, out / "standards", handoff_dir)
        fut_vis = ex.submit(vis_agent.generate_planning_visuals, dossier)
        standards_map = fut_std.result()
        fut_vis.result()
    time_log["Parallel_Standards_And_Visuals"] = round(time.time() - t1, 3)

    # Step 3 (Parallel!): Multi-Perspective Testing Agents
    t2 = time.time()
    runner = PerspectiveTestingOrchestrator(
        mode=mode,
        model_name=model_name,
        provider=provider,
        max_workers=max_workers,
    )
    perspective_reports = runner.run(
        dossier=dossier,
        test_plan=test_plan,
        standards_map=standards_map,
        template_guidelines=template_guidelines,
        output_dir=out / "perspectives",
        perspectives=perspectives or list(ALL_PERSPECTIVES),
        handoff_dir=handoff_dir,
    )
    time_log["PerspectiveTestingOrchestrator"] = round(time.time() - t2, 3)
    requested = [p for p in (perspectives or list(ALL_PERSPECTIVES)) if p in ALL_PERSPECTIVES]
    pending_povs = [p for p in requested if p not in perspective_reports]
    if pending_povs:
        return _awaiting_agent(out, handoff_dir, "persona reviews", pending_povs, code_dir)

    # Step 4: CalibrationRefinementAgent + Ensemble ReleaseBoardReview Loop
    t3 = time.time()
    metadata = {
        "product_name": dossier["product_name"],
        "dossier_dir": str(Path(dossier_dir).resolve()),
        "template_id": template_id,
        "mode": mode,
        "model_name": "agent-handoff" if mode == "handoff" else (model_name or f"{provider or 'auto'} default"),
        "generated_at": utc_now_iso(),
        "source_files": dossier["all_source_refs"],
    }
    refiner = CalibrationRefinementAgent(
        mode=mode,
        model_name=reflection_model_name or model_name,
        provider=provider,
        max_reflections=max_reflections,
    )
    report = refiner.run(
        metadata=metadata,
        test_plan=test_plan,
        standards_map=standards_map,
        perspective_reports=perspective_reports,
        rubric=rubric,
        valid_source_refs=set(dossier["all_source_refs"]),
        work_dir=out / "refinement_workdir",
        checklist=checklist,
        template_md=template_md,
        handoff_dir=handoff_dir,
        dossier=dossier,
        max_workers=max_workers,
    )
    time_log["CalibrationRefinementAgent"] = round(time.time() - t3, 3)
    pending_refuters = report.get("refuter_summary", {}).get("pending", [])
    if pending_refuters:
        safe = ["refuter_" + "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in fid) for fid in pending_refuters]
        return _awaiting_agent(out, handoff_dir, "adversarial refuters", safe, code_dir)
    if handoff_dir:
        (handoff_dir / "AGENT_TASKS.md").unlink(missing_ok=True)

    # Optional benchmark scoring if ground_truth_defects.json exists in dossier
    gt_path = Path(dossier_dir) / "ground_truth_defects.json"
    if gt_path.exists():
        gt_defects = load_json_file(gt_path, default=[])
        if isinstance(gt_defects, dict):
            gt_defects = gt_defects.get("defects", [])
        f1_result = evaluate_defect_f1(report["canonical_findings"], gt_defects)
        report["benchmark_defect_f1"] = f1_result
        write_json_file(out / "benchmark_defect_f1.json", f1_result)

    # Step 5: Generate final charts & compile multi-format deliverables
    t4 = time.time()
    pov_scores = {
        pov: float(rep.get("readiness_score", 0.0))
        for pov, rep in report["perspectives"].items()
    }
    vis_manifest = vis_agent.generate_report_visuals(
        perspective_scores=pov_scores,
        canonical_findings=report["canonical_findings"],
        review_history=report["review_history"],
        dossier=dossier,
    )
    output_paths = compile_all_outputs(
        report=report,
        standards_map=standards_map,
        inline_svgs=vis_manifest["inline_svgs"],
        output_dir=out,
    )
    time_log["Visuals_And_ReportCompiler"] = round(time.time() - t4, 3)
    time_log["Total_Seconds"] = round(time.time() - t_start, 3)
    write_json_file(out / "time_breakdown.json", time_log)

    schema_errors = validate_release_report(report)
    if schema_errors:
        write_json_file(out / "schema_warnings.json", schema_errors)

    return {
        "status": "complete",
        "output_dir": str(out),
        "decision": report["executive_verdict"]["decision"],
        "product_readiness_score": report["executive_verdict"]["product_readiness_score"],
        "report_quality_score": report["executive_verdict"]["report_quality_score"],
        "canonical_findings": report["executive_verdict"]["total_canonical_findings"],
        "refuter_summary": report.get("refuter_summary", {}),
        "output_paths": output_paths,
        "schema_errors": schema_errors,
        "time_breakdown": time_log,
    }


def run_batch_evaluations(
    root_dossiers_dir: str | Path,
    output_dir: str | Path,
    template: str | Path = "ga_launch",
    mode: str = "api",
    model_name: Optional[str] = None,
    provider: Optional[str] = None,
    max_reflections: int = 2,
    max_workers: int = 2,
) -> Dict[str, Any]:
    """Run batch evaluations across a folder of product dossiers with resume support."""
    root = Path(root_dossiers_dir)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "batch_evaluation_log.json"
    batch_log: Dict[str, Any] = load_json_file(log_path, default={}) if log_path.exists() else {}

    candidates = sorted(
        d for d in root.iterdir()
        if d.is_dir() and any((d / f).exists() for f in ("product_brief.md", "spec_and_flows.md"))
    )
    todo = [
        d for d in candidates
        if not (
            d.name in batch_log
            and batch_log[d.name].get("status") == "success"
            and Path(batch_log[d.name].get("report_html", "")).exists()
        )
    ]

    def _task(dossier_path: Path) -> Dict[str, Any]:
        try:
            res = run_product_evaluation(
                dossier_dir=dossier_path,
                template=template,
                output_dir=out / dossier_path.name,
                mode=mode,
                model_name=model_name,
                provider=provider,
                max_reflections=max_reflections,
            )
            if res["status"] != "complete":
                return {"id": dossier_path.name, "status": res["status"], "tasks_file": res["tasks_file"]}
            return {
                "id": dossier_path.name,
                "status": "success",
                "decision": res["decision"],
                "readiness": res["product_readiness_score"],
                "report_html": res["output_paths"]["report_html"],
            }
        except Exception as exc:
            return {
                "id": dossier_path.name,
                "status": "failed",
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as ex:
        futures = {ex.submit(_task, d): d.name for d in todo}
        for fut in as_completed(futures):
            entry = fut.result()
            batch_log[entry["id"]] = entry
            write_json_file(log_path, batch_log)

    return {
        "total": len(candidates),
        "processed_now": len(todo),
        "succeeded": sum(1 for v in batch_log.values() if v.get("status") == "success"),
        "failed": sum(1 for v in batch_log.values() if v.get("status") != "success"),
        "log_path": str(log_path),
    }

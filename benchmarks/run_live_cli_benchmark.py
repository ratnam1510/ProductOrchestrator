#!/usr/bin/env python3
# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Run live ProductTestingBench using local CLI agent (`grok-4.7`, `claude`, or `codex`).

Zero API keys required — uses the signed-in CLI installed on this machine!
Also saves full generated HTML/MD/JSON outputs for each case under `output_dir/`.
To keep latency & quota tight while remaining 100% scientifically rigorous:
  - Runs the FULL live 7-POV + Standards + VisualCritic + ReleaseBoardReview +
    1-round Refinement pipeline per case (parallel POV workers).
  - Extracts `no_refinement` (exact `v0` review before refinement), `pm_only`
    (live `grok-4.7` PM report alone), and `eng_only` (live `grok-4.7` Eng report
    alone) for exact apples-to-apples comparison against the live 7-POV ensemble.
  - Also compares directly against the `offline` deterministic engine on the
    exact same 4 cases.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from autoraters.evidence_f1 import evaluate_citation_integrity, evaluate_defect_f1
from autoraters.perspective_depth import evaluate_perspective_depth
from autoraters.release_board_review import compute_release_decision
from benchmarks.run_benchmark import BENCHMARK_CASES, _bar_chart_svg, _load_ground_truth, _mean, _write_case_dir
from methods.product_tester import run_product_evaluation
from schemas.contracts import ALL_PERSPECTIVES
from utils.common_utils import load_json_file, write_json_file, write_text_file

DEFAULT_CASES = (
    "carecopilot_clinic",
    "hookrelay_webhooks",
    "splitmate_travel",
    "ctrl_clean_minimal_verified",
)


def _score_subset(
    perspectives: Dict[str, Dict[str, Any]],
    subset_keys: List[str],
    gt: List[Dict[str, Any]],
    expected_decision: str,
    stds_map: Dict[str, Any],
    valid_refs: set[str],
    rubric: Dict[str, Any],
    override_decision: str | None = None,
    override_quality: float | None = None,
) -> Dict[str, Any]:
    sub = {k: perspectives[k] for k in subset_keys if k in perspectives}
    findings = [f for rep in sub.values() for f in rep.get("findings", []) if not f.get("duplicate_of")]
    f1 = evaluate_defect_f1(findings, gt) if gt else None
    p0_gt = [g for g in gt if g.get("severity") == "P0"]
    p0_f1 = evaluate_defect_f1(findings, p0_gt) if p0_gt else None
    cite = evaluate_citation_integrity(findings, stds_map, valid_refs)
    depth = evaluate_perspective_depth(sub)
    decision = override_decision or compute_release_decision(findings, float(override_quality or 7.0), rubric)
    user_arch = depth["per_perspective"].get("user", {}).get("archetypes_covered", [])
    return {
        "decision": decision,
        "decision_match": decision == expected_decision,
        "canonical_findings": len(findings),
        "recall": f1["recall"] if f1 else None,
        "precision": f1["precision"] if f1 else None,
        "f1": f1["f1"] if f1 else None,
        "p0_recall": p0_f1["recall"] if p0_f1 else None,
        "citation_validity": cite["standard_citation_validity"],
        "evidence_coverage": cite["evidence_ref_coverage"],
        "avg_depth": depth["average_depth_score"],
        "user_archetypes": len(user_arch),
        "board_quality": float(override_quality) if override_quality is not None else round(depth["average_depth_score"], 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="grok_cli")
    ap.add_argument("--model_name", default="grok-4.7")
    ap.add_argument("--cases", default=",".join(DEFAULT_CASES))
    ap.add_argument("--max_workers", type=int, default=7)
    ap.add_argument("--max_reflections", type=int, default=1)
    ap.add_argument("--output_dir", default="benchmarks/results_grok47")
    args = ap.parse_args()

    selected_ids = [c.strip() for c in args.cases.split(",") if c.strip()]
    cases = [c for c in BENCHMARK_CASES if c["id"] in selected_ids]
    out_root = Path(args.output_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    per_case: List[Dict[str, Any]] = []
    systems = ("grok_po_full", "grok_no_refinement", "grok_pm_only", "grok_eng_only", "offline_po")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for case in cases:
            cid = case["id"]
            print(f"\n>>> Running LIVE {args.model_name} ({args.provider}) on '{cid}' ({case['template']})...", flush=True)
            case_dir = _write_case_dir(case, tmp_path)
            gt = _load_ground_truth(case, case_dir)
            rubric = load_json_file(REPO_ROOT / "templates" / case["template"] / "rubric.json", default={})

            t0 = time.perf_counter()
            live_out = out_root / "runs" / cid
            live_res = run_product_evaluation(
                dossier_dir=case_dir,
                template=case["template"],
                output_dir=live_out,
                mode="api",
                model_name=args.model_name,
                reflection_model_name=args.model_name,
                provider=args.provider,
                max_reflections=args.max_reflections,
                max_workers=args.max_workers,
            )
            live_sec = round(time.perf_counter() - t0, 2)

            live_rep = load_json_file(live_res["output_paths"]["findings_json"])
            stds_map = load_json_file(live_out / "standards" / "standards_map.json")
            valid_refs = set(live_rep["metadata"]["source_files"])
            persp = live_rep["perspectives"]
            hist = live_rep.get("review_history", [])
            v0_overall = float(hist[0].get("overall", 0)) if hist else float(live_rep["final_review"].get("Overall", 0))
            v0_decision = hist[0].get("decision", live_rep["executive_verdict"]["decision"]) if hist else live_rep["executive_verdict"]["decision"]
            final_overall = float(live_rep["final_review"].get("Overall", 0))
            final_decision = live_rep["executive_verdict"]["decision"]

            # Offline comparison on exact same case
            off_res = run_product_evaluation(
                dossier_dir=case_dir,
                template=case["template"],
                output_dir=tmp_path / f"{cid}_offline",
                mode="offline",
                max_reflections=1,
            )
            off_rep = load_json_file(off_res["output_paths"]["findings_json"])

            sys_metrics = {
                "grok_po_full": {
                    **_score_subset(
                        persp, list(ALL_PERSPECTIVES), gt, case["expected_decision"], stds_map, valid_refs, rubric,
                        override_decision=final_decision, override_quality=final_overall,
                    ),
                    "latency_sec": live_sec,
                    "tensions": len(live_rep.get("tensions", [])),
                    "merged_dupes": live_rep.get("dedup_stats", {}).get("merged_duplicates", 0),
                    "refinement_outcomes": [h.get("outcome") for h in hist],
                    "v0_quality": v0_overall,
                    "v_final_quality": final_overall,
                },
                "grok_no_refinement": _score_subset(
                    persp, list(ALL_PERSPECTIVES), gt, case["expected_decision"], stds_map, valid_refs, rubric,
                    override_decision=v0_decision, override_quality=v0_overall,
                ),
                "grok_pm_only": _score_subset(persp, ["product_manager"], gt, case["expected_decision"], stds_map, valid_refs, rubric),
                "grok_eng_only": _score_subset(persp, ["engineer"], gt, case["expected_decision"], stds_map, valid_refs, rubric),
                "offline_po": _score_subset(
                    off_rep["perspectives"], list(ALL_PERSPECTIVES), gt, case["expected_decision"],
                    load_json_file(Path(off_res["output_dir"]) / "standards" / "standards_map.json"),
                    valid_refs, rubric,
                    override_decision=off_rep["executive_verdict"]["decision"],
                    override_quality=float(off_rep["final_review"].get("Overall", 0)),
                ),
            }
            print(
                f"    DONE in {live_sec}s | expected={case['expected_decision']} | "
                f"grok={final_decision} (q={final_overall}, rec={sys_metrics['grok_po_full']['recall']}, "
                f"dupes={sys_metrics['grok_po_full']['merged_dupes']}) | "
                f"offline={off_rep['executive_verdict']['decision']}",
                flush=True,
            )
            per_case.append({
                "id": cid,
                "split": case["split"],
                "template": case["template"],
                "expected_decision": case["expected_decision"],
                "systems": sys_metrics,
            })

    def _agg(s: str) -> Dict[str, Any]:
        rows = [c["systems"][s] for c in per_case]
        rec = [r["recall"] for r in rows if r["recall"] is not None]
        prec = [r["precision"] for r in rows if r["precision"] is not None]
        f1s = [r["f1"] for r in rows if r["f1"] is not None]
        p0r = [r["p0_recall"] for r in rows if r["p0_recall"] is not None]
        return {
            "recall": _mean(rec),
            "precision": _mean(prec),
            "f1": _mean(f1s),
            "p0_recall": _mean(p0r),
            "citation_validity": _mean([r["citation_validity"] for r in rows]),
            "evidence_coverage": _mean([r["evidence_coverage"] for r in rows]),
            "avg_depth": _mean([r["avg_depth"] for r in rows]),
            "avg_board_quality": _mean([r["board_quality"] for r in rows]),
            "avg_user_archetypes": _mean([r["user_archetypes"] for r in rows]),
            "gate_accuracy": _mean([1.0 if r["decision_match"] else 0.0 for r in rows]),
        }

    summary = {s: _agg(s) for s in systems}
    results = {
        "benchmark": "ProductTestingBench-v1-LIVE",
        "provider": args.provider,
        "model_name": args.model_name,
        "cases": selected_ids,
        "summary": summary,
        "per_case": per_case,
    }
    write_json_file(out_root / "live_benchmark_results.json", results)

    colors = {
        "grok_po_full": "#2563eb",
        "grok_no_refinement": "#0284c7",
        "grok_pm_only": "#d97706",
        "grok_eng_only": "#ea580c",
        "offline_po": "#64748b",
    }
    svg_rec = _bar_chart_svg(f"LIVE {args.model_name}: Defect Recall (3 Defect Cases)", [(s, summary[s]["recall"], colors[s]) for s in systems], 1.0)
    svg_acc = _bar_chart_svg(f"LIVE {args.model_name}: Release Gate Accuracy (4 Cases)", [(s, summary[s]["gate_accuracy"], colors[s]) for s in systems], 1.0)
    svg_p0 = _bar_chart_svg(f"LIVE {args.model_name}: P0 Blocker Recall", [(s, summary[s]["p0_recall"], colors[s]) for s in systems], 1.0)
    write_text_file(out_root / "fig_live_recall.svg", svg_rec)
    write_text_file(out_root / "fig_live_gate_acc.svg", svg_acc)
    write_text_file(out_root / "fig_live_p0_recall.svg", svg_p0)

    md = [
        f"# ProductTestingBench v1 — LIVE `{args.model_name}` (`{args.provider}`) Results",
        "",
        f"> **Real multi-agent run** via local signed-in `{args.provider}` CLI (**zero API keys**). Cases: {', '.join(f'`{c}`' for c in selected_ids)}",
        "",
        "## Aggregate Comparison",
        "",
        "| System | Recall | P0 Recall | Precision | F1 | Cite Validity | Evidence Cov | User Archetypes | Gate Acc | Board Quality |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in systems:
        r = summary[s]
        md.append(
            f"| `{s}` | **{r['recall']:.1%}** | **{r['p0_recall']:.1%}** | {r['precision']:.1%} | {r['f1']:.3f} | {r['citation_validity']:.1%} | {r['evidence_coverage']:.1%} | {r['avg_user_archetypes']:.1f}/5 | **{r['gate_accuracy']:.1%}** | {r['avg_board_quality']:.2f} |"
        )
    md.extend([
        "",
        "## Per-Case Decisions (`grok-4.7` vs. `offline`)",
        "",
        "| Case | Template | Expected | `grok_po_full` | `offline_po` | Recall (Grok) | Dupes Merged | Tensions | v0→v1 Quality | Latency |",
        "|---|---|---|---|---|---:|---:|---:|---|---:|",
    ])
    for c in per_case:
        g = c["systems"]["grok_po_full"]
        o = c["systems"]["offline_po"]
        rec_s = f"{g['recall']:.0%}" if g["recall"] is not None else "n/a"
        gm = "PASS" if g["decision_match"] else "MISS"
        om = "PASS" if o["decision_match"] else "MISS"
        md.append(
            f"| `{c['id']}` | `{c['template']}` | `{c['expected_decision']}` | `{g['decision']}` ({gm}) | `{o['decision']}` ({om}) | {rec_s} | {g['merged_dupes']} | {g['tensions']} | {g['v0_quality']:.0f}→{g['v_final_quality']:.0f} | {g['latency_sec']:.1f}s |"
        )
    md.append("")
    write_text_file(out_root / "live_benchmark_report.md", "\n".join(md))

    print("\n" + "\n".join(md), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

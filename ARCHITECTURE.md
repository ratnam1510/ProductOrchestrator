# Architecture: PaperOrchestra → ProductOrchestra

This document details how every core design pattern from `google-research/paper-orchestra` maps to **ProductOrchestra**, and where ProductOrchestra extends it for rigorous software & product testing.

## 1-to-1 Architectural Mapping

| PaperOrchestra Component | ProductOrchestra Equivalent | Why It Exists |
|---|---|---|
| `raw_materials/` (`idea_sparse.md`, `experimental_log.md`, `figures/`) | Product Dossier (`product_brief.md`, `spec_and_flows.md`, `engineering_context.md`, `release_guidelines.md`, `evidence/*`) | Separates intent/claims from verified empirical evidence |
| `templates/cvpr2025`, `templates/iclr2025` | `templates/{ga_launch, beta_eap, api_platform, ai_agent_product, mobile_web_app}/` | Encodes target release gate bar, weights, required standards, and exit checklists |
| `methods/agents/outline_agent.py` | `methods/agents/test_plan_agent.py` | Synthesizes raw dossier into structured `REQ-*`, `FLOW-*`, visual plan, standards plan, and non-overlapping POV missions |
| `methods/agents/literature_review_agent.py` + `scholar_utils.py` | `methods/agents/standards_agent.py` + `utils/standards_kb.py` | Grounds claims in verified immutable external standard IDs; prevents hallucinated compliance citations |
| `methods/agents/plotting_agent.py` (PaperBanana) | `methods/agents/visual_evidence_agent.py` + `utils/svg_charts.py` | Generates vector visualizations with a self-critique pass (valid XML, ARIA labels, count integrity) |
| `methods/agents/section_writing_agent.py` | `methods/agents/perspective_runner.py` | Dispatches 7 specialized persona agents in parallel with strict persona isolation |
| `autoraters/agent_review.py` | `autoraters/release_board_review.py` | 3-persona reviewer ensemble + VP Area Chair meta-reviewer; averages numerical axes & enforces gate invariants |
| `methods/agents/content_refinement_agent.py` | `methods/agents/refinement_agent.py` | Fresh adversarial refuter per finding (`KILL` / `DOWNGRADE` / `KEEP`) instead of self-refinement |
| `autoraters/citation_f1.py` | `autoraters/evidence_f1.py` | Audits `standard_refs`/`evidence_refs` validity and computes Recall/Precision/F1 against ground-truth defect benchmarks |
| `autoraters/lit_review_quality.py` | `autoraters/perspective_depth.py` | Scores per-perspective breadth, evidence density, automation hints, and user-archetype coverage |
| `autoraters/sxs_paper_quality.py` | `autoraters/sxs_report_quality.py` | Side-by-side comparison judge between two test reports or releases |
| `UNIVERSAL_NO_LEAKAGE_PROMPT` | `UNIVERSAL_EVIDENCE_GROUNDING_PROMPT` | Bans fabricated metrics/quotes and requires `verified_evidence` / `dossier_gap` / `hypothesis_needs_verification` tagging |
| `final_paper.pdf` | `final_release_report.{html,md}`, `findings.json`, `remediation_plan.md`, `test_matrix.csv`, `issues_export.json` | Directly actionable across exec reviews, browsers, CI pipelines, QA tools, and issue trackers |

## Key Extensions Beyond PaperOrchestra

1. **Multi-Persona Corroboration & Deduplication (`autoraters/finding_dedup.py`)**: Links duplicate findings across perspectives under one canonical root cause while tracking `corroborated_by` consensus.
2. **Inter-Perspective Tension Detection**: Explicitly surfaces healthy conflicts (e.g., *Security Friction vs. Fast Activation*, *Power-User Density vs. Novice Comprehension*, *AI Speed vs. Human-in-the-Loop Reliability*) with concrete resolutions.
3. **Requirements Traceability Matrix**: Every `REQ-*` links to `FLOW-*`, canonical finding IDs, highest severity, and gate status (`BLOCKED` / `CONDITIONAL` / `MONITOR` / `UNVERIFIED`).
4. **Hard Release Gate Invariant**: `BLOCK` is mathematically enforced whenever any open `P0` exists—neither an LLM reviewer nor a heuristic pass can override a P0 blocker into `SHIP`.
5. **Two Execution Modes**: `handoff` (the host agent spawns one subagent per persona and per refuter; the CLI waits for every answer and never fills gaps with made-up findings) and `api` (the CLI calls a signed-in `claude`/`codex`/`grok` CLI or an API provider itself).

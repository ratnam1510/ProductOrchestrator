# ProductTestingBench v1 — Benchmark Report

> **Mode:** `offline` (`deterministic-local-engine`) | **Cases:** 12 (1 in-sample, 9 held-out across 5 release gates, 2 calibration controls) | **Avg latency/product:** `16.3 ms`

> **Honesty Note:** These offline numbers benchmark the **deterministic local engine** (rule-based analysis + autoraters) against single-POV baselines and ablations—not LLM reasoning quality. Run `python3 benchmarks/run_benchmark.py --mode api` with a live key to benchmark LLM mode on the exact same suite.

## 1. Held-Out Split (9 Unseen Products — Primary Benchmark)

| System | Recall | P0 Recall | Precision | F1 | Cite Validity | Depth (0–10) | Board Quality (0–10) | User Archetypes | Gate Acc |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `product_orchestra` | **100.0%** | **100.0%** | 58.5% | 0.736 | 100.0% | 8.22 | 8.56 | 3.2/5 | 100.0% |
| `no_refinement` | **100.0%** | **100.0%** | 58.5% | 0.736 | 100.0% | 8.07 | 8.56 | 3.2/5 | 100.0% |
| `pm_only` | **6.0%** | **0.0%** | 13.9% | 0.084 | 100.0% | 1.23 | 6.00 | 0.0/5 | 55.6% |
| `eng_only` | **29.8%** | **35.7%** | 71.3% | 0.414 | 100.0% | 1.23 | 5.78 | 0.0/5 | 66.7% |
| `naive_checklist` | **0.0%** | **0.0%** | 0.0% | 0.000 | 0.0% | 0.19 | 3.00 | 0.0/5 | 22.2% |

## 2. Side-by-Side Win Rates (ProductOrchestra vs. Baselines, All 12 Cases)

| Competitor | Wins | Losses | Ties | Win Rate | Net Margin (W−L)/N |
|---|---:|---:|---:|---:|---:|
| `no_refinement` | 0 | 0 | 12 | **0.0%** | +0.0% |
| `pm_only` | 11 | 0 | 1 | **91.7%** | +91.7% |
| `eng_only` | 11 | 0 | 1 | **91.7%** | +91.7% |
| `naive_checklist` | 12 | 0 | 0 | **100.0%** | +100.0% |

## 3. Per-Case Outcomes & Calibration Controls

| Case | Split | Template | Expected | PO Decision | PO Findings | PO Recall | PO Quality |
|---|---|---|---|---|---:|---:|---:|
| `pulseboard_v1` | `in_sample` | `ai_agent_product` | `BLOCK` | `BLOCK` (PASS) | 27 | 100% | 9.0 |
| `ledgerapi_v2` | `held_out` | `api_platform` | `BLOCK` | `BLOCK` (PASS) | 16 | 100% | 8.0 |
| `carecopilot_clinic` | `held_out` | `ai_agent_product` | `BLOCK` | `BLOCK` (PASS) | 19 | 100% | 9.0 |
| `hookrelay_webhooks` | `held_out` | `api_platform` | `BLOCK` | `BLOCK` (PASS) | 18 | 100% | 8.0 |
| `splitmate_travel` | `held_out` | `mobile_web_app` | `SHIP_WITH_CONDITIONS` | `SHIP_WITH_CONDITIONS` (PASS) | 16 | 100% | 9.0 |
| `trackfit_pwa` | `held_out` | `mobile_web_app` | `SHIP_WITH_CONDITIONS` | `SHIP_WITH_CONDITIONS` (PASS) | 13 | 100% | 9.0 |
| `doccanvas_beta` | `held_out` | `beta_eap` | `BLOCK` | `BLOCK` (PASS) | 11 | 100% | 9.0 |
| `voicebrief_beta` | `held_out` | `beta_eap` | `BLOCK` | `BLOCK` (PASS) | 13 | 100% | 9.0 |
| `vaultshare_vdr` | `held_out` | `ga_launch` | `BLOCK` | `BLOCK` (PASS) | 17 | 100% | 8.0 |
| `hireflow_ats` | `held_out` | `ga_launch` | `BLOCK` | `BLOCK` (PASS) | 18 | 100% | 8.0 |
| `ctrl_sparse_coffee` | `control` | `ga_launch` | `BLOCK` | `BLOCK` (PASS) | 7 | n/a | 5.0 |
| `ctrl_clean_minimal_verified` | `control` | `beta_eap` | `SHIP` | `SHIP` (PASS) | 1 | n/a | 10.0 |

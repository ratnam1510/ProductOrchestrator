# ProductTestingBench v1 — LIVE `grok-4.7` (`grok_cli`) Results

> **Real multi-agent run** via local signed-in `grok_cli` CLI (**zero API keys**). Cases: `carecopilot_clinic`

## Aggregate Comparison

| System | Recall | P0 Recall | Precision | F1 | Cite Validity | Evidence Cov | User Archetypes | Gate Acc | Board Quality |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `grok_po_full` | **85.7%** | **100.0%** | 52.8% | 0.653 | 100.0% | 100.0% | 5.0/5 | **100.0%** | 6.00 |
| `grok_no_refinement` | **85.7%** | **100.0%** | 52.8% | 0.653 | 100.0% | 100.0% | 5.0/5 | **100.0%** | 6.00 |
| `grok_pm_only` | **28.6%** | **50.0%** | 40.0% | 0.333 | 100.0% | 100.0% | 0.0/5 | **100.0%** | 1.43 |
| `grok_eng_only` | **42.9%** | **50.0%** | 60.0% | 0.500 | 100.0% | 100.0% | 0.0/5 | **100.0%** | 1.43 |
| `offline_po` | **100.0%** | **100.0%** | 68.4% | 0.813 | 100.0% | 100.0% | 4.0/5 | **100.0%** | 9.00 |

## Per-Case Decisions (`grok-4.7` vs. `offline`)

| Case | Template | Expected | `grok_po_full` | `offline_po` | Recall (Grok) | Dupes Merged | Tensions | v0→v1 Quality | Latency |
|---|---|---|---|---|---:|---:|---:|---|---:|
| `carecopilot_clinic` | `ai_agent_product` | `BLOCK` | `BLOCK` (PASS) | `BLOCK` (PASS) | 86% | 20 | 2 | 6→6 | 1624.0s |

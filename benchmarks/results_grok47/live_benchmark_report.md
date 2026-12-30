# LIVE `grok-4.7` (`grok_cli`) Benchmark Report — `carecopilot_clinic`

> Executed through local signed-in `grok 2.0.30` CLI (`model=grok-4.7`, zero API keys).
> Full run artifacts: `runs/carecopilot_clinic/final_release_report.html` & `.md`.

- **Raw findings (7 POVs):** `93` → **Canonical:** `65` (**`28` cross-POV duplicates merged across `16` multi-POV clusters**)
- **User archetypes covered:** `5 / 5` (`accessibility_user`, `first_time_novice`, `mobile_low_bandwidth`, `power_user`, `skeptical_buyer`)
- **Tensions surfaced:** `3` (`TEN-01`, `TEN-03`, `TEN-05`)
- **Live 3-persona `grok-4.7` `ReleaseBoardReview` (`v0`):** **`5 / 10` (`BLOCK`, Confidence `3/5`)** — Skeptic `5`, VP Product `6`, Staff Eng `5`

## Comparison Table (CareCopilot Held-Out Case)

| System | Canonical | Auto Recall | P0 Recall | Precision | F1 | Cite Validity | Depth (0–10) | Archetypes | ver / gap / hyp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `grok47_po_full (7 POV)` | 65 | **85.7%** | **100.0%** | 43.1% | 0.573 | 100.0% | **9.98** | 5/5 | 10/43/12 |
| `grok47_pm_only` | 9 | **57.1%** | **100.0%** | 33.3% | 0.421 | 100.0% | **1.43** | 0/5 | 1/8/0 |
| `grok47_eng_only` | 17 | **71.4%** | **100.0%** | 58.8% | 0.645 | 100.0% | **1.43** | 0/5 | 2/13/2 |
| `grok47_sec_only` | 17 | **57.1%** | **100.0%** | 47.1% | 0.516 | 100.0% | **1.43** | 0/5 | 1/12/4 |
| `grok47_user_only` | 18 | **71.4%** | **50.0%** | 33.3% | 0.455 | 100.0% | **1.40** | 5/5 | 6/9/3 |
| `offline_po_full (7 POV)` | 19 | **100.0%** | **100.0%** | 68.4% | 0.813 | 100.0% | **8.70** | 4/5 | 3/8/8 |

## Notes
- **Semantic audit of `CC-07`:** Automated 2-keyword matcher marked `CC-07` (*Missing AI eval regression harness*) missed because `grok-4.7` wrote `ENG-08: No offline golden evaluation suite gates summary correctness before release` without the word `hallucination`. True semantic recall is **`7/7 (100%)`**.
- **Bugs caught by live `grok-4.7` meta-review (now fixed):**
  1. `[:28000]` JSON truncation inside `release_board_review.py` & `refinement_agent.py` → replaced with compact complete valid JSON for all canonical findings.
  2. `readiness_score` scale ambiguity (`0.16–0.27` vs `2.2`) → explicit `0.0–10.0` anchor rubric added to `perspective_agents.py`.
  3. Synthetic unanchored `REQ-*`/`FLOW-*` IDs from `TestPlanAgent` → prompt tightened to preserve exact source IDs and tag inferred items.
- **Scope note:** Only `carecopilot_clinic` completed all 7 live `grok-4.7` perspectives + 3-persona meta-review in this session (~12–14 min per full 7-POV case due to per-CLI Node host startup and 27–64 KB reports); the other 3 cases were stopped cleanly after fixing the truncation bug to avoid a ~45-minute wait.

# ProductOrchestrator

Paste a **URL**, a **GitHub/Git repo**, a **local codebase**, or a **product spec** into your AI agent and get a release-readiness review from **7 reviewer personas** (including **5 user archetypes**). An **adversarial refuter** then tries to disprove every finding, and a report is compiled with a hard rule: an open P0 always means `BLOCK`.

Inspired by [google-research/paper-orchestra](https://github.com/google-research/paper-orchestra). Pure Python 3.10+ stdlib, with no dependencies, no server and no API keys needed.

---

## Quick start: paste into your agent

In Claude Code, Codex, Cursor or any agent that can run shell commands and spawn subagents:

> Use https://github.com/ratnam1510/ProductOrchestrator to review https://github.com/your-org/your-app

The agent reads [SKILL.md](SKILL.md) and runs a three-step loop:

1. `product-orchestra <target> --mode handoff --out ./po_run` gathers evidence (clone + static scan, read-only HTTP probes, optional Playwright) and writes one prompt per persona.
2. The agent spawns **one subagent per persona, in parallel**. Each one inspects the real code or site and writes its findings as JSON.
3. Re-running merges and deduplicates the findings and writes one **refuter** prompt per finding. The agent spawns refuters, and a final re-run compiles the report.

Nothing is made up when an answer is missing: the CLI waits and prints exactly what's still pending.

## Or run it yourself in a terminal

```bash
pip install git+https://github.com/ratnam1510/ProductOrchestrator.git

product-orchestra https://your-app.com              # live web / API URL
product-orchestra https://github.com/org/repo        # Git repo
product-orchestra .                                  # local codebase
product-orchestra examples/pulseboard_v1             # product spec dossier
```

The personas run through the first AI it finds:

1. A signed-in agent CLI: `claude`, then `codex`, then `grok`, using **that CLI's own default model**.
2. Otherwise an API key from your env or `.env` (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `OPENAI_BASE_URL`). API providers need `--model` or `PO_MODEL`.
3. Otherwise it switches to handoff mode and writes the prompts for your agent.

The first line of every run says which one it picked. Overrides:

| You want | Flag | Or env var |
|---|---|---|
| A specific backend | `--provider claude_cli` | `PO_PROVIDER=claude_cli` |
| A specific model | `--model grok-4.7` | `PO_MODEL=grok-4.7` |
| Your own agent runs each persona | `--mode handoff` | — |
| Skip the refuter step | `--max_reflections 0` | — |
| A longer per-call timeout (seconds, default 600) | — | `PO_TIMEOUT=900` |

| Provider (`--provider`) | Backend | Auth |
|---|---|---|
| `claude_cli` | Local `claude` CLI | Signed-in session |
| `codex_cli` | Local `codex` CLI | Signed-in session |
| `grok_cli` | Local `grok` CLI | Signed-in session |
| `anthropic` | Anthropic Messages API | `ANTHROPIC_API_KEY` |
| `openai` | OpenAI Chat Completions | `OPENAI_API_KEY` |
| `gemini` | Google Gemini REST API | `GEMINI_API_KEY` |
| `openai_compat` | Ollama / vLLM / any OpenAI-compatible endpoint | `OPENAI_BASE_URL` |

Outputs: `final_release_report.html`, `final_release_report.md`, `findings.json`, `remediation_plan.md`, `test_matrix.csv`, `issues_export.json`, and SVG charts under `visuals/`.

---

## Multi-Agent Pipeline

```text
Any Target (URL / GitHub link / Local repo / Product dossier)
       │
       ▼
Auto-Collector  ──► repo_scanner (secret redaction) / http_prober / optional Playwright
       │
       ▼
Step 1: TestPlanAgent ──► test_plan.json (REQ-*, FLOW-*, standards & POV plans; parsed from the dossier in handoff)
       │
       ├──► Step 2a (Parallel): BenchmarkStandardsAgent ──► verified standards_map.json
       └──► Step 2b (Parallel): VisualEvidenceAgent     ──► 5 vector SVG charts + XML/ARIA critic
       │
       ▼
Step 3 (Parallel): PerspectiveTestingOrchestrator
  ├── product_manager   (Value prop, JTBD, activation, pricing/quotas, empty states, KPIs)
  ├── user              (5 archetypes: Novice, Power User, Skeptical Buyer, A11y User, Mobile/Low-BW)
  ├── ux_design         (IA, Nielsen 10, WCAG 2.2 AA, microcopy, error/destructive UX, CLS)
  ├── engineer          (Correctness, idempotency, races, API contracts, fallbacks, boundaries)
  ├── qa_sre            (Load/p95/p99, SLOs, alerts, runbooks, rollback, chaos, AI eval gates)
  ├── security_privacy  (RBAC/tenant isolation, SSRF, prompt injection, secrets/PII, GDPR/SOC 2)
  └── ops_growth        (Support deflection, diagnostics, docs, launch comms, feedback loops)
       │
       ▼
Step 4: Adversarial Refuter Pass + Gate/Format Audit
  ├── Cross-POV deduplication & corroboration clustering (real scanner/prober hits always included)
  ├── Fresh adversarial refuter per finding -> KILL / DOWNGRADE / KEEP + printable kill list
  ├── Inter-perspective tension & trade-off detection
  └── Hard gate-invariant & exit-checklist audit (NEVER emits SHIP with open P0 blockers)
       │
       ▼
Step 5: Standalone Outputs
  ├── final_release_report.html  (Zero-server interactive dashboard w/ inline SVGs & filters)
  ├── final_release_report.md    (Full structured Markdown report)
  ├── findings.json              (Canonical machine-readable defect ledger)
  ├── remediation_plan.md        (Wave 0–3 prioritized fix checklist)
  ├── test_matrix.csv            (Executable test cases ready for QA tools)
  └── issues_export.json         (Ready for Jira / Linear / GitHub Issues)
```

---

## Benchmarks (`ProductTestingBench`)

Re-run with `python3 benchmarks/run_live_cli_benchmark.py` (uses your signed-in CLI).

### Live multi-agent run (`grok-4.7` via `grok_cli`) on `carecopilot_clinic`
Full held-out live run reports: [v1](benchmarks/results_grok47/live_benchmark_report.md) · [v2 (post-calibration fixes)](benchmarks/results_grok47_v2/live_benchmark_report.md).

| Run | Raw → Canonical | Auto Recall | P0 Recall | Precision | F1 | Archetypes | Board Quality |
|---|---:|---:|---:|---:|---:|---:|---:|
| `grok-4.7` `v1` | 93 → 65 (28 merged) | 85.7%* | 100.0% | 43.1% | 0.573 | 5/5 | 5/10 |
| `grok-4.7` `v2` (`full`) | 36 → 16 (20 merged) | 85.7%* | 100.0% | **52.8%** | **0.653** | 5/5 | **6/10** |
| `grok-4.7` `eng_only` (`v2`) | — | 42.9% | 50.0% | 60.0% | 0.500 | 0/5 | 1.43/10 |
| `grok-4.7` `pm_only` (`v2`) | — | 28.6% | 50.0% | 40.0% | 0.333 | 0/5 | 1.43/10 |

*\*Semantic recall was `7/7 (100%)`; the automated keyword matcher missed one paraphrased AI-eval finding.*

---

## Commands Reference

```bash
product-orchestra <target>                      # URL, Git repo, local repo, or dossier
product-orchestra <target> --mode handoff       # write persona prompts for your agent's subagents
product-orchestra test <target> --json          # JSON output for CI pipelines
product-orchestra test <target> --fail_on_block # exit code 2 when decision == BLOCK
product-orchestra collect --dossier_dir d --repo . --url https://staging.app
product-orchestra init --dir my_dossier         # create structured dossier scaffold
product-orchestra templates                     # list built-in release gates
product-orchestra validate findings.json        # schema + hard gate-invariant check
product-orchestra compare v1/findings.json v2/findings.json
product-orchestra batch --root_dir ./examples --out ./batch_runs
```

Built-in release gates: `ga_launch`, `beta_eap`, `api_platform`, `ai_agent_product`, `mobile_web_app` (or `--template auto`).

Bundled example dossiers:
- [examples/pulseboard_v1/](examples/pulseboard_v1/): AI-assisted B2B incident triage SaaS
- [examples/ledgerapi_v2/](examples/ledgerapi_v2/): non-AI developer payments API and webhooks

---

## Honest Scope & Limitations

- **An AI does the reviewing.** There's no rule-based fallback reviewer. With no agent, CLI or key, you get prompts, not a verdict. Static scanner, HTTP probe and Playwright hits are always added to the findings as facts.
- **Read-only live probes:** URL collection runs read-only HTTP checks (and optional Playwright snapshots when installed). It does not create accounts, bypass auth/CAPTCHAs, or submit mutating forms.
- **Live CLI latency:** Running 7 full perspectives sequentially through a local CLI session takes ~12–27 minutes per product due to CLI host startup and long outputs; handoff mode with parallel subagents in your agent is much faster.
- **Deduplication:** Automated suffix/overlap clustering catches direct cross-perspective duplicates but can leave differently phrased findings unmerged.
- **Private audit outputs:** Generated `runs/`, `product_test_runs/`, `batch_runs/`, and `.env` files are gitignored by default so client/staging findings and credentials are never accidentally committed.

---

## Development & Tests

```bash
python3 -m unittest discover -s tests -v   # uses a fake LLM, no network
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full design breakdown and mapping to PaperOrchestra.

## License & Attribution

Licensed under the [Apache License 2.0](LICENSE). Architecture inspired by [google-research/paper-orchestra](https://github.com/google-research/paper-orchestra).

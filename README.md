# ProductOrchestrator

Drop in a **URL**, a **GitHub/Git repository**, a **local codebase**, or a **product spec dossier** — get a structured, multi-perspective release readiness audit straight in your terminal or AI coding agent. **No Streamlit. No extra server. Zero mandatory runtime dependencies** (pure Python 3.10+ stdlib).

Inspired by [google-research/paper-orchestra](https://github.com/google-research/paper-orchestra), ProductOrchestrator replaces research papers with software products and evaluates them across **7 independent stakeholder perspectives** and **5 distinct user archetypes** — with verified standards grounding, cross-perspective deduplication, tension detection, a hard-gated `ReleaseBoardReview` loop, and standalone report exports.

*(CLI & package name: `product-orchestra` · Repository: `ratnam1510/ProductOrchestrator`)*

---

## Quick Start

### Option A — One-command CLI
Install directly from GitHub (zero runtime dependencies):
```bash
pip install git+https://github.com/ratnam1510/ProductOrchestrator.git
```
Or clone locally:
```bash
git clone https://github.com/ratnam1510/ProductOrchestrator.git
cd ProductOrchestrator
```

Pass **any target** straight in:
```bash
product-orchestra https://your-app.com                  # live web / API URL
product-orchestra https://github.com/org/repo            # GitHub / GitLab / Bitbucket repo
product-orchestra .                                      # local codebase
product-orchestra examples/pulseboard_v1                 # structured product dossier
```
*(Without installing: `python3 product_testing_cli.py <target>`.)*

It automatically:
1. Detects the target type (shallow-clones Git repos into a temp directory, runs read-only HTTP probes on live URLs, scans local codebases with secret redaction, or ingests product dossiers).
2. Selects the matching release gate (`ai_agent_product`, `api_platform`, `mobile_web_app`, `beta_eap`, or `ga_launch`).
3. Runs all **7 perspectives + 5 user archetypes** grounded in verified standards (`WCAG 2.2 AA`, `OWASP Top 10 / LLM`, `NIST AI RMF`, `Core Web Vitals`, `Nielsen 10`, `ISO 25010`, `RFC 9457`, `GDPR Art. 17`, `SOC 2`, `Google SRE`, `JTBD / Telemetry`).
4. Prints the executive verdict in your terminal/chat and writes a standalone report bundle (`final_release_report.html`, `final_release_report.md`, `findings.json`, `remediation_plan.md`, `test_matrix.csv`, `issues_export.json`, and vector SVGs under `visuals/`).

### Option B — Use inside your AI agent (no extra API keys)
Point Claude Code, Codex, Antigravity, Cursor, or any skill-aware agent at [SKILL.md](SKILL.md) (or [AGENTS.md](AGENTS.md)), then paste a link or repo in chat:
> "Run product-orchestra on https://github.com/org/repo"

With `--mode handoff`, the framework emits structured prompts for every stage (`test_plan`, `standards`, all 7 perspectives, and `refinement`). Your host agent runs each perspective using its own live browser/codebase tools and merges verified responses back into the final report.

### Option C — Automated LLM mode (`--mode api`)
Supports both **local signed-in agent CLIs** (no API key required) and **API providers** (auto-loads `.env`):

| Provider (`--provider`) | Backend | Auth |
|---|---|---|
| `grok_cli` | Local `grok` CLI | Local signed-in session |
| `claude_cli` | Local `claude` CLI | Local signed-in session |
| `codex_cli` | Local `codex` CLI | Local signed-in session |
| `gemini` | Google Gemini REST API (native JSON + multimodal) | `GEMINI_API_KEY` |
| `openai` | OpenAI Responses / Chat Completions (multimodal) | `OPENAI_API_KEY` |
| `anthropic` | Anthropic Messages API (multimodal) | `ANTHROPIC_API_KEY` |
| `openai_compat` | Ollama / vLLM / any OpenAI-compatible endpoint | `OPENAI_BASE_URL` (+ optional key) |

```bash
# Local CLI session (no API key)
product-orchestra examples/ledgerapi_v2 --mode api --provider grok_cli --model_name grok-4.7

# API key mode (or put keys in .env)
export GEMINI_API_KEY=...
product-orchestra https://github.com/org/repo --mode api --model_name gemini-2.5-pro
```

---

## Multi-Agent Pipeline

```text
Any Target (URL / GitHub link / Local repo / Product dossier)
       │
       ▼
Auto-Collector  ──► repo_scanner (secret redaction) / http_prober / optional Playwright
       │
       ▼
Step 1: TestPlanAgent ──► test_plan.json (REQ-*, FLOW-*, standards & POV plans)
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
  ├── Cross-POV deduplication & corroboration clustering (never merges fallback gaps)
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

### 1. Offline Deterministic Engine — `v1.1` (9 Held-Out Products + 2 Calibration Controls)
Measures the zero-dependency rule-based local engine + autoraters against single-perspective baselines across 5 release gates (`ai_agent_product`, `api_platform`, `mobile_web_app`, `beta_eap`, `ga_launch`). Full report: [benchmarks/results_v1_1/benchmark_report.md](benchmarks/results_v1_1/benchmark_report.md).

| System | Recall | P0 Recall | Precision | F1 | Cite Validity | Board Quality | Gate Acc |
|---|---:|---:|---:|---:|---:|---:|---:|
| `product_orchestra` | **100.0%** | **100.0%** | 58.5% | **0.736** | 100.0% | 8.56/10 | **100.0%** |
| `eng_only` | 29.8% | 35.7% | 71.3% | 0.414 | 100.0% | 5.78/10 | 66.7% |
| `pm_only` | 6.0% | 0.0% | 13.9% | 0.084 | 100.0% | 6.00/10 | 55.6% |
| `naive_checklist` | 0.0% | 0.0% | 0.0% | 0.000 | 0.0% | 3.00/10 | 22.2% |

All 12/12 cases matched expected decisions, including sparse-input control `ctrl_sparse_coffee` → `BLOCK` and verified-minimal control `ctrl_clean_minimal_verified` → `SHIP`. *(Average offline runtime: `16.3 ms`/product.)*

### 2. Live Multi-Agent (`grok-4.7` via `grok_cli`, zero API keys) — `carecopilot_clinic`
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
product-orchestra <target>                      # zero-config shorthand (URL, Git repo, local repo, dossier)
product-orchestra test <target> --json          # JSON output for CI pipelines
product-orchestra test <target> --fail_on_block # exit code 2 when decision == BLOCK
product-orchestra collect --dossier_dir d --repo . --url https://staging.app
product-orchestra init --dir my_dossier         # create structured dossier scaffold
product-orchestra templates                     # list built-in release gates
product-orchestra validate findings.json        # schema + hard gate-invariant check
product-orchestra compare v1/findings.json v2/findings.json
product-orchestra batch --root_dir ./examples --output_dir ./batch_runs
```

Built-in release gates: `ga_launch`, `beta_eap`, `api_platform`, `ai_agent_product`, `mobile_web_app` (or `--template auto`).

Bundled examples & pre-rendered demos:
- [examples/pulseboard_v1/](examples/pulseboard_v1/) (`demo_run/`) — AI-assisted B2B incident triage SaaS
- [examples/ledgerapi_v2/](examples/ledgerapi_v2/) (`demo_ledger_run/`) — Held-out non-AI developer payments API & webhooks

---

## Honest Scope & Limitations

- **Offline vs. live quality review:** On URL/repo targets, `--mode offline` surfaces **real** `repo_scanner`, `http_prober`, and Playwright collector hits (without running canned SaaS keyword rules against JSON metadata) and marks subjective PM/UX/copy perspectives as requiring live review. On handwritten dossiers, it runs deterministic rules. Use `--mode handoff` or `--mode api` for deep PM, UX, user-archetype, and adversarial refuter reasoning.
- **Read-only live probes:** URL collection runs read-only HTTP checks (and optional Playwright snapshots when installed). It does not create accounts, bypass auth/CAPTCHAs, or submit mutating forms.
- **Live CLI latency:** Running 7 full perspectives sequentially through a local CLI session takes ~12–27 minutes per product due to CLI host startup and long outputs; use `--mode handoff` with parallel host subagents for much faster interactive reviews.
- **Deduplication:** Automated suffix/overlap clustering catches direct cross-perspective duplicates but can leave differently phrased findings unmerged.
- **Private audit outputs:** Generated `runs/`, `product_test_runs/`, `batch_runs/`, and `.env` files are gitignored by default so client/staging findings and credentials are never accidentally committed.

---

## Development & Tests

```bash
python3 -m unittest discover -s tests -v
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full design breakdown and mapping to PaperOrchestra.

## License & Attribution

Licensed under the [Apache License 2.0](LICENSE). Architecture inspired by [google-research/paper-orchestra](https://github.com/google-research/paper-orchestra).

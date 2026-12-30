---
name: product-orchestra
description: Run comprehensive multi-perspective product testing (PM, User Cohort of 5 archetypes, UX/Design, Software Engineer, QA/SRE, Security/Privacy, Ops/Growth) directly from a URL, GitHub/Git repo link, local repo, or product dossier — zero extra UI or server needed.
---

# ProductOrchestra Skill

Use this skill whenever the user drops in a **URL**, **GitHub/Git repo link**, **local repo path**, or **product spec/idea** and asks for product testing, QA, launch review, or PM/engineer/user feedback.

## How to Run (Straight Inside Any Agent / Terminal)

No Streamlit, no extra server, no required third-party dependencies (pure Python 3.10+ stdlib).

### Fast One-Command Run (Auto-Detects Target & Gate Template)
```bash
python3 product_testing_cli.py "<URL_OR_GITHUB_LINK_OR_REPO_OR_DOSSIER>"
```
Or if installed (`pip install git+...` / `uvx --from git+...`):
```bash
product-orchestra "<URL_OR_GITHUB_LINK_OR_REPO_OR_DOSSIER>"
```

What this automatically does:
- **GitHub / Git link** → shallow-clones, runs static security/reliability/CI/test scan, builds dossier, picks the right gate template (`ai_agent_product`, `api_platform`, `mobile_web_app`, or `ga_launch`).
- **Live URL** → probes latency (`p50`/`p95`/`p99`), security headers, cookies, CORS, `X-Request-Id`, rate-limit headers, OpenAPI, 404 contract (+ Playwright desktop/mobile screenshots if already installed).
- **Local repo or dossier** → scans or ingests directly.
- Runs all **7 perspectives + 5 user archetypes**, deduplicates cross-POV findings, surfaces trade-off tensions, scores via ensemble `ReleaseBoardReview`, enforces the hard **no-`SHIP`-with-open-P0** invariant, and writes `final_release_report.html` + `final_release_report.md` + `findings.json` + `remediation_plan.md` + `test_matrix.csv`.

### Deep Live Multi-Agent Pass (No Extra API Keys Required!)
When you (the host AI agent) have browser/repo tools in the user's current chat:
1. Run with `--mode handoff`:
   ```bash
   python3 product_testing_cli.py "<TARGET>" --mode handoff --output_dir ./po_run
   ```
2. Read the emitted prompts in `./po_run/handoff_prompts/` (`test_plan_prompt.md`, `standards_prompt.md`, all 7 `<perspective>_prompt.md`, and per-finding `refuter_<ID>_prompt.md`) and execute each perspective + adversarial refuter deeply using your own live inspection/browser tools.
3. Save responses as `*_response.json` inside `./po_run/handoff_prompts/`, then re-run the same command to deduplicate, validate citations, score via `ReleaseBoardReview`, and compile the final report.
4. Present the executive verdict, P0 blockers, P1 conditions, cross-POV tensions, and clickable link to `final_release_report.html` directly in chat.

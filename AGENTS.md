# AGENTS.md — ProductOrchestra

When asked to test or review a product, URL, GitHub repository, local codebase, or PRD with this repo, follow [SKILL.md](SKILL.md):

- Run `product-orchestra "<target>" --mode handoff --out ./po_run` (or `python3 product_testing_cli.py ...`).
- Spawn one fresh subagent per prompt listed in `./po_run/handoff_prompts/AGENT_TASKS.md`, all in parallel. Each one inspects the real code or site with its tools and writes only the requested JSON to its response path.
- Re-run the same command after each batch: personas first, then adversarial refuters, then the report compiles.
- Tag every finding `verified_evidence`, `dossier_gap`, or `hypothesis_needs_verification`. Never invent metrics, quotes, or standard IDs. Never emit `SHIP` with an open `P0`.
- Report the decision, P0/P1 items, the refuter kill list, tensions, and the path to `final_release_report.html` in chat.
- Don't start Streamlit or any other UI server.

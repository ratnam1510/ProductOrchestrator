# AGENTS.md — ProductOrchestra

When asked to test or review a product, URL, GitHub repository, local codebase, or PRD inside this repo (or using this repo as a skill):

- Do **not** spin up Streamlit or any extra UI server.
- Run `product-orchestra "<target>"` (or `python3 product_testing_cli.py "<target>"`) straight in the shell, or use `--mode handoff` to execute all 7 perspectives (`product_manager`, `user` across 5 archetypes, `ux_design`, `engineer`, `qa_sre`, `security_privacy`, `ops_growth`) with your live tools and merge them back into the final report.
- Follow the strict grounding contract in `utils/prompt_utils.py`: tag every finding `verified_evidence`, `dossier_gap`, or `hypothesis_needs_verification`, never invent metrics or quotes, and never emit `SHIP` with open `P0` blockers.
- Report the executive verdict, top P0/P1 items, cross-POV tensions, and path to `final_release_report.html` directly in the user's chat.

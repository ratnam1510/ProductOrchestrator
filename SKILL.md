---
name: product-orchestra
description: Multi-perspective product review of a URL, GitHub/Git repo, local repo, or product spec. Seven reviewer personas (PM, 5 user archetypes, UX, engineer, QA/SRE, security/privacy, ops/growth) run as your subagents, then an adversarial refuter tries to disprove each finding, then a release report is compiled with a hard P0 gate.
---

# ProductOrchestra

Use this when the user gives you a URL, a Git repo link, a local repo, or a product spec and asks for product testing, QA, a launch review, or PM/engineer/user feedback.

You do the reasoning: you spawn the persona and refuter subagents. The CLI only gathers evidence, writes the prompts, merges the answers, and builds the report. It never invents findings.

## Setup (once)

```bash
pip install git+https://github.com/ratnam1510/ProductOrchestrator.git
# or: git clone https://github.com/ratnam1510/ProductOrchestrator.git && cd ProductOrchestrator
#     and use `python3 product_testing_cli.py` in place of `product-orchestra`
```

Pure Python 3.10+ stdlib. No API keys needed in this flow.

## The loop

Use the same command every time:

```bash
product-orchestra "<TARGET>" --mode handoff --out ./po_run
```

1. **Run it.** It clones or scans the target, probes the URL, and writes one prompt per persona. It stops and prints `Waiting on your agent`.
2. **Open `./po_run/handoff_prompts/AGENT_TASKS.md`.** It lists every prompt file and the exact path for its answer. Spawn **one fresh subagent per prompt, all in parallel.** Each subagent:
   - gets the full prompt file as its task,
   - inspects the real product with its own tools before answering (the code is at `./po_run/repo` for Git links, or the given local path; browse the site for URLs),
   - writes only the JSON object the prompt asks for to its response path.
3. **Run the same command again.** Personas are merged and deduplicated, and one refuter prompt is written per finding. `AGENT_TASKS.md` now lists those. Spawn one fresh subagent per refuter prompt. Each refuter's only job is to try to disprove its finding against the real code or site and answer `KILL`, `DOWNGRADE`, or `KEEP`.
4. **Run the same command a third time.** It compiles the report.

Add `--max_reflections 0` to skip the refuter step. Add `--perspectives engineer,security_privacy` to run a subset.

## Report back in chat

Give the decision (`SHIP` / `SHIP_WITH_CONDITIONS` / `BLOCK`), the P0 blockers, the top P1 conditions, the refuter kill list, cross-perspective tensions, and a link to `./po_run/final_release_report.html`.

## Rules for every subagent

- Tag each finding `verified_evidence`, `dossier_gap`, or `hypothesis_needs_verification`.
- Cite evidence as `file:line` and copy a short exact quote into `evidence_quotes`, so refuters see the right part of the file.
- Real problems beyond the 5-finding limit go in `additional_issues`. They appear in the report, so nothing is dropped silently.
- Refuters: an excerpt marked `PARTIAL` is cut. Open the full file before deciding, and never `KILL` over text you couldn't see.
- Never invent metrics, quotes, or standard IDs. Cite only the standard IDs listed in the prompt.
- An open P0 always means `BLOCK`. The CLI enforces this, so there's no point arguing it down.

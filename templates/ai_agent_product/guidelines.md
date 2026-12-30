# AI / LLM / Agentic Product Release Guidelines

## Focus Areas
- Indirect prompt injection, tool-call privilege escalation, sensitive data disclosure / cross-tenant RAG leakage, model training opt-out, hallucination & calibration UX, human-in-the-loop override for irreversible actions, fallback when LLM provider degrades/429s, token/cost runaway protection, offline golden eval regression gates, and latency/streaming perceived responsiveness.
- **BLOCK** on any unmitigated prompt-injection path to privileged actions, cross-tenant RAG leakage, or missing human confirmation on destructive external side effects.

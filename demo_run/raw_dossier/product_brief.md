# Product Brief: PulseBoard AI Incident Triage

## Vision & Target Users
PulseBoard helps B2B SRE and engineering teams ingest noisy alerts (PagerDuty, Datadog, email, webhooks), summarize incidents with an LLM, suggest root causes, and publish customer-facing status-page updates from one workspace.

## Goals & Success Metrics (KPIs)
- Reduce median time-to-triage by 35% in first 30 days.
- Activation KPI: 60% of self-serve workspaces triage first incident within 24 hours.
- AI accuracy target: TBD (no formal numeric precision/recall release gate agreed yet).

## Pricing, Quotas & Packaging
- **Starter:** $49/mo — up to 500 AI-triaged incidents/month.
- **Growth:** $199/mo — up to 5,000 incidents/month; overage pricing TBA.
- Quota warning banners at 80%/100% are deferred to post-GA backlog.

## Enterprise & Buyer Promises
- Marketing draft mentions "SOC 2 ready" and "zero AI model training", though Trust Center page and self-serve full workspace export are not yet published.
- Event tracking taxonomy for `ai_override_clicked` and `quota_limit_hit` is pending review.

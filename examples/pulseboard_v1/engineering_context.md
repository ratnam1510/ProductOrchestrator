# Engineering Context: PulseBoard AI

## Architecture
- FastAPI backend, PostgreSQL (shared DB, application-level `tenant_id` filters — no RLS enabled yet), Redis job queue, React/TypeScript frontend.
- External LLM calls synthesize summaries and severity from raw alert/email/webhook text interpolated directly into the prompt template.
- Outbound custom webhooks POST directly to customer-supplied URLs via `httpx.AsyncClient` without egress IP blocklist or redirect validation.

## Reliability, SLOs & Rollback
- Target SLO: API p95 < 400ms, ingestion 99.9% availability.
- Inbound webhook endpoint inserts a new incident row on every POST (no `Idempotency-Key` or unique constraint on `(tenant_id, external_event_id)`).
- LLM calls have no circuit breaker and default 60s timeout; malformed JSON currently raises HTTP 500.
- Staging rollback drill and on-call runbook are not yet completed; no automated offline AI eval suite in CI.
- Pagination uses offset/limit; timestamps normalized inconsistently on CSV exports.

## Security, Privacy & Observability
- Session JWT TTL is 7 days with no server-side revocation list when removing a workspace member.
- Application logs currently dump full raw webhook payloads (including possible customer emails and tokens).
- Error responses vary across routes (plain text vs `{error: ...}`) and omit `X-Request-Id`.
- Support diagnostics: no webhook delivery-log panel in UI yet; docs FAQ pending.

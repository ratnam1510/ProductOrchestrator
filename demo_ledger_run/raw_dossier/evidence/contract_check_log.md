# API Contract Check Log (Staging)

- `POST /v2/payouts` returned duplicate payout ID when two concurrent retries arrived without `Idempotency-Key` header check enabled.
- `GET /v2/accounts/9999` returned HTTP 404 plain text body without `X-Request-Id` header.
- `POST /v2/webhooks/test` allowed redirect check to internal loopback address during QA probe.

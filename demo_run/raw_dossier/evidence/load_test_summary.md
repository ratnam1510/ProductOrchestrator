# Load Test Summary (Staging, 2026-12-20)

- Test profile: 120 RPS sustained for 15 minutes (2x expected launch peak).
- Results:
  - `POST /webhooks/ingest`: p50 = 180ms, **p95 = 1,420ms**, **p99 = 3,180ms** (exceeds 400ms SLO).
  - Observed 3.4% HTTP 500 errors due to upstream LLM timeouts and malformed JSON responses.
  - Observed 18 duplicate incidents created from 60 retried webhook deliveries under concurrent load.
  - DB connection pool hit 100% saturation at minute 9.

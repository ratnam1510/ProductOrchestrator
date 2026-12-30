# Engineering Context: LedgerAPI v2

- Go/PostgreSQL backend with cursor pagination and UTC timestamps.
- HMAC-SHA256 webhook signatures enabled; egress SSRF IP deny-list pending security sign-off.
- Load test pending for 2x peak batch settlement window; runbook draft complete, rollback drill scheduled next week.

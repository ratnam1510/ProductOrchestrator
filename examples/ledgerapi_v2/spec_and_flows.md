# Specification & Flows: LedgerAPI v2

## Requirements
- **REQ-01 (MUST):** Enforce strict `Idempotency-Key` support across all mutating payout endpoints.
- **REQ-02 (MUST):** Return uniform RFC 9457 `application/problem+json` errors with `X-Request-Id` and `Retry-After` on 429s.
- **REQ-03 (MUST):** Enforce API key workspace scoping and RBAC across accounts, exports, and webhook registrations.
- **REQ-04:** Provide self-serve CSV/JSON reconciliation exports and GDPR erasure workflows for sub-merchants.

## Critical Journeys
- **FLOW-01:** Developer sandbox signup, API key generation, and first test payout.
- **FLOW-02:** High-volume batch reconciliation export and webhook signature verification.
- **FLOW-03:** Dispute reversal, admin key revocation, and rate-limit recovery.

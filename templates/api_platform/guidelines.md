# Developer API / SDK / Platform Release Guidelines

## Focus Areas
- Backwards compatibility, versioning, deprecation policy, idempotency keys, webhook signatures, rate-limiting headers, machine-readable errors (RFC 9457), pagination, OpenAPI/schema accuracy, SDK ergonomics, auth scoping, and tenant isolation.
- **BLOCK** on any breaking schema change without version bump, missing authz/tenant check, or non-idempotent mutating endpoint lacking retry safety.

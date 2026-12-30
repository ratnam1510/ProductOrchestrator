# PulseBoard AI Incident Triage — Prioritized Remediation Plan

**Current Gate Decision:** `BLOCK`

## Wave 0 — Immediate Release Blockers (Must Fix Before Any Launch) (3)

- [ ] **`ENG-01`** (Backend, Effort `M`): **Non-idempotent webhook/mutation ingestion risks duplicate records & race conditions**
  - Action: Enforce unique constraint on `(tenant_id, source, external_event_id)` plus `Idempotency-Key` support and atomic state transitions.
  - Exit Test: Parallel pytest/integration test firing 10 identical concurrent POSTs and asserting row_count == 1.
- [ ] **`SEC-01`** (Security, Effort `M`): **Cross-tenant isolation & RBAC authorization unverified on list/search/export/AI paths**
  - Action: Enforce tenant scoping at repository/RLS layer, centralize RBAC middleware, and block GA on passing isolation suite.
  - Exit Test: Mandatory CI pytest matrix testing every route with {Admin A, Viewer A, Admin B, Unauth}.
- [ ] **`SEC-02`** (Security, Effort `M`): **Untrusted inbound payloads feed directly into LLM triage/tool prompts without isolation**
  - Action: Separate untrusted data channels, apply deterministic output schemas, strip secrets from context, and require human confirmation for external writes.
  - Exit Test: Automated red-team prompt-injection suite asserting zero unauthorized tool calls or severity overrides.

## Wave 1 — Pre-GA / Within 14 Days (Owners & Workarounds Required) (13)

- [ ] **`ENG-02`** (Backend, Effort `M`): **Upstream LLM/third-party timeouts & malformed outputs lack bounded fallback path**
  - Action: Wrap external calls with timeout + exponential backoff + schema validation + deterministic non-AI fallback queue.
  - Exit Test: Integration fault-injection tests asserting graceful fallback under 429/503/timeout/invalid JSON.
- [ ] **`PM-02`** (PM, Effort `M`): **New-workspace empty state lacks guided Time-to-First-Value path**
  - Action: Ship an interactive sample-data mode and concise 3-step onboarding checklist with progress indicator.
  - Exit Test: Track `signup_completed -> first_value_reached` funnel event; Playwright test on fresh empty tenant.
- [ ] **`USR-01`** (Design, Effort `S`): **[First-Time Novice] Internal jargon and unguided setup stall first session**
  - Action: Rewrite setup copy in plain language, add concise helper text, and default to recommended presets.
  - Exit Test: 5-minute unmoderated first-click test checklist; copy lint gate for unexplained acronyms.
- [ ] **`PM-01`** (PM, Effort `S`): **Opaque pricing overage behavior and missing soft quota warnings**
  - Action: Define explicit 80%/100% alerts, non-destructive soft caps for active workflows, and transparent pricing copy before GA.
  - Exit Test: Playwright E2E seeding workspace at 80%/100% quota asserting banner, upgrade CTA, and preserved draft state.
- [ ] **`QA-01`** (SRE, Effort `M`): **Tail latency (p95/p99) and concurrency saturation exceed release SLO target**
  - Action: Add DB indexes/caching/read-replicas as profiled, tune pool sizes, apply backpressure, and gate CI/release on k6 thresholds.
  - Exit Test: Scheduled k6 load test asserting p95 < SLO target and 5xx rate < 0.5% at 2x peak.
- [ ] **`QA-02`** (SRE, Effort `S`): **Missing burn-rate alerts, on-call runbook, or rehearsed rollback procedure**
  - Action: Author concise runbooks for top 5 failure modes, wire burn-rate alerts, and rehearse staging rollback before GA.
  - Exit Test: Automated staging canary rollback check + quarterly backup restore verification job.
- [ ] **`SEC-03`** (Security, Effort `M`): **Custom webhook/URL targets and public ingest endpoints lack SSRF & abuse controls**
  - Action: Add egress IP deny-list resolver, HMAC+timestamp verification (<=5 min skew), and per-tenant token-bucket rate limits.
  - Exit Test: Security tests verifying metadata-IP rejection (incl. 302 redirect), replay rejection, and 429 `Retry-After` header.
- [ ] **`SEC-04`** (Security, Effort `M`): **GDPR/CCPA deletion propagation, retention windows & log PII scrubbing unverified**
  - Action: Deploy log/telemetry PII scrubbing middleware, document retention TTLs, and test end-to-end deletion cascade.
  - Exit Test: CI test injecting canary secret/PII strings and asserting zero occurrences in captured logs/traces.
- [ ] **`SEC-05`** (Security, Effort `S`): **Session revocation, MFA/SSO enforcement, and sensitive-action step-up need verification**
  - Action: Shorten access-token TTL with server-side revocation check, enforce secure cookies, and add auth-revocation E2E test.
  - Exit Test: Integration test revoking membership/API key and asserting subsequent requests immediately return 401/403.
- [ ] **`USR-03`** (PM, Effort `S`): **[Skeptical Buyer] Unclear data-export, SOC 2 posture, and AI training opt-out proof**
  - Action: Publish a concise Security & Privacy trust page, verify AI vendor zero-retention terms, and ship self-serve workspace export.
  - Exit Test: Verify export endpoint outputs complete workspace archive; checklist gate for trust-page copy.
- [ ] **`USR-04`** (Frontend, Effort `M`): **[Accessibility User] Keyboard focus traps, missing ARIA names, or obscured focus rings**
  - Action: Enforce accessible dialog primitives, add `aria-label`/`aria-live` on icon buttons and async toasts, and add axe to CI.
  - Exit Test: Playwright + `@axe-core/playwright` failing CI on any serious/critical WCAG 2.2 AA violation.
- [ ] **`USR-05`** (Frontend, Effort `M`): **[Mobile / Low-Bandwidth] Viewport overflow, small touch targets, and lost drafts offline**
  - Action: Add responsive card/stack layout for tables, enforce min touch-target sizing, and persist in-progress drafts in `localStorage`/session.
  - Exit Test: Playwright mobile viewport suite asserting `scrollWidth <= clientWidth` and offline draft survival.
- [ ] **`UX-01`** (Design, Effort `S`): **Irreversible delete/publish actions lack preview, confirmation, or undo window**
  - Action: Add confirmation modal naming exact impact scope, soft-delete with 30-day restore where applicable, and 5–10s undo toast.
  - Exit Test: Playwright test asserting destructive button requires explicit confirm and cancel leaves state unchanged.

## Wave 2 — Fast Follow (30-Day Hardening Sprint) (10)

- [ ] **`ENG-03`** (Backend, Effort `S`): **Inconsistent API error responses lack correlation IDs and standard problem details**
  - Action: Adopt a shared RFC 9457 exception middleware generating/propagating `X-Request-Id` across API, logs, and client UI.
  - Exit Test: OpenAPI contract test validating 4xx/5xx payloads and `X-Request-Id` header across every route.
- [ ] **`ENG-04`** (Backend, Effort `S`): **Unbounded payloads, pagination limits, and timezone/DST edge cases unverified**
  - Action: Enforce max body limits, cursor-based pagination, strict UTC timestamps in DB, and fuzz boundary test cases.
  - Exit Test: Parameterized pytest boundary matrix covering empty/max/unicode/DST/pagination edge cases.
- [ ] **`OPS-01`** (Ops, Effort `S`): **Missing webhook/integration diagnostics increases Day-1 support ticket volume**
  - Action: Ship an integration delivery-log panel, 'Send test event' button, and targeted troubleshooting doc links.
  - Exit Test: E2E test simulating failed webhook delivery and asserting visible failure status + retry button.
- [ ] **`OPS-02`** (Ops, Effort `XS`): **Incomplete release notes, support macros, and customer migration/rollback comms**
  - Action: Finalize launch FAQ, known-limitations note, support escalation tree, and in-app feedback capture channel.
  - Exit Test: Automated link checker across docs/help URLs + pre-launch checklist sign-off.
- [ ] **`PM-03`** (PM, Effort `M`): **AI automation success metrics lack human-override and accuracy targets**
  - Action: Add measurable eval release gates, show rationale/confidence inline, and track override rate as a north-star quality KPI.
  - Exit Test: Golden eval dataset CI gate asserting >=target precision/groundedness and logging `ai_override_clicked` events.
- [ ] **`PM-04`** (PM, Effort `S`): **Missing end-to-end event taxonomy linking launch KPIs to feature flags**
  - Action: Publish a minimal tracking plan for activation, core workflow completion, errors, and AI override rate; verify in staging.
  - Exit Test: Automated event-schema assertion verifying required properties fire during Playwright smoke suite.
- [ ] **`QA-03`** (SRE, Effort `M`): **No automated golden-set eval suite guarding prompt/model updates**
  - Action: Build a 100+ case golden eval set covering core + adversarial cases and block prompt/model deploys on >2% regression.
  - Exit Test: CI eval workflow checking JSON validity >=99.5%, accuracy >=baseline, and injection pass rate == 100%.
- [ ] **`USR-02`** (Frontend, Effort `M`): **[Power User] Missing bulk actions, keyboard shortcuts, and saved filter views**
  - Action: Add URL-synced filters, multi-select bulk status/assignee actions, and core keyboard shortcuts (`j/k`, `a`, `e`, `/`).
  - Exit Test: Playwright test asserting bulk update of 20 items and URL filter persistence after reload.
- [ ] **`UX-02`** (Design, Effort `S`): **Generic error states expose raw HTTP codes without actionable recovery**
  - Action: Standardize an error-mapping layer over RFC 9457 problem details with friendly copy, retry CTA, and correlation ID.
  - Exit Test: Playwright network-intercept tests asserting friendly copy + intact form input on 429/500/timeout.
- [ ] **`UX-03`** (Design, Effort `S`): **Color contrast in dark/status badges and CLS during async loads need verification**
  - Action: Reserve fixed dimensions with skeletons for async panels and update token palette to guarantee >=4.5:1 contrast.
  - Exit Test: Lighthouse CI asserting CLS <= 0.1 and axe color-contrast passing across light and dark modes.

## Wave 3 — Polish & Continuous Improvement Backlog (1)

- [ ] **`OPS-03`** (Ops, Effort `XS`): **In-product feedback widget and activation drop-off alerts not specified**
  - Action: Add lightweight inline feedback capture on AI outputs and wire automated daily activation-drop alerts.
  - Exit Test: Verify `feedback_submitted` event includes surface, correlation_id, and rating without PII.

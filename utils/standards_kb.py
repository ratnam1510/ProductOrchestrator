# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Verified authoritative standards & benchmarks knowledge base.

Analogous to PaperOrchestra's Semantic Scholar-verified `citation_map.json`,
this curated bank provides stable, grounded standard IDs so agents never
hallucinate compliance clauses, heuristic numbers, or security controls.
"""

from __future__ import annotations

from typing import Any, Dict, List

STANDARDS_KB: Dict[str, Dict[str, Any]] = {
    # --- Usability & UX (Nielsen Norman Group) ---
    "NNH-01": {
        "id": "NNH-01",
        "framework": "Nielsen 10 Usability Heuristics",
        "title": "Visibility of System Status",
        "criteria": "Keep users informed about what is going on through timely, appropriate feedback (loading, progress, async job status, save state).",
        "perspectives": ["ux_design", "user", "product_manager"],
        "keywords": ["loading", "spinner", "progress", "status", "async", "save", "feedback", "streaming"],
        "url": "https://www.nngroup.com/articles/ten-usability-heuristics/",
        "severity_floor": "P2",
    },
    "NNH-02": {
        "id": "NNH-02",
        "framework": "Nielsen 10 Usability Heuristics",
        "title": "Match Between System and the Real World",
        "criteria": "Use words, phrases, and concepts familiar to target users rather than internal jargon or raw backend codes.",
        "perspectives": ["ux_design", "user", "product_manager"],
        "keywords": ["copy", "jargon", "label", "onboarding", "empty state", "terminology", "clarity"],
        "url": "https://www.nngroup.com/articles/ten-usability-heuristics/",
        "severity_floor": "P2",
    },
    "NNH-03": {
        "id": "NNH-03",
        "framework": "Nielsen 10 Usability Heuristics",
        "title": "User Control and Freedom",
        "criteria": "Provide clear emergency exits, undo/redo, cancel, confirm-before-destructive-action, and painless rollback.",
        "perspectives": ["ux_design", "user", "engineer"],
        "keywords": ["undo", "cancel", "delete", "destructive", "back", "exit", "confirm", "rollback"],
        "url": "https://www.nngroup.com/articles/ten-usability-heuristics/",
        "severity_floor": "P1",
    },
    "NNH-05": {
        "id": "NNH-05",
        "framework": "Nielsen 10 Usability Heuristics",
        "title": "Error Prevention",
        "criteria": "Prevent problems before they occur via validation, constraints, safe defaults, and clear previews before irreversible actions.",
        "perspectives": ["ux_design", "user", "engineer", "qa_sre"],
        "keywords": ["validation", "prevent", "default", "irreversible", "form", "edge case", "duplicate"],
        "url": "https://www.nngroup.com/articles/ten-usability-heuristics/",
        "severity_floor": "P1",
    },
    "NNH-09": {
        "id": "NNH-09",
        "framework": "Nielsen 10 Usability Heuristics",
        "title": "Help Users Recognize, Diagnose, and Recover from Errors",
        "criteria": "Error messages must be plain-language, pinpoint the problem, and constructively suggest a recovery action.",
        "perspectives": ["ux_design", "user", "ops_growth", "engineer"],
        "keywords": ["error", "recovery", "500", "400", "message", "support", "troubleshoot", "retry"],
        "url": "https://www.nngroup.com/articles/ten-usability-heuristics/",
        "severity_floor": "P1",
    },
    "NNH-10": {
        "id": "NNH-10",
        "framework": "Nielsen 10 Usability Heuristics",
        "title": "Help and Documentation",
        "criteria": "Even when UI is intuitive, concise searchable help, contextual tooltips, and quick-start guides must exist for complex flows.",
        "perspectives": ["ux_design", "ops_growth", "user", "product_manager"],
        "keywords": ["docs", "documentation", "help", "tooltip", "guide", "onboarding", "faq"],
        "url": "https://www.nngroup.com/articles/ten-usability-heuristics/",
        "severity_floor": "P3",
    },
    # --- Accessibility (WCAG 2.2) ---
    "WCAG-1.4.3": {
        "id": "WCAG-1.4.3",
        "framework": "WCAG 2.2 AA",
        "title": "Contrast (Minimum)",
        "criteria": "Text and images of text maintain at least 4.5:1 contrast ratio (3:1 for large text >=18pt/14pt bold).",
        "perspectives": ["ux_design", "user"],
        "keywords": ["contrast", "color", "accessibility", "a11y", "dark mode", "theme", "readability"],
        "url": "https://www.w3.org/TR/WCAG22/#contrast-minimum",
        "severity_floor": "P1",
    },
    "WCAG-2.1.1": {
        "id": "WCAG-2.1.1",
        "framework": "WCAG 2.2 AA",
        "title": "Keyboard Accessible",
        "criteria": "All functionality is operable through a keyboard interface with visible focus indicators and no keyboard traps.",
        "perspectives": ["ux_design", "user", "qa_sre"],
        "keywords": ["keyboard", "focus", "tab", "shortcut", "accessibility", "a11y", "modal", "trap"],
        "url": "https://www.w3.org/TR/WCAG22/#keyboard",
        "severity_floor": "P1",
    },
    "WCAG-2.4.11": {
        "id": "WCAG-2.4.11",
        "framework": "WCAG 2.2 AA",
        "title": "Focus Not Obscured (Minimum)",
        "criteria": "When a UI component receives keyboard focus, it is not entirely hidden by sticky headers, banners, or overlays.",
        "perspectives": ["ux_design", "user"],
        "keywords": ["focus", "sticky", "banner", "modal", "overlay", "accessibility", "a11y"],
        "url": "https://www.w3.org/TR/WCAG22/#focus-not-obscured-minimum",
        "severity_floor": "P2",
    },
    "WCAG-2.5.8": {
        "id": "WCAG-2.5.8",
        "framework": "WCAG 2.2 AA",
        "title": "Target Size (Minimum)",
        "criteria": "Interactive pointer targets are at least 24x24 CSS px (44x44 px recommended on touch/mobile).",
        "perspectives": ["ux_design", "user"],
        "keywords": ["mobile", "touch", "tap", "button", "viewport", "target", "a11y", "responsive"],
        "url": "https://www.w3.org/TR/WCAG22/#target-size-minimum",
        "severity_floor": "P2",
    },
    "WCAG-4.1.2": {
        "id": "WCAG-4.1.2",
        "framework": "WCAG 2.2 AA",
        "title": "Name, Role, Value",
        "criteria": "All UI components expose accessible names, semantic roles, and dynamic state updates (ARIA) for assistive technologies.",
        "perspectives": ["ux_design", "user", "engineer"],
        "keywords": ["aria", "screen reader", "label", "role", "accessibility", "a11y", "voiceover"],
        "url": "https://www.w3.org/TR/WCAG22/#name-role-value",
        "severity_floor": "P1",
    },
    # --- Performance (Core Web Vitals) ---
    "CWV-LCP": {
        "id": "CWV-LCP",
        "framework": "Core Web Vitals",
        "title": "Largest Contentful Paint (<= 2.5s Good)",
        "criteria": "Main content renders within 2.5 seconds at p75 across real mobile and desktop connections.",
        "perspectives": ["engineer", "qa_sre", "user", "ux_design"],
        "keywords": ["lcp", "latency", "load", "slow", "performance", "mobile", "bandwidth", "p75"],
        "url": "https://web.dev/articles/vitals",
        "severity_floor": "P2",
    },
    "CWV-INP": {
        "id": "CWV-INP",
        "framework": "Core Web Vitals",
        "title": "Interaction to Next Paint (<= 200ms Good)",
        "criteria": "Interactive inputs respond visually within 200ms at p75 under realistic load.",
        "perspectives": ["engineer", "qa_sre", "user"],
        "keywords": ["inp", "lag", "freeze", "responsiveness", "latency", "p95", "p99", "performance"],
        "url": "https://web.dev/articles/vitals",
        "severity_floor": "P2",
    },
    "CWV-CLS": {
        "id": "CWV-CLS",
        "framework": "Core Web Vitals",
        "title": "Cumulative Layout Shift (<= 0.1 Good)",
        "criteria": "Visual layout remains stable during loading without unexpected jumps causing misclicks.",
        "perspectives": ["ux_design", "user", "qa_sre"],
        "keywords": ["cls", "shift", "jump", "layout", "skeleton", "responsive", "mobile"],
        "url": "https://web.dev/articles/vitals",
        "severity_floor": "P2",
    },
    # --- Security (OWASP Top 10 & ASVS) ---
    "OWASP-A01": {
        "id": "OWASP-A01",
        "framework": "OWASP Top 10 (2021)",
        "title": "Broken Access Control (RBAC / IDOR / Multi-Tenancy)",
        "criteria": "Enforce server-side authorization and tenant isolation on every resource read, write, list, and webhook action.",
        "perspectives": ["security_privacy", "engineer", "qa_sre"],
        "keywords": ["authz", "rbac", "tenant", "idor", "permission", "role", "admin", "access", "workspace"],
        "url": "https://owasp.org/Top10/A01_2021-Broken_Access_Control/",
        "severity_floor": "P0",
    },
    "OWASP-A02": {
        "id": "OWASP-A02",
        "framework": "OWASP Top 10 (2021)",
        "title": "Cryptographic Failures & Secret Hygiene",
        "criteria": "Protect sensitive data in transit (TLS 1.2+) and at rest; never log tokens, keys, or unencrypted PII.",
        "perspectives": ["security_privacy", "engineer"],
        "keywords": ["encrypt", "secret", "token", "key", "tls", "pii", "credential", "log", "hash"],
        "url": "https://owasp.org/Top10/A02_2021-Cryptographic_Failures/",
        "severity_floor": "P0",
    },
    "OWASP-A03": {
        "id": "OWASP-A03",
        "framework": "OWASP Top 10 (2021)",
        "title": "Injection (SQLi / XSS / Command / SSRF)",
        "criteria": "Parameterize queries, encode outputs, validate URLs/webhooks against SSRF, and sanitize untrusted markdown/HTML.",
        "perspectives": ["security_privacy", "engineer"],
        "keywords": ["injection", "xss", "sql", "ssrf", "webhook", "sanitize", "markdown", "html", "input"],
        "url": "https://owasp.org/Top10/A03_2021-Injection/",
        "severity_floor": "P0",
    },
    "OWASP-A04": {
        "id": "OWASP-A04",
        "framework": "OWASP Top 10 (2021)",
        "title": "Insecure Design & Abuse / Rate Limiting",
        "criteria": "Design explicit rate limits, quotas, replay protection, and circuit breakers against enumeration, scraping, and cost DoS.",
        "perspectives": ["security_privacy", "engineer", "qa_sre", "product_manager"],
        "keywords": ["rate limit", "quota", "429", "abuse", "dos", "replay", "spam", "throttle", "cost"],
        "url": "https://owasp.org/Top10/A04_2021-Insecure_Design/",
        "severity_floor": "P1",
    },
    "OWASP-A07": {
        "id": "OWASP-A07",
        "framework": "OWASP Top 10 (2021)",
        "title": "Identification and Authentication Failures",
        "criteria": "Support secure session expiry/revocation, SSO/MFA readiness, brute-force protection, and safe password reset.",
        "perspectives": ["security_privacy", "engineer", "user"],
        "keywords": ["auth", "login", "sso", "mfa", "session", "jwt", "oauth", "logout", "password"],
        "url": "https://owasp.org/Top10/A07_2021-Identification_and_Authentication_Failures/",
        "severity_floor": "P0",
    },
    "OWASP-A09": {
        "id": "OWASP-A09",
        "framework": "OWASP Top 10 (2021)",
        "title": "Security Logging and Monitoring Failures",
        "criteria": "Emit tamper-evident audit logs for auth, permission changes, exports, and admin actions with alerting on anomalies.",
        "perspectives": ["security_privacy", "ops_growth", "qa_sre", "engineer"],
        "keywords": ["audit", "log", "alert", "monitor", "trace", "siem", "observability", "telemetry"],
        "url": "https://owasp.org/Top10/A09_2021-Security_Logging_and_Monitoring_Failures/",
        "severity_floor": "P1",
    },
    # --- AI / LLM Safety & Quality ---
    "OWASP-LLM01": {
        "id": "OWASP-LLM01",
        "framework": "OWASP Top 10 for LLM Apps",
        "title": "Prompt Injection & Indirect Context Manipulation",
        "criteria": "Isolate untrusted user/external text (tickets, emails, webhooks) from privileged system instructions and tool execution.",
        "perspectives": ["security_privacy", "engineer", "qa_sre"],
        "keywords": ["ai", "llm", "prompt", "injection", "agent", "tool", "triage", "summary", "model"],
        "url": "https://genai.owasp.org/llmrisk/llm01-prompt-injection/",
        "severity_floor": "P0",
    },
    "OWASP-LLM06": {
        "id": "OWASP-LLM06",
        "framework": "OWASP Top 10 for LLM Apps",
        "title": "Sensitive Information Disclosure in Model Outputs",
        "criteria": "Prevent cross-tenant RAG leakage, PII echoing, and unauthorized model training on customer data.",
        "perspectives": ["security_privacy", "product_manager", "engineer"],
        "keywords": ["ai", "llm", "rag", "pii", "training", "retention", "leak", "privacy", "model"],
        "url": "https://genai.owasp.org/llmrisk/llm06-sensitive-information-disclosure/",
        "severity_floor": "P0",
    },
    "NIST-AI-RMF": {
        "id": "NIST-AI-RMF",
        "framework": "NIST AI RMF 1.0",
        "title": "Trustworthy AI: Transparency, Calibration & Human Oversight",
        "criteria": "Expose uncertainty/confidence, enable human override before high-impact automated actions, and track hallucination/eval drift.",
        "perspectives": ["product_manager", "ux_design", "qa_sre", "security_privacy"],
        "keywords": ["ai", "llm", "confidence", "hallucination", "override", "eval", "human-in-the-loop", "triage"],
        "url": "https://www.nist.gov/itl/ai-risk-management-framework",
        "severity_floor": "P1",
    },
    # --- Privacy & Compliance ---
    "GDPR-ART17": {
        "id": "GDPR-ART17",
        "framework": "GDPR / CCPA Privacy",
        "title": "Right to Erasure, Export & Data Retention",
        "criteria": "Document retention windows and execute verifiable deletion/export across primary DBs, backups, logs, and AI vendors.",
        "perspectives": ["security_privacy", "product_manager", "ops_growth"],
        "keywords": ["gdpr", "ccpa", "delete", "retention", "export", "privacy", "dsar", "soc2", "compliance"],
        "url": "https://gdpr-info.eu/art-17-gdpr/",
        "severity_floor": "P1",
    },
    "SOC2-CC6": {
        "id": "SOC2-CC6",
        "framework": "SOC 2 Trust Services Criteria",
        "title": "Logical Access, Change Management & Subprocessor Controls",
        "criteria": "Maintain RBAC reviews, change approvals, vendor/subprocessor disclosures, and incident response playbooks.",
        "perspectives": ["security_privacy", "ops_growth", "product_manager"],
        "keywords": ["soc2", "enterprise", "subprocessor", "dpa", "procurement", "buyer", "compliance", "audit"],
        "url": "https://www.aicpa-cima.com/",
        "severity_floor": "P1",
    },
    # --- Software Quality & SRE ---
    "ISO25010-REL": {
        "id": "ISO25010-REL",
        "framework": "ISO/IEC 25010",
        "title": "Reliability: Fault Tolerance, Recoverability & Maturity",
        "criteria": "System degrades gracefully under partial outages, retries safely with backoff/idempotency, and recovers cleanly.",
        "perspectives": ["engineer", "qa_sre"],
        "keywords": ["idempotent", "retry", "timeout", "fallback", "outage", "recovery", "race", "sla", "slo", "backup"],
        "url": "https://iso25000.com/index.php/en/iso-25000-standards/iso-25010",
        "severity_floor": "P1",
    },
    "ISO25010-FUNC": {
        "id": "ISO25010-FUNC",
        "framework": "ISO/IEC 25010",
        "title": "Functional Suitability: Completeness & Correctness",
        "criteria": "All specified requirements, boundary conditions, and acceptance criteria operate accurately across documented flows.",
        "perspectives": ["engineer", "qa_sre", "product_manager"],
        "keywords": ["requirement", "acceptance", "spec", "boundary", "edge", "correctness", "contract", "schema"],
        "url": "https://iso25000.com/index.php/en/iso-25000-standards/iso-25010",
        "severity_floor": "P1",
    },
    "RFC-9457": {
        "id": "RFC-9457",
        "framework": "RFC 9457 / API Contracts",
        "title": "Problem Details for HTTP APIs & Idempotency",
        "criteria": "Return consistent machine-readable errors, stable status codes, correlation IDs, and versioning/deprecation contracts.",
        "perspectives": ["engineer", "qa_sre", "ops_growth"],
        "keywords": ["api", "http", "json", "schema", "webhook", "version", "correlation", "500", "429", "error"],
        "url": "https://www.rfc-editor.org/rfc/rfc9457",
        "severity_floor": "P2",
    },
    "SRE-SLO": {
        "id": "SRE-SLO",
        "framework": "Google SRE Workbook",
        "title": "SLIs, SLOs, Error Budgets & Runbooks",
        "criteria": "Define measurable SLIs/SLOs, burn-rate alerts, on-call runbooks, rollback procedures, and rollback time targets.",
        "perspectives": ["qa_sre", "ops_growth", "engineer"],
        "keywords": ["slo", "sla", "sli", "alert", "runbook", "rollback", "feature flag", "incident", "on-call", "rto", "rpo"],
        "url": "https://sre.google/workbook/table-of-contents/",
        "severity_floor": "P1",
    },
    # --- Product Management & Growth ---
    "PM-JTBD": {
        "id": "PM-JTBD",
        "framework": "Product Strategy & JTBD",
        "title": "Value Proposition, Activation & Time-to-First-Value",
        "criteria": "Users reach the core 'aha moment' quickly with unambiguous positioning, pricing transparency, and measurable activation.",
        "perspectives": ["product_manager", "user", "ops_growth"],
        "keywords": ["onboarding", "activation", "aha", "pricing", "plan", "trial", "value", "jtbd", "funnel", "conversion"],
        "url": "https://www.intercom.com/resources/books/intercom-jobs-to-be-done",
        "severity_floor": "P1",
    },
    "PM-TELEMETRY": {
        "id": "PM-TELEMETRY",
        "framework": "Product Analytics & Experimentation",
        "title": "Instrumentation, Event Taxonomy & Kill-Switch Readiness",
        "criteria": "Every critical funnel step, error state, and feature flag emits clean, documented events tied to release success KPIs.",
        "perspectives": ["product_manager", "ops_growth", "engineer"],
        "keywords": ["metric", "kpi", "analytics", "event", "funnel", "experiment", "a/b", "telemetry", "tracking", "north star"],
        "url": "https://amplitude.com/blog/event-tracking-plan",
        "severity_floor": "P2",
    },
}


def select_standards_for_dossier(
    dossier_text: str,
    template_id: str = "ga_launch",
) -> Dict[str, Dict[str, Any]]:
    """Select and score relevant verified standards from STANDARDS_KB."""
    text_lower = dossier_text.lower()
    selected: Dict[str, Dict[str, Any]] = {}
    for sid, entry in STANDARDS_KB.items():
        hits = [kw for kw in entry["keywords"] if kw in text_lower]
        always_include = sid in {
            "NNH-01",
            "NNH-09",
            "WCAG-2.1.1",
            "OWASP-A01",
            "ISO25010-FUNC",
            "ISO25010-REL",
            "SRE-SLO",
            "PM-JTBD",
            "PM-TELEMETRY",
        }
        ai_template = template_id == "ai_agent_product" and sid.startswith(
            ("OWASP-LLM", "NIST-AI")
        )
        api_template = template_id == "api_platform" and sid in {"RFC-9457", "OWASP-A04"}
        if always_include or ai_template or api_template or len(hits) >= 1:
            enriched = dict(entry)
            enriched["matched_keywords"] = hits
            enriched["relevance_score"] = round(
                min(1.0, (0.35 if always_include or ai_template or api_template else 0.2) + 0.15 * len(hits)),
                2,
            )
            enriched["verified"] = True
            selected[sid] = enriched
    return selected


def get_standards_for_perspective(
    standards_map: Dict[str, Dict[str, Any]],
    perspective: str,
) -> List[Dict[str, Any]]:
    return [
        entry
        for entry in standards_map.values()
        if perspective in entry.get("perspectives", [])
    ]

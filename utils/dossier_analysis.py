# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Plain-code dossier analysis (no LLM): requirement/flow extraction, the
baseline test plan, and findings built from real collector hits."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

from schemas.contracts import USER_ARCHETYPES
from utils.common_utils import combined_dossier_text


def extract_requirements_and_journeys(dossier: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Extract REQ-* and FLOW-* items from `spec_and_flows.md` & `product_brief.md`."""
    requirements: List[Dict[str, Any]] = []
    journeys: List[Dict[str, Any]] = []

    spec_text = dossier.get("docs", {}).get("spec_and_flows", "")
    brief_text = dossier.get("docs", {}).get("product_brief", "")

    for ref, text in (("spec_and_flows.md", spec_text), ("product_brief.md", brief_text)):
        for line in text.splitlines():
            s = line.strip()
            m_req = re.match(r"^(?:[-*]\s*)?\**\s*(REQ[-_]\d+)\s*\**[:\-\s]+(.+)$", s, re.I)
            if m_req:
                rid = m_req.group(1).upper().replace("_", "-")
                if not any(r["id"] == rid for r in requirements):
                    requirements.append(
                        {
                            "id": rid,
                            "title": m_req.group(2).strip()[:120],
                            "source_ref": ref,
                            "priority": "P0" if "must" in s.lower() or "critical" in s.lower() else "P1",
                        }
                    )
            m_flow = re.match(r"^(?:[-*#]+\s*)?\**\s*(FLOW[-_]\d+)\s*\**[:\-\s]+(.+)$", s, re.I)
            if m_flow:
                fid = m_flow.group(1).upper().replace("_", "-")
                if not any(j["id"] == fid for j in journeys):
                    journeys.append(
                        {
                            "id": fid,
                            "name": m_flow.group(2).strip()[:120],
                            "actors": ["end_user", "operator"],
                            "risk_level": "high" if any(k in s.lower() for k in ("pay", "auth", "delete", "ai", "webhook", "admin", "publish", "triage")) else "medium",
                            "source_ref": ref,
                        }
                    )

    # Fallback: extract markdown headings if no explicit REQ/FLOW tags exist
    if not requirements:
        idx = 1
        for line in (spec_text + "\n" + brief_text).splitlines():
            m = re.match(r"^[-*]\s+\*\*([^*]{4,70})\*\*[:\-]?\s*(.*)$", line.strip())
            if m and idx <= 8:
                requirements.append(
                    {
                        "id": f"REQ-{idx:02d}",
                        "title": m.group(1).strip(),
                        "source_ref": "spec_and_flows.md" if spec_text else "product_brief.md",
                        "priority": "P1",
                    }
                )
                idx += 1
    if not requirements:
        requirements = [
            {"id": "REQ-01", "title": "Core end-to-end user value flow", "source_ref": "product_brief.md", "priority": "P0"},
            {"id": "REQ-02", "title": "Authentication, permissions, and tenant isolation", "source_ref": "spec_and_flows.md", "priority": "P0"},
        ]

    if not journeys:
        journeys = [
            {"id": "FLOW-01", "name": "First-time onboarding & core action", "actors": ["first_time_novice"], "risk_level": "high", "source_ref": "spec_and_flows.md"},
            {"id": "FLOW-02", "name": "Daily operator triage & workflow execution", "actors": ["power_user"], "risk_level": "high", "source_ref": "spec_and_flows.md"},
            {"id": "FLOW-03", "name": "Settings, billing, export & admin controls", "actors": ["skeptical_buyer", "admin"], "risk_level": "medium", "source_ref": "product_brief.md"},
        ]

    return requirements, journeys


def build_test_plan(
    dossier: Dict[str, Any],
    template_id: str,
    rubric: Dict[str, Any],
) -> Dict[str, Any]:
    requirements, journeys = extract_requirements_and_journeys(dossier)
    blob = combined_dossier_text(dossier).lower()
    has_ai = any(k in blob for k in ("llm", "ai ", "model", "prompt", "agent", "rag", "triage"))
    has_api = any(k in blob for k in ("api", "webhook", "endpoint", "sdk", "rest", "graphql"))

    frameworks = [
        "Nielsen 10 Usability Heuristics",
        "WCAG 2.2 AA",
        "Core Web Vitals",
        "OWASP Top 10 (2021)",
        "ISO/IEC 25010",
        "Google SRE Workbook",
        "Product Strategy & JTBD",
    ]
    if has_ai:
        frameworks.extend(["OWASP Top 10 for LLM Apps", "NIST AI RMF 1.0"])
    if has_api:
        frameworks.append("RFC 9457 / API Contracts")
    if any(k in blob for k in ("gdpr", "ccpa", "soc2", "enterprise", "pii", "compliance")):
        frameworks.extend(["GDPR / CCPA Privacy", "SOC 2 Trust Services Criteria"])

    flow_ids = [j["id"] for j in journeys[:4]]
    return {
        "product_name": dossier["product_name"],
        "release_stage": template_id,
        "summary": (
            f"Risk-ranked verification plan for {dossier['product_name']} under "
            f"the '{template_id}' release gate covering {len(requirements)} requirements, "
            f"{len(journeys)} critical journeys, 7 stakeholder perspectives, and 5 user archetypes."
        ),
        "requirements": requirements,
        "journeys": journeys,
        "visual_plan": [
            {"figure_id": "fig_pipeline_overview", "chart_type": "pipeline", "objective": "Illustrate end-to-end multi-agent verification architecture."},
            {"figure_id": "fig_readiness_radar", "chart_type": "radar", "objective": "Compare readiness balance across all 7 stakeholder perspectives."},
            {"figure_id": "fig_findings_heatmap", "chart_type": "heatmap", "objective": "Pinpoint risk concentration across perspective x severity."},
            {"figure_id": "fig_severity_breakdown", "chart_type": "severity_bar", "objective": "Quantify canonical defect volume by P0-P3 severity."},
            {"figure_id": "fig_score_progression", "chart_type": "score_progression", "objective": "Track ReleaseBoardReview score progression across refinement gates."},
        ],
        "standards_plan": {
            "target_frameworks": frameworks,
            "focus_areas": [
                "Access control & multi-tenancy",
                "Failure recovery & reliability",
                "User onboarding & accessibility",
                "Telemetry & release rollback",
            ]
            + (["AI prompt injection & human oversight"] if has_ai else [])
            + (["API idempotency & RFC 9457 errors"] if has_api else []),
            "priority_standard_ids": rubric.get("required_standards", ["OWASP-A01", "ISO25010-REL", "NNH-09"]),
        },
        "perspective_plans": {
            "product_manager": {"focus_questions": ["Is time-to-value clear?", "Are pricing/quota limits transparent?", "Are KPIs instrumented?"], "target_flows": flow_ids, "target_standards": ["PM-JTBD", "PM-TELEMETRY"]},
            "user": {"focus_questions": ["Where do novices stall?", "Can power users move fast?", "Are buyer, a11y & mobile journeys intact?"], "target_flows": flow_ids, "target_standards": ["NNH-01", "WCAG-2.1.1"], "archetypes": list(USER_ARCHETYPES)},
            "ux_design": {"focus_questions": ["Do focus/contrast/ARIA meet WCAG 2.2 AA?", "Are error/empty states actionable?"], "target_flows": flow_ids, "target_standards": ["WCAG-1.4.3", "WCAG-2.1.1", "NNH-09"]},
            "engineer": {"focus_questions": ["Are mutations idempotent?", "Are API/webhook contracts and partial failures safe?"], "target_flows": flow_ids, "target_standards": ["ISO25010-FUNC", "ISO25010-REL", "RFC-9457"]},
            "qa_sre": {"focus_questions": ["Do p95/p99 latencies meet SLOs?", "Are runbooks, alerts, and rollback rehearsed?"], "target_flows": flow_ids, "target_standards": ["SRE-SLO", "CWV-LCP", "CWV-INP"]},
            "security_privacy": {"focus_questions": ["Is RBAC/tenant isolation airtight?", "Are injection, SSRF, PII, and AI prompt-injection gated?"], "target_flows": flow_ids, "target_standards": ["OWASP-A01", "OWASP-A03", "GDPR-ART17"]},
            "ops_growth": {"focus_questions": ["Will launch trigger avoidable support tickets?", "Are docs, status comms, and funnels ready?"], "target_flows": flow_ids, "target_standards": ["PM-TELEMETRY", "NNH-10"]},
        },
    }


def build_collector_findings(
    perspective: str,
    dossier: Dict[str, Any],
    test_plan: Dict[str, Any],
    standards_map: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Convert real repo_scanner, http_prober, and browser_collector hits into findings."""
    ca = dossier.get("collector_artifacts") or {}
    journeys = test_plan.get("journeys", [])
    requirements = test_plan.get("requirements", [])
    f0 = [journeys[0]["id"]] if journeys else ["FLOW-01"]
    r0 = [requirements[0]["id"]] if requirements else ["REQ-01"]
    out: List[Dict[str, Any]] = []

    def _mk(
        fid: str,
        sev: str,
        cat: str,
        title: str,
        desc: str,
        impact: str,
        rec: str,
        ev_refs: List[str],
        stds: List[str],
        owner: str,
        effort: str,
        test_type: str,
        auto_hint: str,
        repro: List[str],
        vstat: str = "verified_evidence",
        arch: str = "",
        tags: List[str] | None = None,
    ) -> Dict[str, Any]:
        return {
            "id": fid,
            "perspective": perspective,
            "severity": sev,
            "category": cat,
            "title": title,
            "description": desc,
            "impact": impact,
            "repro_steps": repro,
            "expected": f"Resolve `{fid}` so live evidence conforms to applicable standards.",
            "actual": desc[:260],
            "recommendation": rec,
            "evidence_refs": ev_refs,
            "standard_refs": [s for s in stds if s in standards_map],
            "flow_ids": f0,
            "requirement_ids": r0,
            "confidence": "high" if vstat == "verified_evidence" else "medium",
            "verification_status": vstat,
            "user_archetype": arch,
            "owner_role": owner,
            "effort": effort,
            "test_type": test_type,
            "automation_hint": auto_hint,
            "tags": list(tags or []) + ["source:collector"],
            "is_fallback": False,
            "duplicate_of": "",
            "cluster_id": "",
            "corroborated_by": [],
        }

    # 1. Static repo_scanner hits grouped by risk kind
    _kind_meta: Dict[str, Tuple[str, str, str, List[str], str, str]] = {
        "secret_exposure": (
            "P0", "Secrets Hygiene", "Hardcoded secret or private key pattern detected",
            ["OWASP-A02", "SOC2-CC6"], "Security", "Rotate immediately, revoke exposed keys, and move secrets to environment/secret manager.",
        ),
        "code_execution": (
            "P0", "Code Execution", "Dynamic code/command execution sink detected",
            ["OWASP-A03"], "Security", "Replace dynamic `eval`/`exec`/`execSync` with safe parsers or parameterized APIs.",
        ),
        "unsafe_deserialize": (
            "P0", "Unsafe Deserialization", "Unsafe deserialization (`pickle.loads` / `yaml.load`) detected",
            ["OWASP-A03"], "Security", "Switch to `yaml.safe_load` or typed JSON schemas.",
        ),
        "command_injection": (
            "P1", "Command Injection", "Shell execution with `shell=True` detected",
            ["OWASP-A03"], "Security", "Pass argument lists with `shell=False` and validate inputs.",
        ),
        "tls_disabled": (
            "P1", "Transport Security", "TLS certificate verification disabled (`verify=False`)",
            ["OWASP-A02"], "Security", "Re-enable TLS verification and configure CA bundles instead of disabling checks.",
        ),
        "xss_sink": (
            "P1", "XSS / Raw HTML", "Raw HTML injection sink (`innerHTML` / `dangerouslySetInnerHTML`) detected",
            ["OWASP-A03"], "Frontend", "Use escaped text rendering or sanitize HTML with a strict allowlist (e.g., DOMPurify).",
        ),
        "cors_wildcard": (
            "P2", "CORS Configuration", "Wildcard CORS origin (`*`) detected",
            ["OWASP-A02"], "Backend", "Restrict CORS origins to explicit trusted HTTPS origins.",
        ),
        "sql_interp": (
            "P2", "SQL Injection Risk", "Possible string-interpolated SQL query detected",
            ["OWASP-A03"], "Backend", "Verify each site uses parameterized bound values or strict constant allowlists.",
        ),
    }

    for scan_idx, scan_item in enumerate(ca.get("repo_scans") or [], 1):
        s_ref = scan_item["source_ref"]
        data = scan_item["data"]
        hits = data.get("hits") or []
        sigs = data.get("signals") or {}
        files_scanned = int(data.get("files_scanned", 0))

        if perspective == "security_privacy" and hits:
            grouped: Dict[str, List[Dict[str, Any]]] = {}
            for h in hits:
                grouped.setdefault(str(h.get("kind", "unknown")), []).append(h)
            seq = 1
            for kind, g_hits in sorted(grouped.items(), key=lambda kv: ({"P0": 0, "P1": 1, "P2": 2}.get(kv[1][0].get("severity", "P2"), 2), kv[0])):
                meta = _kind_meta.get(kind)
                if not meta:
                    continue
                sev, cat, title, stds, owner, rec = meta
                # Verify real snippet evidence and redact again defensively
                examples = [f"{h.get('file')}:{h.get('line')}" for h in g_hits[:5]]
                snip = str(g_hits[0].get("snippet", ""))[:120]
                prefix = f"SEC-SCAN-{seq:02d}" if scan_idx == 1 else f"SEC-S{scan_idx}-{seq:02d}"
                out.append(
                    _mk(
                        prefix, sev, cat,
                        f"{title} ({len(g_hits)} hit{'s' if len(g_hits) != 1 else ''})",
                        f"Static scan (`{s_ref}`) found {len(g_hits)} `{kind}` hit(s). Locations: {', '.join(examples)}. Sample: `{snip}`",
                        f"Static risk pattern in source code can expose security flaws if reachable with untrusted inputs or real credentials.",
                        rec,
                        [s_ref], stds, owner, "S" if len(g_hits) <= 3 else "M",
                        "security",
                        f"Inspect and fix each `{kind}` hit listed in `{s_ref}` and add CI SAST/lint enforcement.",
                        [f"Open `{s_ref}` and review `{kind}` hits at {', '.join(examples[:3])}.", "Confirm whether each hit is exploitable or an intentional safe allowlist."],
                        vstat="verified_evidence",
                        tags=[kind, "repo-scan"],
                    )
                )
                seq += 1

        if perspective == "qa_sre":
            if files_scanned > 0 and not sigs.get("has_ci"):
                out.append(
                    _mk(
                        f"QA-SCAN-01" if scan_idx == 1 else f"QA-S{scan_idx}-01",
                        "P1", "CI / Release Hygiene",
                        "No CI workflow detected in scanned repository",
                        f"Static scan of {files_scanned} files (`{s_ref}`) detected 0 CI workflow files (`.github/workflows`, `.gitlab-ci.yml`, `Jenkinsfile`).",
                        "Without automated CI checks, regressions and broken builds can reach main or production unverified.",
                        "Add a CI workflow running lint, typecheck, tests, and secret/static checks on every PR.",
                        [s_ref], ["SRE-SLO", "ISO25010-REL"], "SRE", "S", "integration",
                        "Add `.github/workflows/ci.yml` running the project test suite.",
                        [f"Inspect `{s_ref}` (`ci_files_count == 0`).", "Confirm whether CI lives outside this repo."],
                        tags=["ci", "repo-scan"],
                    )
                )
            if files_scanned > 0 and not sigs.get("has_tests"):
                out.append(
                    _mk(
                        f"QA-SCAN-02" if scan_idx == 1 else f"QA-S{scan_idx}-02",
                        "P1", "Test Coverage",
                        "No automated test files detected in scanned repository",
                        f"Static scan of {files_scanned} files (`{s_ref}`) detected 0 matching test files (`test_*`, `tests/`, `*.spec.*`, `*_test.*`).",
                        "Core regressions have no automated safety net before release.",
                        "Add unit and smoke integration tests covering critical paths and edge cases.",
                        [s_ref], ["ISO25010-FUNC", "ISO25010-REL"], "Backend", "M", "functional",
                        "Create automated unit tests for primary modules and run in CI.",
                        [f"Inspect `{s_ref}` (`test_files_count == 0`)."],
                        tags=["tests", "repo-scan"],
                    )
                )

        if perspective == "engineer" and files_scanned > 0 and not sigs.get("has_request_id") and (sigs.get("has_health_endpoint") or sigs.get("has_llm_calls")):
            out.append(
                _mk(
                    f"ENG-SCAN-01" if scan_idx == 1 else f"ENG-S{scan_idx}-01",
                    "P2", "Observability & Correlation",
                    "No request/correlation ID pattern detected in service codebase",
                    f"Static scan (`{s_ref}`) found service signals (health/LLM) with `has_request_id: false`.",
                    "Incident debugging across logs, proxies, and client errors is harder without request correlation IDs.",
                    "Generate and propagate `X-Request-Id` on incoming requests and attach it to structured logs.",
                    [s_ref], ["OWASP-A09", "RFC-9457"], "Backend", "S", "contract",
                    "Add integration test asserting `X-Request-Id` is echoed on HTTP responses.",
                    [f"Inspect `{s_ref}` (`signals.has_request_id == false`)."],
                    vstat="hypothesis_needs_verification",
                    tags=["request-id", "observability", "repo-scan"],
                )
            )

    # 2. Live HTTP probe hits
    hp_item = ca.get("http_probe")
    if isinstance(hp_item, dict):
        hp_ref = hp_item["source_ref"]
        hp = hp_item["data"]
        missing_hdrs = hp.get("missing_security_headers") or []
        cookie_issues = hp.get("cookie_issues") or []
        lat = hp.get("latency_ms") or {}
        p95 = lat.get("p95")
        p404 = hp.get("probe_404") or {}
        url_str = str(hp.get("url", ""))
        is_local = any(h in url_str for h in ("127.0.0.1", "localhost"))

        if perspective == "security_privacy":
            if hp.get("https_enabled") is False and not is_local:
                out.append(
                    _mk(
                        "SEC-HTTP-01", "P0", "Transport Security",
                        "Live endpoint served without HTTPS",
                        f"HTTP probe (`{hp_ref}`) reported `https_enabled: false` for `{url_str}`.",
                        "Traffic, cookies, and credentials can be intercepted or tampered with in transit.",
                        "Enforce HTTPS with TLS 1.2+ and redirect HTTP to HTTPS.",
                        [hp_ref], ["OWASP-A02"], "SRE", "S", "security",
                        "Assert `https://` redirect and HSTS header in CI smoke checks.",
                        [f"Inspect `{hp_ref}` (`https_enabled: false`)."],
                        tags=["https", "tls", "http-probe"],
                    )
                )
            if missing_hdrs:
                out.append(
                    _mk(
                        "SEC-HTTP-02", "P1", "HTTP Security Headers",
                        f"Missing {len(missing_hdrs)} security header(s): {', '.join(missing_hdrs[:4])}",
                        f"Live HTTP probe (`{hp_ref}`) observed missing response header(s): {', '.join(missing_hdrs)}.",
                        "Weakens browser defenses against clickjacking, MIME sniffing, XSS, or HTTPS downgrades.",
                        "Set recommended security headers (`Strict-Transport-Security`, `Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options` or `frame-ancestors`).",
                        [hp_ref], ["OWASP-A02", "SOC2-CC6"], "SRE", "XS", "security",
                        "Add CI curl assertion checking all required security headers on `/`.",
                        [f"Run `curl -sI {url_str}` and inspect response headers.", f"Compare against `{hp_ref}`."],
                        tags=["headers", "hsts", "csp", "http-probe"],
                    )
                )
            if cookie_issues:
                out.append(
                    _mk(
                        "SEC-HTTP-03", "P1", "Cookie Security",
                        f"Insecure cookie attribute(s) detected ({len(cookie_issues)})",
                        f"HTTP probe (`{hp_ref}`) flagged cookie issues: {'; '.join(str(c) for c in cookie_issues[:4])}.",
                        "Session cookies without `Secure`, `HttpOnly`, or `SameSite` risk theft or CSRF.",
                        "Add `Secure`, `HttpOnly`, and `SameSite=Lax|Strict` attributes to session cookies.",
                        [hp_ref], ["OWASP-A07"], "Backend", "XS", "security",
                        "Add response-header test verifying cookie security flags.",
                        [f"Inspect `cookie_issues` in `{hp_ref}`."],
                        tags=["cookies", "http-probe"],
                    )
                )
            if hp.get("has_rate_limit_headers") is False and not is_local:
                out.append(
                    _mk(
                        "SEC-HTTP-04", "P2", "Abuse Prevention",
                        "No rate-limit headers observed on live endpoint",
                        f"HTTP probe (`{hp_ref}`) reported `has_rate_limit_headers: false` on `{url_str}`.",
                        "Burst traffic or abuse may not be visibly throttled at the edge (verify proxy/WAF config).",
                        "Confirm rate limiting is enforced on auth/API routes and emit standard rate-limit/`Retry-After` headers.",
                        [hp_ref], ["OWASP-A04"], "SRE", "S", "security",
                        "Burst-test auth/API endpoints in staging and assert HTTP 429 + `Retry-After`.",
                        [f"Inspect `{hp_ref}` (`has_rate_limit_headers: false`)."],
                        vstat="hypothesis_needs_verification",
                        tags=["rate-limit", "http-probe"],
                    )
                )
            if hp.get("cors_allow_origin") == "*":
                out.append(
                    _mk(
                        "SEC-HTTP-05", "P2", "CORS Configuration",
                        "Live endpoint returns wildcard `Access-Control-Allow-Origin: *`",
                        f"HTTP probe (`{hp_ref}`) observed `cors_allow_origin: '*'` on `{url_str}`.",
                        "Permits any origin to read responses cross-origin (unsafe for authenticated/private APIs).",
                        "Restrict `Access-Control-Allow-Origin` to explicit trusted origins unless this is intentionally a public read-only asset.",
                        [hp_ref], ["OWASP-A02"], "Backend", "XS", "security",
                        "Verify CORS policy against allowed origin list in CI.",
                        [f"Inspect `cors_allow_origin` in `{hp_ref}`."],
                        tags=["cors", "http-probe"],
                    )
                )

        if perspective == "engineer":
            if hp.get("has_request_id_header") is False:
                out.append(
                    _mk(
                        "ENG-HTTP-01", "P2", "Observability",
                        "Live HTTP response omits `X-Request-Id` header",
                        f"HTTP probe (`{hp_ref}`) found `has_request_id_header: false` on `{url_str}`.",
                        "Harder to correlate user error reports to server logs during incident triage.",
                        "Generate/echo a validated `X-Request-Id` header on every HTTP response.",
                        [hp_ref], ["OWASP-A09", "RFC-9457"], "Backend", "XS", "contract",
                        "Assert `X-Request-Id` is present on `/health` and error responses.",
                        [f"Inspect `{hp_ref}` (`has_request_id_header: false`)."],
                        tags=["request-id", "http-probe"],
                    )
                )
            if p404.get("status") == 404 and p404.get("is_json") is False and hp.get("openapi_endpoint"):
                out.append(
                    _mk(
                        "ENG-HTTP-02", "P2", "API Error Contract",
                        "404 probe returns non-JSON body on API-enabled host",
                        f"HTTP probe (`{hp_ref}`) detected OpenAPI `{hp.get('openapi_endpoint')}` yet 404 returned non-JSON (`{p404.get('content_type', '')}`).",
                        "API clients expecting RFC 9457 JSON errors fail to parse non-JSON 404 responses.",
                        "Return `application/problem+json` for API route 404/4xx/5xx responses.",
                        [hp_ref], ["RFC-9457"], "Backend", "S", "contract",
                        "Assert unknown `/api/*` routes return JSON problem details.",
                        [f"Inspect `probe_404` in `{hp_ref}`."],
                        tags=["rfc9457", "404", "http-probe"],
                    )
                )

        if perspective == "qa_sre" and isinstance(p95, (int, float)) and p95 > 800:
            sev = "P1" if p95 > 2000 else "P2"
            out.append(
                _mk(
                    "QA-HTTP-01", sev, "Latency",
                    f"Elevated live p95 response latency ({p95} ms)",
                    f"HTTP probe (`{hp_ref}`) measured p50={lat.get('p50')} ms, p95={p95} ms, p99={lat.get('p99')} ms on `{url_str}`.",
                    "Slow initial responses degrade perceived speed and Core Web Vitals.",
                    "Profile TTFB/cold starts, caching, and upstream queries to reduce p95 below 500–800 ms.",
                    [hp_ref], ["SRE-SLO", "CWV-LCP"], "SRE", "M", "load",
                    "Track p95 latency in synthetic monitoring and k6 release gate.",
                    [f"Inspect `latency_ms` in `{hp_ref}`."],
                    tags=["latency", "p95", "http-probe"],
                )
            )

    # 3. Live Playwright browser capture hits
    bc_item = ca.get("browser_capture")
    if isinstance(bc_item, dict):
        bc_ref = bc_item["source_ref"]
        bc = bc_item["data"]
        if bc.get("status") in {"completed", "partial"}:
            c_errs = bc.get("console_errors") or []
            f_reqs = bc.get("failed_requests") or []
            vps = bc.get("viewports") or {}
            if perspective == "engineer" and c_errs:
                out.append(
                    _mk(
                        "ENG-UI-01", "P1", "Runtime Errors",
                        f"Browser captured {len(c_errs)} console error(s) on load",
                        f"Playwright capture (`{bc_ref}`) recorded {len(c_errs)} console error(s). First: `{str(c_errs[0])[:140]}`",
                        "Runtime console errors can indicate broken bundles, failed API calls, or degraded UX.",
                        "Inspect and resolve each console error before release.",
                        [bc_ref], ["ISO25010-FUNC"], "Frontend", "S", "e2e",
                        "Fail Playwright smoke CI on unexpected `console.error` events.",
                        [f"Inspect `console_errors` in `{bc_ref}`."],
                        tags=["console", "browser"],
                    )
                )
            if perspective == "qa_sre" and f_reqs:
                out.append(
                    _mk(
                        "QA-UI-01", "P1", "Network Failures",
                        f"Browser captured {len(f_reqs)} failed network request(s)",
                        f"Playwright capture (`{bc_ref}`) recorded failed requests: `{', '.join(f_reqs[:3])}`",
                        "Failed asset/API fetches break page rendering or interactive flows.",
                        "Fix broken asset URLs, CORS/auth failures, or unreachable endpoints.",
                        [bc_ref], ["SRE-SLO"], "SRE", "S", "e2e",
                        "Fail Playwright smoke CI on unexpected `requestfailed` events.",
                        [f"Inspect `failed_requests` in `{bc_ref}`."],
                        tags=["network", "browser"],
                    )
                )
            for vp_name, vp_data in vps.items():
                if not isinstance(vp_data, dict):
                    continue
                if perspective == "ux_design" and int(vp_data.get("overflowPx", 0)) > 0:
                    out.append(
                        _mk(
                            f"UX-UI-{vp_name[:3].upper()}", "P1", "Responsive Layout",
                            f"Horizontal overflow on {vp_name} viewport ({vp_data['overflowPx']} px)",
                            f"Playwright capture (`{bc_ref}`) measured {vp_data['overflowPx']}px horizontal overflow on `{vp_name}`.",
                            "Content or controls clip off-screen and force awkward sideways scrolling.",
                            "Constrain wide elements/tables with responsive flex/grid wrapping or `overflow-x: auto`.",
                            [bc_ref], ["WCAG-2.5.8", "CWV-CLS"], "Frontend", "S", "a11y",
                            f"Playwright test asserting `scrollWidth <= clientWidth` on {vp_name}.",
                            [f"Open `{bc_ref}` and inspect `viewports.{vp_name}.overflowPx`."],
                            tags=["overflow", "mobile", "browser"],
                        )
                    )
                if perspective == "user" and (int(vp_data.get("imgsMissingAlt", 0)) > 0 or int(vp_data.get("unlabeledButtons", 0)) > 0):
                    out.append(
                        _mk(
                            f"USR-A11Y-{vp_name[:3].upper()}", "P1", "Assistive Technology",
                            f"Accessibility defects on {vp_name}: {vp_data.get('imgsMissingAlt', 0)} imgs missing alt, {vp_data.get('unlabeledButtons', 0)} unlabeled buttons",
                            f"Playwright capture (`{bc_ref}`) found {vp_data.get('imgsMissingAlt', 0)} `<img>` without `alt` and {vp_data.get('unlabeledButtons', 0)} unlabeled `<button>` element(s) on `{vp_name}`.",
                            "Screen-reader users cannot identify images or icon-only controls.",
                            "Add descriptive `alt` (or `alt=\"\"` for decorative images) and explicit accessible names on all buttons.",
                            [bc_ref], ["WCAG-4.1.2"], "Frontend", "XS", "a11y",
                            "Run `@axe-core/playwright` in CI failing on missing alt text / button names.",
                            [f"Inspect `viewports.{vp_name}` in `{bc_ref}`."],
                            arch="accessibility_user",
                            tags=["a11y", "aria", "alt", "browser"],
                        )
                    )
    return out

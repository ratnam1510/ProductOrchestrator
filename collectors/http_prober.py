# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Live HTTP/API evidence prober (pure Python stdlib, safe read-only GETs)."""

from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

from utils.common_utils import write_json_file, write_text_file

SECURITY_HEADERS = (
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
)


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 1)


def _safe_get(url: str, timeout: float = 10.0) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "ProductOrchestra-Prober/1.1"},
        method="GET",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(8192).decode("utf-8", errors="replace")
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            headers = {k.lower(): v for k, v in resp.headers.items()}
            return {"status": resp.status, "headers": headers, "body_preview": body[:600], "latency_ms": elapsed_ms, "error": ""}
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(4096).decode("utf-8", errors="replace")
            headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
            return {"status": exc.code, "headers": headers, "body_preview": body[:600], "latency_ms": (time.perf_counter() - t0) * 1000.0, "error": ""}
        finally:
            exc.close()
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {"status": 0, "headers": {}, "body_preview": "", "latency_ms": elapsed_ms, "error": str(exc)}


def probe_http_target(
    base_url: str,
    evidence_dir: str | Path,
    samples: int = 5,
    timeout: float = 10.0,
) -> Dict[str, Any]:
    """Probe live URL for latency, security headers, cookies, CORS, 404 shape & OpenAPI."""
    url = base_url.rstrip("/")
    ev_dir = Path(evidence_dir)
    ev_dir.mkdir(parents=True, exist_ok=True)

    latencies: List[float] = []
    statuses: List[int] = []
    primary: Dict[str, Any] = {}
    for i in range(max(1, samples)):
        r = _safe_get(url + "/", timeout=timeout)
        if i == 0:
            primary = r
        statuses.append(r["status"])
        if r["status"] > 0:
            latencies.append(r["latency_ms"])

    headers = primary.get("headers", {})
    missing_sec_headers = [h for h in SECURITY_HEADERS if h not in headers]
    is_https = url.lower().startswith("https://")
    set_cookie = headers.get("set-cookie", "")
    cookie_issues: List[str] = []
    if set_cookie:
        sc_low = set_cookie.lower()
        if "httponly" not in sc_low:
            cookie_issues.append("Cookie missing HttpOnly")
        if is_https and "secure" not in sc_low:
            cookie_issues.append("Cookie missing Secure")
        if "samesite" not in sc_low:
            cookie_issues.append("Cookie missing SameSite")

    # Probe nonexistent route to inspect error contract & correlation ID
    probe_404 = _safe_get(url + "/__product_orchestra_404_probe__", timeout=timeout)
    h404 = probe_404.get("headers", {})
    is_json_404 = "json" in h404.get("content-type", "").lower()
    has_request_id = any(k in headers or k in h404 for k in ("x-request-id", "x-correlation-id", "traceparent"))
    has_rate_limit_hdr = any(k.startswith(("ratelimit", "x-ratelimit")) for k in headers)

    openapi_found = ""
    for candidate in ("/openapi.json", "/swagger.json"):
        res_api = _safe_get(url + candidate, timeout=timeout)
        if res_api["status"] == 200:
            try:
                parsed = json.loads(res_api["body_preview"] if res_api["body_preview"].endswith("}") else "{}")
                if "openapi" in res_api["body_preview"].lower() or "swagger" in res_api["body_preview"].lower() or parsed:
                    openapi_found = candidate
                    break
            except Exception:
                openapi_found = candidate
                break

    summary: Dict[str, Any] = {
        "target_url": url,
        "samples": len(statuses),
        "statuses": statuses,
        "primary_error": primary.get("error", ""),
        "latency_ms": {
            "p50": _percentile(latencies, 50),
            "p95": _percentile(latencies, 95),
            "p99": _percentile(latencies, 99),
        },
        "https_enabled": is_https,
        "missing_security_headers": missing_sec_headers,
        "cookie_issues": cookie_issues,
        "cors_allow_origin": headers.get("access-control-allow-origin", ""),
        "has_request_id_header": has_request_id,
        "has_rate_limit_headers": has_rate_limit_hdr,
        "probe_404": {
            "status": probe_404["status"],
            "content_type": h404.get("content-type", ""),
            "is_json": is_json_404,
            "body_preview": probe_404["body_preview"][:240],
        },
        "openapi_endpoint": openapi_found,
    }
    write_json_file(ev_dir / "http_probe_results.json", summary)

    md_lines = [
        f"# Live HTTP Probe Evidence: `{url}`",
        "",
        f"- **Statuses observed:** `{statuses}`",
        f"- **Latency (ms):** p50={summary['latency_ms']['p50']} · **p95={summary['latency_ms']['p95']}** · **p99={summary['latency_ms']['p99']}**",
        f"- **HTTPS:** `{is_https}` | **Request ID header:** `{has_request_id}` | **Rate-limit headers:** `{has_rate_limit_hdr}`",
        f"- **CORS Allow-Origin:** `{summary['cors_allow_origin'] or 'not set'}` | **OpenAPI:** `{openapi_found or 'not detected'}`",
        f"- **Missing security headers ({len(missing_sec_headers)}):** {', '.join(f'`{h}`' for h in missing_sec_headers) or 'None'}",
        f"- **Cookie issues:** {', '.join(cookie_issues) or 'None observed'}",
        f"- **404 Probe:** HTTP `{probe_404['status']}` (`{h404.get('content-type', 'unknown')}`, json={is_json_404})",
    ]
    if primary.get("error"):
        md_lines.append(f"- **Primary request error:** `{primary['error']}`")
    write_text_file(ev_dir / "http_probe_report.md", "\n".join(md_lines) + "\n")
    return summary

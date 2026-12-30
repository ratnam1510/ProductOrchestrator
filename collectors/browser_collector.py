# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Optional Playwright browser evidence collector (desktop + mobile + a11y spot checks)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Dict, List

from utils.common_utils import write_json_file, write_text_file


def collect_browser_evidence(
    url: str,
    evidence_dir: str | Path,
    timeout_ms: int = 15000,
) -> Dict[str, Any]:
    """Capture desktop/mobile screenshots, console errors, overflow & a11y basics via Playwright."""
    ev_dir = Path(evidence_dir)
    ev_dir.mkdir(parents=True, exist_ok=True)

    if importlib.util.find_spec("playwright") is None:
        summary = {
            "url": url,
            "status": "skipped_playwright_not_installed",
            "install_hint": "pip install playwright && playwright install chromium",
        }
        write_json_file(ev_dir / "browser_capture.json", summary)
        write_text_file(
            ev_dir / "browser_walkthrough.md",
            f"# Browser Evidence Capture\n\nSkipped for `{url}` because Playwright is not installed.\n"
            f"Install with: `pip install playwright && playwright install chromium`.\n",
        )
        return summary

    from playwright.sync_api import sync_playwright  # type: ignore

    console_errors: List[str] = []
    failed_requests: List[str] = []
    nav_errors: List[str] = []
    viewports: Dict[str, Any] = {}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                for label, vp in (
                    ("desktop", {"width": 1440, "height": 900}),
                    ("mobile", {"width": 390, "height": 844}),
                ):
                    ctx = None
                    try:
                        ctx = browser.new_context(viewport=vp)
                        page = ctx.new_page()
                        page.on(
                            "console",
                            lambda m: console_errors.append(m.text) if m.type == "error" else None,
                        )
                        page.on(
                            "requestfailed",
                            lambda req: failed_requests.append(f"{req.method} {req.url}"),
                        )
                        page.goto(url, wait_until="networkidle", timeout=timeout_ms)
                        shot_path = ev_dir / f"screenshot_{label}.png"
                        page.screenshot(path=str(shot_path), full_page=True)
                        metrics = page.evaluate(
                            """() => {
                              const overflow = document.documentElement.scrollWidth - document.documentElement.clientWidth;
                              const imgsMissingAlt = [...document.querySelectorAll('img')].filter(i => !i.hasAttribute('alt')).length;
                              const unlabeledButtons = [...document.querySelectorAll('button')].filter(b => !(b.innerText || b.getAttribute('aria-label') || '').trim()).length;
                              return { title: document.title, overflowPx: overflow, imgsMissingAlt, unlabeledButtons };
                            }"""
                        )
                        viewports[label] = {**metrics, "screenshot": shot_path.name}
                    except Exception as exc:
                        nav_errors.append(f"{label}: {exc}")
                    finally:
                        if ctx is not None:
                            try:
                                ctx.close()
                            except Exception:
                                pass
            finally:
                try:
                    browser.close()
                except Exception:
                    pass
    except Exception as exc:
        nav_errors.append(f"browser_launch: {exc}")

    if viewports and not nav_errors:
        status = "completed"
    elif viewports:
        status = "partial"
    else:
        status = "navigation_failed"

    summary: Dict[str, Any] = {
        "url": url,
        "status": status,
        "viewports": viewports,
        "console_errors": console_errors[:30],
        "failed_requests": failed_requests[:30],
        "errors": nav_errors[:10],
    }
    write_json_file(ev_dir / "browser_capture.json", summary)
    md = [
        f"# Browser Evidence Capture: `{url}`",
        "",
        f"- **Status:** `{status}`",
        f"- **Console errors:** {len(console_errors)} | **Failed requests:** {len(failed_requests)}",
    ]
    for label, data in viewports.items():
        md.append(
            f"- **{label}:** overflow={data['overflowPx']}px, imgsMissingAlt={data['imgsMissingAlt']}, unlabeledButtons={data['unlabeledButtons']} (`{data['screenshot']}`)"
        )
    if nav_errors:
        md.extend(["", "## Navigation Errors", ""])
        for err in nav_errors:
            md.append(f"- `{err}`")
    write_text_file(ev_dir / "browser_walkthrough.md", "\n".join(md) + "\n")
    return summary

# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Robust JSON extraction & light repair for LLM responses (pure stdlib)."""

from __future__ import annotations

import json
import re
from typing import Any, Optional


def _strip_trailing_commas(raw: str) -> str:
    return re.sub(r",\s*([}\]])", r"\1", raw)


def _extract_fenced_block(text: str, lang: str = "json") -> Optional[str]:
    pattern = rf"```{lang}\s*(.*?)```"
    m = re.search(pattern, text, flags=re.IGNORECASE | re.DOTALL)
    if m:
        return m.group(1).strip()
    return None


def _extract_balanced_json(text: str) -> Optional[str]:
    starts = [i for i in (text.find("{"), text.find("[")) if i != -1]
    if not starts:
        return None
    start = min(starts)
    open_ch = text[start]
    close_ch = "}" if open_ch == "{" else "]"
    depth = 0
    in_string = False
    escape = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
        else:
            if ch == '"':
                in_string = True
            elif ch == open_ch:
                depth += 1
            elif ch == close_ch:
                depth -= 1
                if depth == 0:
                    return text[start : idx + 1]
    return None


def parse_json_from_response(text: str) -> Optional[Any]:
    """Parse JSON from raw LLM text, fenced code blocks, or mixed prose."""
    if not isinstance(text, str) or not text.strip():
        return None

    candidates = []
    fenced = _extract_fenced_block(text, "json")
    if fenced:
        candidates.append(fenced)
    any_fenced = _extract_fenced_block(text, "")
    if any_fenced:
        candidates.append(any_fenced)
    balanced = _extract_balanced_json(text)
    if balanced:
        candidates.append(balanced)
    candidates.append(text.strip())

    for cand in candidates:
        for attempt in (cand, _strip_trailing_commas(cand)):
            try:
                return json.loads(attempt)
            except json.JSONDecodeError:
                continue
    return None


def parse_worklog_and_payload(text: str) -> dict[str, Any]:
    """Extract optional THOUGHT + JSON worklog + revised JSON payload."""
    blocks = re.findall(r"```json\s*(.*?)```", text, flags=re.IGNORECASE | re.DOTALL)
    result: dict[str, Any] = {"worklog": {}, "payload": None}
    if len(blocks) >= 2:
        result["worklog"] = parse_json_from_response(blocks[0]) or {}
        result["payload"] = parse_json_from_response(blocks[1])
    elif len(blocks) == 1:
        parsed = parse_json_from_response(blocks[0])
        if isinstance(parsed, dict) and "worklog" in parsed and "revised_report" in parsed:
            result["worklog"] = parsed.get("worklog", {})
            result["payload"] = parsed.get("revised_report")
        else:
            result["payload"] = parsed
    else:
        result["payload"] = parse_json_from_response(text)
    return result


def load_agent_response(path) -> Any:
    """Read a host-agent answer file. Tolerates code fences and prose around the JSON.
    Returns None when the file is missing or holds no parseable JSON object (still pending)."""
    from pathlib import Path as _P
    p = _P(path)
    if not p.is_file():
        return None
    parsed = parse_json_from_response(p.read_text(encoding="utf-8", errors="replace"))
    return parsed if isinstance(parsed, dict) else None

# Copyright 2026 ProductOrchestra Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.

"""Unified LLM backend adapter (Gemini / OpenAI / Anthropic / Local OpenAI-compat).

Uses pure stdlib `urllib.request` so ProductOrchestra runs with ZERO mandatory
third-party SDK dependencies, while supporting:
  - Gemini, OpenAI, Anthropic, and OpenAI-compatible local endpoints (Ollama/vLLM)
  - Optional multimodal image evidence attachments (PNG/JPEG/WEBP)
  - Gemini native `responseMimeType: "application/json"` when `return_json=True`
  - HTTP `Retry-After` honoring on 429 & preserved API error bodies on 4xx/5xx
  - Minimal `.env` auto-loader (no python-dotenv dependency required)
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from utils.json_utils import parse_json_from_response

MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MB cap per inline image attachment


def load_dotenv_file(dotenv_path: str | Path = ".env", override: bool = False) -> int:
    """Load simple KEY=VALUE lines from a `.env` file into `os.environ`."""
    p = Path(dotenv_path)
    if not p.exists() or not p.is_file():
        return 0
    loaded = 0
    for raw_line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and (override or key not in os.environ):
            os.environ[key] = val
            loaded += 1
    return loaded


def _encode_image_paths(image_paths: Optional[List[str | Path]]) -> List[Tuple[str, str]]:
    """Return list of `(mime_type, base64_data)` for supported image files."""
    if not image_paths:
        return []
    encoded: List[Tuple[str, str]] = []
    for raw_p in image_paths[:4]:
        p = Path(raw_p)
        if not p.exists() or not p.is_file():
            continue
        if p.stat().st_size > MAX_IMAGE_BYTES:
            continue
        mime, _ = mimetypes.guess_type(str(p))
        if mime not in {"image/png", "image/jpeg", "image/webp", "image/gif"}:
            continue
        data = base64.b64encode(p.read_bytes()).decode("ascii")
        encoded.append((mime, data))
    return encoded


PROVIDERS = ("claude_cli", "codex_cli", "grok_cli", "anthropic", "openai", "gemini", "openai_compat")
CLI_EXES = {"claude_cli": "claude", "codex_cli": "codex", "grok_cli": "grok"}
API_KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "openai_compat": "OPENAI_BASE_URL"}


def _timeout() -> int:
    return int(os.environ.get("PO_TIMEOUT", "600"))


def detect_provider(model_name: Optional[str] = None, explicit_provider: Optional[str] = None) -> Optional[str]:
    """Pick a backend: --provider / PO_PROVIDER, else a hint from the model name,
    else the first signed-in agent CLI on PATH, else the first API key in env.
    Returns None when nothing is available."""
    explicit = (explicit_provider or os.environ.get("PO_PROVIDER", "")).strip().lower()
    if explicit:
        if explicit not in PROVIDERS:
            raise ValueError(f"Unknown provider '{explicit}'. Choose one of: {', '.join(PROVIDERS)}")
        return explicit
    m = (model_name or os.environ.get("PO_MODEL", "")).lower()
    hints = (("claude", ("claude_cli", "anthropic")), ("gpt", ("codex_cli", "openai")),
             ("codex", ("codex_cli", "openai")), ("grok", ("grok_cli",)), ("gemini", ("gemini",)))
    for word, candidates in hints:
        if word in m:
            # An explicitly set API key wins for that family, then its CLI.
            for c in sorted(candidates, key=lambda c: c in CLI_EXES):
                if (c in CLI_EXES and shutil.which(CLI_EXES[c])) or os.environ.get(API_KEYS.get(c, ""), "").strip():
                    return c
            return candidates[-1]
    for prov, exe in CLI_EXES.items():
        if shutil.which(exe):
            return prov
    for prov, key in API_KEYS.items():
        if os.environ.get(key, "").strip():
            return prov
    return None


def _call_grok_cli(
    prompt: str,
    model_name: str,
    system_instruction: Optional[str],
    timeout: Optional[int] = None,
) -> Tuple[str, Dict[str, Any]]:
    exe = shutil.which("grok")
    if not exe:
        raise RuntimeError("`grok` CLI not found on PATH.")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        p_file = tmp_path / "prompt.txt"
        p_file.write_text(prompt, encoding="utf-8")
        cmd = [
            exe,
            *(["-m", model_name] if model_name else []),
            "--no-memory",
            "--no-subagents",
            "--disable-web-search",
            "--tools", "",
            "--output-format", "json",
            "--prompt-file", str(p_file),
        ]
        if system_instruction:
            s_file = tmp_path / "system.txt"
            s_file.write_text(system_instruction, encoding="utf-8")
            cmd.extend(["--system-prompt-file", str(s_file)])
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout or _timeout(),
            cwd=str(tmp_path),
        )
    if proc.returncode != 0:
        raise RuntimeError(f"grok CLI exited {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:800]}")
    meta = parse_json_from_response(proc.stdout)
    if isinstance(meta, dict) and ("result" in meta or "text" in meta):
        raw_text = str(meta.get("result") or meta.get("text") or "")
        return raw_text, {
            "usage": meta.get("usage", {}),
            "model_usage": meta.get("modelUsage", {}),
            "duration_ms": meta.get("duration_ms"),
        }
    return proc.stdout, {}


def _call_claude_cli(
    prompt: str,
    model_name: str,
    system_instruction: Optional[str],
    timeout: Optional[int] = None,
) -> Tuple[str, Dict[str, Any]]:
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("`claude` CLI not found on PATH.")
    cmd = [exe, "-p", *(["--model", model_name] if model_name else []), "--output-format", "text"]
    if system_instruction:
        cmd.extend(["--system-prompt", system_instruction])
    proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout or _timeout())
    if proc.returncode != 0:
        raise RuntimeError(f"claude CLI exited {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:800]}")
    return proc.stdout, {}


def _call_codex_cli(
    prompt: str,
    model_name: str,
    system_instruction: Optional[str],
    timeout: Optional[int] = None,
) -> Tuple[str, Dict[str, Any]]:
    exe = shutil.which("codex")
    if not exe:
        raise RuntimeError("`codex` CLI not found on PATH.")
    full_prompt = f"{system_instruction}\n\n{prompt}" if system_instruction else prompt
    with tempfile.TemporaryDirectory() as tmp:
        out_file = Path(tmp) / "last_message.txt"
        cmd = [exe, "exec", "-c", "approval_policy=\"never\"", "--sandbox", "read-only", "--skip-git-repo-check",
               *(["-m", model_name] if model_name else []), "-o", str(out_file), "-"]
        proc = subprocess.run(cmd, input=full_prompt, capture_output=True, text=True, timeout=timeout or _timeout())
        if proc.returncode != 0:
            raise RuntimeError(f"codex CLI exited {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:800]}")
        text = out_file.read_text(encoding="utf-8", errors="replace") if out_file.exists() else proc.stdout
    return text, {}


def _http_post_json(
    url: str,
    headers: Dict[str, str],
    payload: Dict[str, Any],
    timeout: Optional[int] = None,
) -> Dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout or _timeout()) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")[:1000]
            except Exception:
                pass
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
        finally:
            exc.close()
        msg = f"HTTP {exc.code} from {url.split('?')[0]}: {body or exc.reason}"
        err = RuntimeError(msg)
        setattr(err, "http_status", exc.code)
        setattr(err, "retry_after", retry_after)
        raise err from exc


def _call_gemini(
    prompt: str,
    model_name: str,
    system_instruction: Optional[str],
    temperature: float,
    return_json: bool = False,
    images: Optional[List[Tuple[str, str]]] = None,
) -> str:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set. Set it (or add to .env) or run with --mode handoff."
        )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model_name}:generateContent?key={api_key}"
    )
    parts: List[Dict[str, Any]] = [{"text": prompt}]
    for mime, b64 in images or []:
        parts.append({"inlineData": {"mimeType": mime, "data": b64}})
    gen_cfg: Dict[str, Any] = {"temperature": temperature}
    if return_json:
        gen_cfg["responseMimeType"] = "application/json"
    payload: Dict[str, Any] = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": gen_cfg,
    }
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}
    body = _http_post_json(url, {"Content-Type": "application/json"}, payload)
    candidates = body.get("candidates", [])
    if not candidates:
        raise RuntimeError(f"Gemini returned no candidates: {body}")
    out_parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in out_parts)


def _call_openai(
    prompt: str,
    model_name: str,
    system_instruction: Optional[str],
    temperature: float,
    base_url: Optional[str] = None,
    return_json: bool = False,
    images: Optional[List[Tuple[str, str]]] = None,
) -> str:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key and not base_url:
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Set it (or add to .env) or run with --mode handoff."
        )
    url = (base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
    messages: List[Dict[str, Any]] = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    if images:
        content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
        for mime, b64 in images:
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
        messages.append({"role": "user", "content": content})
    else:
        messages.append({"role": "user", "content": prompt})
    payload: Dict[str, Any] = {"model": model_name, "messages": messages}
    if not model_name.lower().startswith(("o1", "o3", "o4")):
        payload["temperature"] = temperature
    if return_json and not base_url:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    body = _http_post_json(url, headers, payload)
    return body["choices"][0]["message"]["content"]


def _call_anthropic(
    prompt: str,
    model_name: str,
    system_instruction: Optional[str],
    temperature: float,
    images: Optional[List[Tuple[str, str]]] = None,
) -> str:
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Set it (or add to .env) or run with --mode handoff."
        )
    url = "https://api.anthropic.com/v1/messages"
    content: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
    for mime, b64 in images or []:
        content.append(
            {
                "type": "image",
                "source": {"type": "base64", "media_type": mime, "data": b64},
            }
        )
    payload: Dict[str, Any] = {
        "model": model_name,
        "max_tokens": 8192,
        "temperature": temperature,
        "messages": [{"role": "user", "content": content}],
    }
    if system_instruction:
        payload["system"] = system_instruction
    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
    }
    body = _http_post_json(url, headers, payload)
    return "".join(
        block.get("text", "")
        for block in body.get("content", [])
        if block.get("type") == "text"
    )


def _sleep_seconds(attempt: int, exc: Exception) -> float:
    retry_after = getattr(exc, "retry_after", None)
    if retry_after is not None:
        try:
            return max(0.0, min(30.0, float(retry_after)))
        except ValueError:
            pass
    return min(8.0, 1.5 * (2 ** attempt))


def call_llm(
    prompt: str,
    model_name: Optional[str] = None,
    system_instruction: Optional[str] = None,
    temperature: float = 0.2,
    provider: Optional[str] = None,
    return_json: bool = True,
    parser: Optional[Callable[[str], Any]] = None,
    max_retries: int = 3,
    image_paths: Optional[List[str | Path]] = None,
) -> Dict[str, Any]:
    """Call configured LLM provider with backoff, Retry-After, multimodal & JSON parsing."""
    load_dotenv_file()
    model_name = model_name or os.environ.get("PO_MODEL") or None
    resolved = detect_provider(model_name, provider)
    if resolved is None:
        raise RuntimeError(
            "No LLM available: install and sign in to `claude`, `codex` or `grok`, or set an API key "
            "(see .env.example). Or run with --mode handoff inside your agent."
        )
    if not model_name and resolved not in CLI_EXES:
        raise RuntimeError(f"Provider '{resolved}' needs a model: pass --model or set PO_MODEL.")
    encoded_images = _encode_image_paths(image_paths)
    last_err: Optional[Exception] = None
    for attempt in range(max_retries):
        t0 = time.time()
        extra_meta: Dict[str, Any] = {}
        try:
            if resolved == "grok_cli":
                raw, extra_meta = _call_grok_cli(prompt, model_name, system_instruction)
            elif resolved == "claude_cli":
                raw, extra_meta = _call_claude_cli(prompt, model_name, system_instruction)
            elif resolved == "codex_cli":
                raw, extra_meta = _call_codex_cli(prompt, model_name, system_instruction)
            elif resolved == "gemini":
                raw = _call_gemini(
                    prompt, model_name, system_instruction, temperature, return_json=return_json, images=encoded_images
                )
            elif resolved == "anthropic":
                raw = _call_anthropic(
                    prompt, model_name, system_instruction, temperature, images=encoded_images
                )
            elif resolved == "openai_compat":
                raw = _call_openai(
                    prompt,
                    model_name,
                    system_instruction,
                    temperature,
                    base_url=os.environ.get("OPENAI_BASE_URL"),
                    return_json=False,
                    images=encoded_images,
                )
            else:
                raw = _call_openai(
                    prompt, model_name, system_instruction, temperature, return_json=return_json, images=encoded_images
                )

            parsed = (
                parser(raw)
                if parser is not None
                else (parse_json_from_response(raw) if return_json else raw)
            )
            if return_json and parsed is None:
                raise ValueError(f"Failed to parse JSON from LLM response (attempt {attempt+1})")
            return {
                "raw_response": raw,
                "parsed_response": parsed,
                "provider": resolved,
                "model_name": model_name,
                "images_attached": len(encoded_images),
                "latency_sec": round(time.time() - t0, 3),
                **extra_meta,
            }
        except (urllib.error.URLError, subprocess.SubprocessError, RuntimeError, KeyError, ValueError) as exc:
            last_err = exc
            # Do not retry deterministic client errors (400/401/403/404)
            status = getattr(exc, "http_status", None)
            if status in {400, 401, 403, 404}:
                break
            if attempt + 1 < max_retries:
                time.sleep(_sleep_seconds(attempt, exc))
    raise RuntimeError(f"LLM call failed after {max_retries} attempt(s): {last_err}")

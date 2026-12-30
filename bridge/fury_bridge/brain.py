"""Bring-your-own-model client for OpenAI-compatible, Anthropic, and local servers."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from .config import BrainConfig
from .observe import _placeholder_png


SYSTEM_PROMPT = """You are Fury, a hands-free desktop assistant for people who cannot use a mouse or keyboard.
You control the computer with JSON actions only. Reply with a single JSON object, no markdown.
Prefer native tools over pixel clicking when they can finish the step.
Allowed actions:
{"action":"click","x":0,"y":0,"button":"left","count":1}
{"action":"drag","x1":0,"y1":0,"x2":0,"y2":0,"button":"left","duration_ms":400}
{"action":"scroll","x":0,"y":0,"dx":0,"dy":0}
{"action":"type_text","text":"..."}
{"action":"hotkey","keys":["shift","a"]}
{"action":"wait","ms":300}
{"action":"speak","text":"..."}
{"action":"done","summary":"..."}
{"action":"launch_app","name":"Bambu Studio","file_path":"/path/model.stl"}
{"action":"web_lookup","query":"iPhone 18 Pro Max dimensions"}
{"action":"generate_cad_model","kind":"phone_case","length":163.4,"width":78.0,"thickness":8.75}
{"action":"open_in_slicer","model_path":"/path/model.stl","slicer":"bambu","filament_color":"black"}
Grid cells like C4 may be used instead of pixels for x/y.
Speak briefly after meaningful progress. Prefer accessibility names when present.
Ask Yes/Cancel before starting a physical 3D print.
"""

_PLACEHOLDER_B64 = _placeholder_png(1, 1)


def is_real_screenshot(screenshot_png_b64: str | None) -> bool:
    if not screenshot_png_b64 or not isinstance(screenshot_png_b64, str):
        return False
    stripped = screenshot_png_b64.strip()
    if not stripped or stripped == _PLACEHOLDER_B64:
        return False
    return len(stripped) > 120


def build_openai_messages(
    user_prompt: str, screenshot_png_b64: str | None = None
) -> list[dict[str, Any]]:
    if is_real_screenshot(screenshot_png_b64):
        user_content: Any = [
            {"type": "text", "text": user_prompt},
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{screenshot_png_b64}"},
            },
        ]
    else:
        user_content = user_prompt
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def build_anthropic_messages(
    user_prompt: str, screenshot_png_b64: str | None = None
) -> list[dict[str, Any]]:
    if is_real_screenshot(screenshot_png_b64):
        user_content: Any = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": screenshot_png_b64,
                },
            },
            {"type": "text", "text": user_prompt},
        ]
    else:
        user_content = user_prompt
    return [{"role": "user", "content": user_content}]


def health_check(brain: BrainConfig, timeout: float = 3.0) -> dict[str, Any]:
    url = _health_url(brain)
    try:
        req = urllib.request.Request(url, method="GET")
        if brain.provider == "anthropic":
            req.add_header("anthropic-version", "2023-06-01")
            if brain.api_key:
                req.add_header("x-api-key", brain.api_key)
        elif brain.api_key:
            req.add_header("Authorization", f"Bearer {brain.api_key}")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return {"ok": 200 <= resp.status < 300, "status": resp.status, "url": url}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "url": url, "error": str(exc)}


def complete(
    brain: BrainConfig,
    user_prompt: str,
    timeout: float = 60.0,
    screenshot_png_b64: str | None = None,
) -> str:
    if brain.provider == "anthropic":
        return _anthropic(brain, user_prompt, timeout, screenshot_png_b64)
    return _openai_compatible(brain, user_prompt, timeout, screenshot_png_b64)


def parse_action_json(text: str) -> dict[str, Any]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("model did not return JSON")
    payload = json.loads(raw[start : end + 1])
    if not isinstance(payload, dict) or "action" not in payload:
        raise ValueError("model JSON missing action")
    return payload


def _health_url(brain: BrainConfig) -> str:
    if brain.provider == "ollama":
        return brain.base_url.rstrip("/") + "/api/tags"
    if brain.provider == "lmstudio":
        base = brain.base_url.rstrip("/")
        if not base.endswith("/v1"):
            base = base + "/v1"
        return base + "/models"
    if brain.provider == "anthropic":
        return "https://api.anthropic.com/v1/models"
    base = (brain.base_url or "https://api.openai.com/v1").rstrip("/")
    return base + "/models"


def _openai_compatible(
    brain: BrainConfig,
    user_prompt: str,
    timeout: float,
    screenshot_png_b64: str | None = None,
) -> str:
    base = brain.base_url.rstrip("/")
    if brain.provider == "ollama" and not base.endswith("/v1"):
        base = base + "/v1"
    url = base + "/chat/completions"
    body = {
        "model": brain.model,
        "temperature": 0.1,
        "messages": build_openai_messages(user_prompt, screenshot_png_b64),
    }
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if brain.api_key:
        req.add_header("Authorization", f"Bearer {brain.api_key}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"brain HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')}") from exc
    return payload["choices"][0]["message"]["content"]


def _anthropic(
    brain: BrainConfig,
    user_prompt: str,
    timeout: float,
    screenshot_png_b64: str | None = None,
) -> str:
    url = "https://api.anthropic.com/v1/messages"
    body = {
        "model": brain.model,
        "max_tokens": 400,
        "system": SYSTEM_PROMPT,
        "messages": build_anthropic_messages(user_prompt, screenshot_png_b64),
    }
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("anthropic-version", "2023-06-01")
    if brain.api_key:
        req.add_header("x-api-key", brain.api_key)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return payload["content"][0]["text"]

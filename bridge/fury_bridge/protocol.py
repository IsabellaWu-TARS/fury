"""Newline-delimited JSON protocol shared with TypeScript and Rust."""

from __future__ import annotations

import json
from typing import Any

COMMAND_TYPES = {
    "start",
    "pause",
    "resume",
    "stop",
    "answer",
    "toggle_grid",
    "set_config",
    "undo",
    "transcribe_audio",
    "check_whisper",
}

EVENT_TYPES = {
    "status",
    "transcript",
    "step",
    "speak",
    "grid",
    "done",
    "failed",
}

STATES = {
    "idle",
    "listening",
    "thinking",
    "acting",
    "speaking",
    "paused",
    "onboarding",
}


class ProtocolError(ValueError):
    """Raised when a protocol line is invalid."""


def parse_line(line: str) -> dict[str, Any]:
    text = line.strip()
    if not text:
        raise ProtocolError("empty line")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"invalid JSON: {exc}") from exc
    if not isinstance(payload, dict) or "type" not in payload:
        raise ProtocolError("message must be an object with a type")
    kind = payload["type"]
    if kind in COMMAND_TYPES:
        validate_command(payload)
    elif kind in EVENT_TYPES:
        validate_event(payload)
    else:
        raise ProtocolError(f"unknown type: {kind}")
    return payload


def validate_command(msg: dict[str, Any]) -> None:
    kind = msg["type"]
    if kind == "start":
        task = msg.get("task")
        if not isinstance(task, str) or not task.strip():
            raise ProtocolError("start requires a non-empty task")
    elif kind == "answer":
        text = msg.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ProtocolError("answer requires text")
    elif kind == "toggle_grid":
        if "visible" in msg and not isinstance(msg["visible"], bool):
            raise ProtocolError("toggle_grid.visible must be a boolean")
    elif kind == "set_config":
        if not isinstance(msg.get("config"), dict):
            raise ProtocolError("set_config requires a config object")
    elif kind == "transcribe_audio":
        audio = msg.get("audio_b64")
        if not isinstance(audio, str) or not audio.strip():
            raise ProtocolError("transcribe_audio requires audio_b64")
    elif kind == "check_whisper":
        pass
    elif kind not in COMMAND_TYPES:
        raise ProtocolError(f"unknown command: {kind}")


def validate_event(msg: dict[str, Any]) -> None:
    kind = msg["type"]
    if kind == "status":
        state = msg.get("state")
        if state not in STATES:
            raise ProtocolError(f"invalid status state: {state}")
    elif kind == "transcript":
        if not isinstance(msg.get("text"), str):
            raise ProtocolError("transcript requires text")
        if "final" in msg and not isinstance(msg["final"], bool):
            raise ProtocolError("transcript.final must be a boolean")
        role = msg.get("role", "user")
        if role not in {"user", "fury"}:
            raise ProtocolError("transcript.role must be user or fury")
    elif kind == "step":
        if not isinstance(msg.get("index"), int) or msg["index"] < 1:
            raise ProtocolError("step.index must be a positive integer")
        if not isinstance(msg.get("action"), str) or not msg["action"]:
            raise ProtocolError("step.action is required")
    elif kind == "speak":
        if not isinstance(msg.get("text"), str) or not msg["text"].strip():
            raise ProtocolError("speak requires text")
    elif kind == "grid":
        if not isinstance(msg.get("visible"), bool):
            raise ProtocolError("grid.visible must be a boolean")
    elif kind == "done":
        if not isinstance(msg.get("summary"), str):
            raise ProtocolError("done requires summary")
    elif kind == "failed":
        if not isinstance(msg.get("error"), str):
            raise ProtocolError("failed requires error")
    elif kind not in EVENT_TYPES:
        raise ProtocolError(f"unknown event: {kind}")


def encode(msg: dict[str, Any]) -> str:
    if msg.get("type") in COMMAND_TYPES:
        validate_command(msg)
    elif msg.get("type") in EVENT_TYPES:
        validate_event(msg)
    else:
        raise ProtocolError(f"unknown type: {msg.get('type')}")
    return json.dumps(msg, ensure_ascii=False, separators=(",", ":"))


def load_fixtures(path: str) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    with open(path, encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                messages.append(parse_line(line))
            except ProtocolError as exc:
                raise ProtocolError(f"{path}:{line_no}: {exc}") from exc
    return messages

"""Speech-to-text helpers: OpenAI Whisper API and optional local faster-whisper."""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import tempfile
import urllib.error
import urllib.request
import uuid
from typing import Any


def has_local_whisper() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def whisper_status(model_name: str = "base") -> dict[str, Any]:
    installed = has_local_whisper()
    if installed:
        return {
            "ok": True,
            "installed": True,
            "model": model_name,
            "message": f"Local faster-whisper is installed (model: {model_name}).",
        }
    return {
        "ok": False,
        "installed": False,
        "model": model_name,
        "message": (
            "Local faster-whisper is not bundled in this installer. "
            "Add an OpenAI API key in Settings to use cloud Whisper, or use built-in browser speech on Windows."
        ),
    }


def transcribe_whisper(audio_path: str, model_name: str = "base") -> str:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Add an OpenAI API key for cloud Whisper "
            "or install fury-bridge[voice]."
        ) from exc
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(audio_path)
    return " ".join(segment.text.strip() for segment in segments).strip()


def transcribe_openai_whisper(
    audio_bytes: bytes,
    api_key: str,
    *,
    filename: str = "utterance.wav",
    mime_type: str = "audio/wav",
    base_url: str = "https://api.openai.com/v1",
    timeout: float = 30.0,
) -> str:
    boundary = f"----FuryBoundary{uuid.uuid4().hex}"
    parts: list[bytes] = []
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="model"\r\n\r\n'
            f"whisper-1\r\n"
        ).encode("utf-8")
    )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {mime_type}\r\n\r\n"
        ).encode("utf-8")
        + audio_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    url = base_url.rstrip("/") + "/audio/transcriptions"
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {api_key}")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"OpenAI Whisper HTTP {exc.code}: {detail}") from exc
    return str(payload.get("text", "")).strip()


def transcribe_audio_b64(
    audio_b64: str,
    *,
    mime_type: str = "audio/wav",
    openai_api_key: str | None = None,
    whisper_model: str = "base",
) -> str:
    audio_bytes = base64.b64decode(audio_b64)
    ext = ".webm" if "webm" in mime_type else ".wav"
    if openai_api_key:
        return transcribe_openai_whisper(
            audio_bytes,
            openai_api_key,
            filename=f"utterance{ext}",
            mime_type=mime_type,
        )
    if has_local_whisper():
        with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name
        try:
            return transcribe_whisper(tmp_path, model_name=whisper_model)
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    raise RuntimeError(
        "No speech-to-text backend available. Add an OpenAI API key in Settings (for Whisper API) "
        "or install faster-whisper locally."
    )


def download_whisper_model(model_name: str = "base") -> dict[str, Any]:
    """Trigger a model download by constructing the Whisper model once."""
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError:
        return {
            "ok": False,
            "model": model_name,
            "progress": 0,
            "error": "faster-whisper is not installed",
        }
    WhisperModel(model_name, device="cpu", compute_type="int8")
    return {"ok": True, "model": model_name, "progress": 100}

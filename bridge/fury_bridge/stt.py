"""Speech-to-text helpers. Local Whisper is optional; demo uses injected transcripts."""

from __future__ import annotations

from typing import Any


def transcribe_whisper(audio_path: str, model_name: str = "base") -> str:
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Choose a local Whisper model in Settings "
            "or install fury-bridge[voice]."
        ) from exc
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(audio_path)
    return " ".join(segment.text.strip() for segment in segments).strip()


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

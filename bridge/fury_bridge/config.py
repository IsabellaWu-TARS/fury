"""Runtime configuration for the Fury bridge."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class BrainConfig:
    provider: str = "ollama"
    model: str = "llava"
    base_url: str = "http://localhost:11434"
    api_key: str | None = None


@dataclass
class VoiceConfig:
    stt: str = "local-whisper"
    tts: str = "os"
    whisper_model: str = "base"
    api_key: str | None = None


@dataclass
class FuryConfig:
    wake_word: str = "Hey Fury"
    confirm_destructive: bool = False
    brain: BrainConfig = field(default_factory=BrainConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    demo: bool = False
    screen_width: int = 1920
    screen_height: int = 1080

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if payload["brain"].get("api_key"):
            payload["brain"]["api_key"] = "***"
        if payload["voice"].get("api_key"):
            payload["voice"]["api_key"] = "***"
        return payload

    def apply(self, patch: dict[str, Any]) -> None:
        if "wake_word" in patch and isinstance(patch["wake_word"], str):
            word = patch["wake_word"].strip()
            if word:
                self.wake_word = word
        if "confirm_destructive" in patch:
            self.confirm_destructive = bool(patch["confirm_destructive"])
        if "demo" in patch:
            self.demo = bool(patch["demo"])
        if "screen_width" in patch:
            self.screen_width = int(patch["screen_width"])
        if "screen_height" in patch:
            self.screen_height = int(patch["screen_height"])
        brain = patch.get("brain")
        if isinstance(brain, dict):
            for key in ("provider", "model", "base_url", "api_key"):
                if key in brain:
                    if key == "api_key":
                        self.brain.api_key = brain[key] or None
                    elif brain[key] is not None:
                        setattr(self.brain, key, brain[key])
        voice = patch.get("voice")
        if isinstance(voice, dict):
            for key in ("stt", "tts", "whisper_model", "api_key"):
                if key in voice:
                    if key == "api_key":
                        self.voice.api_key = voice[key] or None
                    elif voice[key] is not None:
                        setattr(self.voice, key, voice[key])

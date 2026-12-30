"""Wake-word and always-on control command matching."""

from __future__ import annotations

import re
from dataclasses import dataclass

CONTROL_COMMANDS: list[tuple[str, tuple[str, ...]]] = [
    ("stop", ("stop fury", "stop")),
    ("pause", ("pause fury", "pause")),
    ("resume", ("resume fury", "resume", "continue")),
    ("undo", ("undo that", "undo")),
    ("show_grid", ("show grid", "show the grid")),
    ("hide_grid", ("hide grid", "hide the grid")),
    ("settings", ("open settings", "settings")),
]


def normalize(text: str) -> str:
    cleaned = text.lower().replace("'", "'")
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def contains_wake_word(transcript: str, wake_word: str = "Hey Fury") -> bool:
    haystack = normalize(transcript)
    needle = normalize(wake_word)
    if not needle:
        return False
    return needle in haystack


def strip_wake_word(transcript: str, wake_word: str = "Hey Fury") -> str:
    haystack = normalize(transcript)
    needle = normalize(wake_word)
    if haystack.startswith(needle):
        return haystack[len(needle) :].strip()
    idx = haystack.find(needle)
    if idx >= 0:
        return (haystack[:idx] + haystack[idx + len(needle) :]).strip()
    return haystack


@dataclass(frozen=True)
class ControlMatch:
    command: str
    phrase: str


def match_control(transcript: str) -> ControlMatch | None:
    text = normalize(transcript)
    if not text:
        return None
    # Prefer longer phrases so "stop fury" wins over "stop".
    ranked: list[tuple[int, str, str]] = []
    for command, phrases in CONTROL_COMMANDS:
        for phrase in phrases:
            ranked.append((len(phrase), command, phrase))
    ranked.sort(reverse=True)
    for _, command, phrase in ranked:
        if text == phrase or text.startswith(phrase + " ") or text.endswith(" " + phrase):
            return ControlMatch(command=command, phrase=phrase)
        if f" {phrase} " in f" {text} ":
            return ControlMatch(command=command, phrase=phrase)
    return None


def is_affirmative(transcript: str) -> bool:
    return normalize(transcript) in {"yes", "yeah", "yep", "confirm", "do it", "ok", "okay"}


def is_cancel(transcript: str) -> bool:
    return normalize(transcript) in {"no", "cancel", "never mind", "nevermind", "don't", "do not"}

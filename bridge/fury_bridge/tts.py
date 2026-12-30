"""Spoken replies using the OS voice, with a silent demo fallback."""

from __future__ import annotations

import shutil
import subprocess
import sys


def speak_os(text: str) -> bool:
    text = text.strip()
    if not text:
        return False
    try:
        if sys.platform == "darwin" and shutil.which("say"):
            subprocess.Popen(["say", text])
            return True
        if sys.platform.startswith("win"):
            escaped = text.replace("'", "''")
            cmd = (
                "Add-Type -AssemblyName System.Speech; "
                f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{escaped}')"
            )
            subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd])
            return True
        if shutil.which("espeak"):
            subprocess.Popen(["espeak", text])
            return True
    except OSError:
        return False
    return False

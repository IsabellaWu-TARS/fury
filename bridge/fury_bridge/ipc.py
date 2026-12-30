"""Stdio IPC loop: one JSON command per line in, events out."""

from __future__ import annotations

import sys
import threading
from typing import TextIO

from .config import FuryConfig
from .fake_agent import FakeAgent
from .live_agent import LiveAgent
from .protocol import COMMAND_TYPES, ProtocolError, encode, parse_line


def run_loop(
    *,
    demo: bool,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
    config: FuryConfig | None = None,
) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    cfg = config or FuryConfig(demo=demo)
    cfg.demo = demo
    agent = FakeAgent(cfg) if demo else LiveAgent(cfg)
    write_lock = threading.Lock()
    worker: threading.Thread | None = None

    def emit(event: dict) -> None:
        with write_lock:
            stdout.write(encode(event) + "\n")
            stdout.flush()

    def run_task(command: dict) -> None:
        try:
            if command["type"] == "start":
                events = agent.run_task(command["task"])
            else:
                events = agent.run_task(command["text"])
            for event in events:
                emit(event)
        except Exception as exc:  # noqa: BLE001
            emit({"type": "failed", "error": str(exc)})

    emit({"type": "status", "state": "idle", "message": f"Say {cfg.wake_word}"})
    for raw in stdin:
        if not raw.strip():
            continue
        try:
            command = parse_line(raw)
        except ProtocolError as exc:
            emit({"type": "failed", "error": str(exc)})
            continue
        if command["type"] not in COMMAND_TYPES:
            emit({"type": "failed", "error": "expected a command"})
            continue
        if command["type"] in {"start", "answer"}:
            if worker and worker.is_alive():
                emit({"type": "speak", "text": "I'm still working. Say Stop or Pause."})
                continue
            worker = threading.Thread(target=run_task, args=(command,), daemon=True)
            worker.start()
            continue
        for event in agent.handle(command):
            emit(event)
    if worker and worker.is_alive():
        worker.join(timeout=2)
    return 0

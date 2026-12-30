"""Deterministic demo agent. Never touches a real screen or spends API credits."""

from __future__ import annotations

import os
import time
from typing import Any, Iterator

from .actions import ActionRuntime
from .config import FuryConfig
from .grid import GridSpec, extract_cells
from .observe import observe
from .stt import transcribe_audio_b64, whisper_status
from .voice import is_affirmative, is_cancel, match_control
from .workflow import handle_print_answer, is_engineering_task, run_workflow


Event = dict[str, Any]


class FakeAgent:
    def __init__(self, config: FuryConfig | None = None) -> None:
        self.config = config or FuryConfig(demo=True)
        self.config.demo = True
        self.paused = False
        self.stopped = False
        self.grid_visible = False
        self.busy = False
        self.last_task = ""
        self.pending_print = False
        self.filament_color = "black"
        self.runtime = ActionRuntime(
            dry_run=True,
            grid=GridSpec(self.config.screen_width, self.config.screen_height),
        )

    def handle(self, command: dict[str, Any]) -> list[Event]:
        kind = command["type"]
        if kind == "set_config":
            self.config.apply(command.get("config") or {})
            self.runtime.grid = GridSpec(self.config.screen_width, self.config.screen_height)
            return [
                {
                    "type": "status",
                    "state": "idle",
                    "message": f"Wake word updated to {self.config.wake_word}",
                }
            ]
        if kind == "toggle_grid":
            visible = command.get("visible")
            self.grid_visible = (not self.grid_visible) if visible is None else bool(visible)
            events: list[Event] = [{"type": "grid", "visible": self.grid_visible}]
            if self.grid_visible:
                events.append(
                    {
                        "type": "speak",
                        "text": "Grid is on. You can say a cell like C4.",
                    }
                )
            else:
                events.append({"type": "speak", "text": "Grid is hidden."})
            return events
        if kind == "pause":
            self.paused = True
            return [
                {"type": "status", "state": "paused", "message": "Paused"},
                {
                    "type": "speak",
                    "text": "Paused. Say Resume when you want me to continue.",
                },
            ]
        if kind == "resume":
            self.paused = False
            return [{"type": "status", "state": "acting", "message": "Resuming"}]
        if kind == "stop":
            self.stopped = True
            self.busy = False
            self.paused = False
            return [
                {"type": "status", "state": "idle", "message": "Stopped"},
                {"type": "failed", "error": "Stopped by voice command"},
            ]
        if kind == "undo":
            result = self.runtime.undo()
            return [
                {"type": "step", "index": 1, "action": "hotkey", "detail": result.detail},
                {"type": "speak", "text": "Undid the last action."},
            ]
        if kind == "answer":
            return list(self.run_task(command["text"]))
        if kind == "check_whisper":
            model = str(command.get("model") or self.config.voice.whisper_model or "base")
            info = whisper_status(model)
            return [{"type": "status", "state": "idle", "message": info["message"]}]
        if kind == "transcribe_audio":
            audio_b64 = str(command.get("audio_b64") or "")
            mime = str(command.get("mime") or "audio/wav")
            openai_key = self.config.voice.api_key or (
                self.config.brain.api_key if self.config.brain.provider == "openai" else None
            )
            try:
                text = transcribe_audio_b64(
                    audio_b64,
                    mime_type=mime,
                    openai_api_key=openai_key,
                    whisper_model=self.config.voice.whisper_model,
                )
            except Exception as exc:  # noqa: BLE001
                return [{"type": "failed", "error": str(exc)}]
            if not text:
                return [{"type": "status", "state": "idle", "message": "Didn't catch that. Try again."}]
            return [{"type": "transcript", "text": text, "final": True, "role": "user"}]
        if kind == "start":
            return list(self.run_task(command["task"]))
        return [{"type": "failed", "error": f"unsupported command {kind}"}]

    def run_task(self, task: str) -> Iterator[Event]:
        self.stopped = False
        self.paused = False
        self.busy = True
        self.last_task = task
        if self.pending_print and (is_affirmative(task) or is_cancel(task) or "yes" in task.lower()):
            self.pending_print = False
            yield {"type": "transcript", "text": task, "final": True, "role": "user"}
            for event in handle_print_answer(
                task, demo=self.config.demo, filament_color=self.filament_color
            ):
                yield event
            yield {"type": "status", "state": "idle", "message": f"Say {self.config.wake_word}"}
            self.busy = False
            return
        control = match_control(task)
        if control and control.command == "show_grid":
            yield from self.handle({"type": "toggle_grid", "visible": True})
            self.busy = False
            return
        if control and control.command == "hide_grid":
            yield from self.handle({"type": "toggle_grid", "visible": False})
            self.busy = False
            return

        yield {"type": "transcript", "text": task, "final": True, "role": "user"}
        if is_engineering_task(task):
            yield {"type": "speak", "text": "On it."}
            output_dir = os.environ.get("FURY_OUTPUT_DIR")
            for event in run_workflow(task, demo=True, output_dir=output_dir, confirm_print=True):
                if event.get("type") == "done":
                    self.pending_print = "Waiting for Yes" in str(event.get("summary", ""))
                    if "black" in task.lower():
                        self.filament_color = "black"
                yield event
            yield {"type": "status", "state": "idle", "message": f"Say {self.config.wake_word}"}
            self.busy = False
            return
        yield {"type": "status", "state": "thinking", "message": "Planning the next step"}
        yield {"type": "speak", "text": "On it."}

        observation = observe(
            demo=True, width=self.config.screen_width, height=self.config.screen_height
        )
        yield {
            "type": "step",
            "index": 1,
            "action": "observe",
            "detail": f"Demo observation {observation.width}x{observation.height}",
        }

        steps = self._plan(task)
        delay = float(os.environ.get("FURY_STEP_DELAY", "0") or 0)
        for offset, spec in enumerate(steps, start=2):
            while self.paused and not self.stopped:
                yield {"type": "status", "state": "paused", "message": "Paused"}
                time.sleep(0.05)
            if self.stopped:
                yield {"type": "status", "state": "idle", "message": "Stopped"}
                yield {"type": "failed", "error": "Stopped by voice command"}
                self.busy = False
                return
            if delay:
                time.sleep(delay)
            yield {"type": "status", "state": "acting", "message": spec["detail"]}
            result = self.runtime.execute(spec)
            yield {
                "type": "step",
                "index": offset,
                "action": result.action,
                "detail": result.detail,
            }

        summary = self._summary(task)
        yield {"type": "status", "state": "speaking", "message": "Reporting progress"}
        yield {"type": "speak", "text": summary}
        yield {"type": "done", "summary": summary}
        yield {"type": "status", "state": "idle", "message": f"Say {self.config.wake_word}"}
        self.busy = False

    def _plan(self, task: str) -> list[dict[str, Any]]:
        lower = task.lower()
        cells = extract_cells(task)
        if "drag" in lower and len(cells) >= 2:
            button = "middle" if "middle" in lower or "orbit" in lower else "left"
            return [
                {
                    "action": "drag",
                    "from": cells[0],
                    "to": cells[1],
                    "button": button,
                    "duration_ms": 450,
                    "detail": f"Drag from {cells[0]} to {cells[1]}",
                }
            ]
        if "blender" in lower or "cube" in lower:
            return [
                {
                    "action": "click",
                    "x": 80,
                    "y": 1040,
                    "detail": "Click the Blender icon",
                },
                {"action": "wait", "ms": 20, "detail": "Wait for Blender to open"},
                {
                    "action": "hotkey",
                    "keys": ["shift", "a"],
                    "detail": "Shift+A to open the Add menu",
                },
                {
                    "action": "click",
                    "x": 460,
                    "y": 194,
                    "detail": "Add a mesh cube",
                },
            ]
        if cells:
            return [
                {
                    "action": "click",
                    "x": cells[0],
                    "detail": f"Click cell {cells[0]}",
                }
            ]
        return [
            {
                "action": "click",
                "x": 960,
                "y": 540,
                "detail": f"Work on: {task}",
            }
        ]

    def _summary(self, task: str) -> str:
        lower = task.lower()
        if "blender" in lower or "cube" in lower:
            return "I opened Blender and added a cube. What next?"
        cells = extract_cells(task)
        if "drag" in lower and len(cells) >= 2:
            return f"I dragged from {cells[0]} to {cells[1]}. What next?"
        if cells:
            return f"I clicked {cells[0]}. What next?"
        return f"I finished: {task}. What next?"

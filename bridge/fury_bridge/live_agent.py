"""Live observe-act loop for real desktop control."""

from __future__ import annotations

import json
from typing import Any

from .actions import ActionRuntime
from .brain import complete, parse_action_json
from .config import FuryConfig
from .fake_agent import FakeAgent
from .grid import GridSpec
from .observe import observe
from .tts import speak_os
from .voice import is_affirmative, is_cancel
from .workflow import handle_print_answer, is_engineering_task, run_workflow


class LiveAgent(FakeAgent):
    """Falls back to the demo planner when no model is reachable."""

    def __init__(self, config: FuryConfig | None = None) -> None:
        super().__init__(config or FuryConfig(demo=False))
        self.config.demo = False
        self.runtime = ActionRuntime(
            dry_run=False,
            grid=GridSpec(self.config.screen_width, self.config.screen_height),
            speak_fn=speak_os,
        )

    def run_task(self, task: str):  # type: ignore[override]
        self.stopped = False
        self.paused = False
        self.busy = True
        self.last_task = task
        yield {"type": "transcript", "text": task, "final": True, "role": "user"}
        if self.pending_print and (is_affirmative(task) or is_cancel(task) or "yes" in task.lower()):
            self.pending_print = False
            for event in handle_print_answer(
                task, demo=False, filament_color=self.filament_color
            ):
                yield event
            self.busy = False
            return
        if is_engineering_task(task):
            yield {"type": "speak", "text": "On it."}
            for event in run_workflow(task, demo=False, confirm_print=True):
                if event.get("type") == "done":
                    self.pending_print = "Waiting for Yes" in str(event.get("summary", ""))
                yield event
            self.busy = False
            return
        yield {"type": "status", "state": "thinking", "message": "Looking at the screen"}
        yield {"type": "speak", "text": "On it."}

        history: list[str] = []
        for index in range(1, 13):
            while self.paused and not self.stopped:
                yield {"type": "status", "state": "paused", "message": "Paused"}
                import time

                time.sleep(0.05)
            if self.stopped:
                yield {"type": "failed", "error": "Stopped by voice command"}
                self.busy = False
                return
            observation = observe(
                demo=False,
                width=self.config.screen_width,
                height=self.config.screen_height,
            )
            yield {
                "type": "step",
                "index": index,
                "action": "observe",
                "detail": observation.notes or observation.source,
            }
            prompt = self._prompt(task, observation.to_dict(), history)
            try:
                raw = complete(self.config.brain, prompt, screenshot_png_b64=observation.screenshot_png_b64)
                spec = parse_action_json(raw)
            except Exception:
                # No reachable model: finish with the deterministic planner so the
                # desktop app still helps during first-run / offline setup.
                yield from FakeAgent.run_task(self, task)
                return
            action = spec.get("action")
            if action == "speak":
                text = str(spec.get("text", ""))
                yield {"type": "status", "state": "speaking", "message": text}
                yield {"type": "speak", "text": text}
                history.append(f"speak: {text}")
                continue
            if action == "done":
                summary = str(spec.get("summary", "Done"))
                yield {"type": "status", "state": "speaking", "message": summary}
                yield {"type": "speak", "text": summary}
                yield {"type": "done", "summary": summary}
                self.busy = False
                return
            yield {"type": "status", "state": "acting", "message": str(action)}
            try:
                result = self.runtime.execute(spec)
            except Exception as exc:  # noqa: BLE001
                yield {"type": "failed", "error": str(exc)}
                self.busy = False
                return
            yield {
                "type": "step",
                "index": index,
                "action": result.action,
                "detail": result.detail,
            }
            history.append(result.detail)

        summary = "I reached the step limit. Tell me what to do next."
        yield {"type": "speak", "text": summary}
        yield {"type": "done", "summary": summary}
        self.busy = False

    def _prompt(self, task: str, observation: dict[str, Any], history: list[str]) -> str:
        slim = {
            "width": observation["width"],
            "height": observation["height"],
            "accessibility": observation["accessibility"][:40],
            "source": observation["source"],
            "notes": observation["notes"],
        }
        return (
            f"Task: {task}\n"
            f"Wake word: {self.config.wake_word}\n"
            f"History: {json.dumps(history[-8:])}\n"
            f"Observation: {json.dumps(slim)}\n"
            "Return the next action JSON."
        )

"""Desktop action primitives used by Fury, including 3D/CAD drags."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .grid import GridSpec, resolve_xy

SpeakFn = Callable[[str], None]


@dataclass
class ActionResult:
    ok: bool
    action: str
    detail: str
    data: dict[str, Any] = field(default_factory=dict)


class ActionRuntime:
    """Executes click/drag/scroll/type/hotkey. Dry-run records instead of touching the OS."""

    def __init__(
        self,
        *,
        dry_run: bool = True,
        grid: GridSpec | None = None,
        speak_fn: SpeakFn | None = None,
    ) -> None:
        self.dry_run = dry_run
        self.grid = grid or GridSpec()
        self.speak_fn = speak_fn
        self.history: list[ActionResult] = []
        self._undo_stack: list[ActionResult] = []

    def click(
        self,
        x: Any,
        y: Any | None = None,
        button: str = "left",
        count: int = 1,
    ) -> ActionResult:
        px, py = resolve_xy(x, y, self.grid)
        button = button if button in {"left", "right", "middle"} else "left"
        count = 2 if count == 2 else 1
        detail = f"{button} click x{count} at ({px}, {py})"
        if not self.dry_run:
            self._native_click(px, py, button, count)
        return self._record("click", detail, {"x": px, "y": py, "button": button, "count": count})

    def drag(
        self,
        x1: Any,
        y1: Any,
        x2: Any,
        y2: Any,
        button: str = "left",
        duration_ms: int = 400,
    ) -> ActionResult:
        sx, sy = resolve_xy(x1, y1, self.grid)
        ex, ey = resolve_xy(x2, y2, self.grid)
        button = button if button in {"left", "right", "middle"} else "left"
        duration_ms = max(50, int(duration_ms))
        detail = f"{button}-drag ({sx}, {sy}) -> ({ex}, {ey}) in {duration_ms}ms"
        if not self.dry_run:
            self._native_drag(sx, sy, ex, ey, button, duration_ms)
        return self._record(
            "drag",
            detail,
            {
                "x1": sx,
                "y1": sy,
                "x2": ex,
                "y2": ey,
                "button": button,
                "duration_ms": duration_ms,
            },
        )

    def scroll(self, x: Any, y: Any, dx: int = 0, dy: int = 0) -> ActionResult:
        px, py = resolve_xy(x, y, self.grid)
        detail = f"scroll at ({px}, {py}) by ({int(dx)}, {int(dy)})"
        if not self.dry_run:
            self._native_scroll(px, py, int(dx), int(dy))
        return self._record("scroll", detail, {"x": px, "y": py, "dx": int(dx), "dy": int(dy)})

    def type_text(self, text: str) -> ActionResult:
        detail = f"type {text!r}"
        if not self.dry_run:
            self._native_type(text)
        return self._record("type_text", detail, {"text": text})

    def hotkey(self, keys: list[str] | str) -> ActionResult:
        if isinstance(keys, str):
            parts = [k.strip() for k in keys.replace("+", " ").split() if k.strip()]
        else:
            parts = [str(k) for k in keys]
        detail = "hotkey " + "+".join(parts)
        if not self.dry_run:
            self._native_hotkey(parts)
        return self._record("hotkey", detail, {"keys": parts})

    def wait(self, ms: int) -> ActionResult:
        ms = max(0, int(ms))
        if not self.dry_run and ms:
            import time

            time.sleep(ms / 1000)
        return self._record("wait", f"wait {ms}ms", {"ms": ms})

    def speak(self, text: str) -> ActionResult:
        if self.speak_fn:
            self.speak_fn(text)
        elif not self.dry_run:
            self._native_speak(text)
        return self._record("speak", text, {"text": text})

    def done(self, summary: str) -> ActionResult:
        return self._record("done", summary, {"summary": summary})

    def undo(self) -> ActionResult:
        if self._undo_stack:
            last = self._undo_stack.pop()
            detail = f"undo {last.action}: {last.detail}"
        else:
            detail = "undo last action"
        if not self.dry_run:
            modifier = "command" if _is_macos() else "ctrl"
            self._native_hotkey([modifier, "z"])
        return self._record("undo", detail, {})

    def execute(self, spec: dict[str, Any]) -> ActionResult:
        action = str(spec.get("action") or spec.get("type") or "").strip()
        if action == "click":
            return self.click(
                spec.get("x", spec.get("cell")),
                spec.get("y"),
                button=str(spec.get("button", "left")),
                count=int(spec.get("count", 1)),
            )
        if action == "drag":
            x1 = spec.get("x1", spec.get("from"))
            y1 = spec.get("y1")
            x2 = spec.get("x2", spec.get("to"))
            y2 = spec.get("y2")
            if isinstance(x1, str) and y1 is None:
                x1, y1 = resolve_xy(x1, None, self.grid)
            if isinstance(x2, str) and y2 is None:
                x2, y2 = resolve_xy(x2, None, self.grid)
            return self.drag(
                x1,
                y1,
                x2,
                y2,
                button=str(spec.get("button", "left")),
                duration_ms=int(spec.get("duration_ms", 400)),
            )
        if action == "scroll":
            return self.scroll(spec.get("x", 0), spec.get("y", 0), spec.get("dx", 0), spec.get("dy", 0))
        if action in {"type_text", "type"}:
            return self.type_text(str(spec.get("text", "")))
        if action == "hotkey":
            return self.hotkey(spec.get("keys", []))
        if action == "wait":
            return self.wait(int(spec.get("ms", spec.get("duration_ms", 0))))
        if action == "speak":
            return self.speak(str(spec.get("text", "")))
        if action == "done":
            return self.done(str(spec.get("summary", spec.get("text", "Done"))))
        if action == "undo":
            return self.undo()
        if action in {"launch_app", "web_lookup", "generate_cad_model", "open_in_slicer"}:
            from .workflow import execute_tool

            payload = execute_tool(spec, demo=self.dry_run)
            detail = payload.get("stl_path") or payload.get("command") or payload.get("notes") or action
            return self._record(action, str(detail), payload if isinstance(payload, dict) else {"result": payload})
        raise ValueError(f"unknown action: {action}")

    def _record(self, action: str, detail: str, data: dict[str, Any]) -> ActionResult:
        result = ActionResult(ok=True, action=action, detail=detail, data=data)
        self.history.append(result)
        if action not in {"speak", "done", "wait", "undo"}:
            self._undo_stack.append(result)
        return result

    def _native_click(self, x: int, y: int, button: str, count: int) -> None:
        pyautogui = _pyautogui()
        pyautogui.click(x=x, y=y, clicks=count, button=button)

    def _native_drag(
        self, x1: int, y1: int, x2: int, y2: int, button: str, duration_ms: int
    ) -> None:
        pyautogui = _pyautogui()
        pyautogui.moveTo(x1, y1)
        pyautogui.dragTo(x2, y2, duration=duration_ms / 1000, button=button)

    def _native_scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        pyautogui = _pyautogui()
        pyautogui.moveTo(x, y)
        if dy:
            pyautogui.scroll(dy)
        if dx:
            pyautogui.hscroll(dx)

    def _native_type(self, text: str) -> None:
        pyautogui = _pyautogui()
        pyautogui.write(text, interval=0.02)

    def _native_hotkey(self, keys: list[str]) -> None:
        pyautogui = _pyautogui()
        mapped = [_map_key(k) for k in keys]
        pyautogui.hotkey(*mapped)

    def _native_speak(self, text: str) -> None:
        from .tts import speak_os

        speak_os(text)


def _pyautogui():
    try:
        import pyautogui  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "pyautogui is required for live desktop control. Install fury-bridge[desktop]."
        ) from exc
    pyautogui.FAILSAFE = True
    return pyautogui


def _map_key(key: str) -> str:
    aliases = {
        "cmd": "command",
        "command": "command",
        "ctrl": "ctrl",
        "control": "ctrl",
        "opt": "option",
        "option": "option",
        "alt": "alt",
        "shift": "shift",
        "enter": "enter",
        "return": "enter",
        "esc": "esc",
        "escape": "esc",
    }
    return aliases.get(key.lower(), key.lower())


def _is_macos() -> bool:
    import sys

    return sys.platform == "darwin"

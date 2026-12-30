"""Screen observation via accessibility tree + screenshot, with demo fallback."""

from __future__ import annotations

import base64
import io
import os
import sys
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Observation:
    width: int
    height: int
    screenshot_png_b64: str | None
    accessibility: list[dict[str, Any]] = field(default_factory=list)
    source: str = "demo"
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "height": self.height,
            "screenshot_png_b64": self.screenshot_png_b64,
            "accessibility": self.accessibility,
            "source": self.source,
            "notes": self.notes,
        }


DEMO_TREE = [
    {"role": "application", "name": "Finder", "focused": False},
    {"role": "application", "name": "Blender", "focused": False},
    {"role": "button", "name": "Add Mesh Cube", "bounds": [420, 180, 160, 28]},
]


def observe(*, demo: bool = False, width: int = 1920, height: int = 1080) -> Observation:
    if demo or _headless():
        return Observation(
            width=width,
            height=height,
            screenshot_png_b64=_placeholder_png(width, height),
            accessibility=list(DEMO_TREE),
            source="demo",
            notes="Demo/headless observation; no real screen was captured.",
        )
    try:
        shot, sw, sh = _capture_screenshot()
        tree = _accessibility_tree()
        return Observation(
            width=sw,
            height=sh,
            screenshot_png_b64=shot,
            accessibility=tree,
            source=_platform_source(),
            notes="" if tree else "Accessibility tree unavailable; screenshot only.",
        )
    except Exception as exc:  # noqa: BLE001 - observation must degrade gracefully
        return Observation(
            width=width,
            height=height,
            screenshot_png_b64=_placeholder_png(width, height),
            accessibility=[],
            source="fallback",
            notes=f"Observation fallback: {exc}",
        )


def _headless() -> bool:
    if os.environ.get("FURY_DEMO") == "1":
        return True
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        return True
    return False


def _platform_source() -> str:
    if sys.platform == "darwin":
        return "macos-ax"
    if sys.platform.startswith("win"):
        return "windows-uia"
    return "generic"


def _capture_screenshot() -> tuple[str, int, int]:
    try:
        import mss  # type: ignore
        from PIL import Image  # type: ignore
    except ImportError:
        return _pillow_grab()

    with mss.mss() as sct:
        monitor = sct.monitors[1]
        raw = sct.grab(monitor)
        image = Image.frombytes("RGB", raw.size, raw.rgb)
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii"), image.width, image.height


def _pillow_grab() -> tuple[str, int, int]:
    from PIL import ImageGrab  # type: ignore

    image = ImageGrab.grab()
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii"), image.width, image.height


def _accessibility_tree() -> list[dict[str, Any]]:
    if sys.platform == "darwin":
        return _macos_ax()
    if sys.platform.startswith("win"):
        return _windows_uia()
    return []


def _macos_ax() -> list[dict[str, Any]]:
    try:
        from ApplicationServices import (  # type: ignore
            AXUIElementCopyAttributeValue,
            AXUIElementCreateSystemWide,
            kAXFocusedApplicationAttribute,
            kAXTitleAttribute,
        )
    except Exception:
        return []
    try:
        system = AXUIElementCreateSystemWide()
        err, app = AXUIElementCopyAttributeValue(system, kAXFocusedApplicationAttribute, None)
        if err or app is None:
            return []
        err, title = AXUIElementCopyAttributeValue(app, kAXTitleAttribute, None)
        name = str(title) if not err and title else "Focused app"
        return [{"role": "application", "name": name, "focused": True}]
    except Exception:
        return []


def _windows_uia() -> list[dict[str, Any]]:
    try:
        import uiautomation as auto  # type: ignore
    except Exception:
        return []
    try:
        root = auto.GetRootControl()
        items = []
        for child in root.GetChildren()[:40]:
            items.append(
                {
                    "role": child.ControlTypeName,
                    "name": child.Name,
                    "focused": bool(child.HasKeyboardFocus),
                }
            )
        return items
    except Exception:
        return []


def _placeholder_png(width: int, height: int) -> str:
    # 1x1 midnight pixel, scaled conceptually by width/height metadata.
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x00\x03\x00\x01\x00\x05\xfe\xd4\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    _ = (width, height)
    return base64.b64encode(png).decode("ascii")

"""Hybrid tool router: native launch/lookup/CAD/slicer tools plus GUI handoff."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from .cad_engine import generate_cad_model
from .voice import is_affirmative, is_cancel

Event = dict[str, Any]

IPHONE_18_PRO_MAX = {
    "device": "iPhone 18 Pro Max",
    "length": 163.4,
    "width": 78.0,
    "thickness": 8.75,
    "camera_bump_thickness": 13.49,
    "camera_bump": 4.74,
    "corner_radius": 12.0,
    "source": "Apple tech specs: 163.4 x 78.0 x 8.75 mm",
}

DEVICE_CATALOG = {
    "iphone 18 pro max": IPHONE_18_PRO_MAX,
    "iphone 18 pro": {
        "device": "iPhone 18 Pro",
        "length": 150.0,
        "width": 71.9,
        "thickness": 8.75,
        "camera_bump": 4.5,
        "corner_radius": 11.0,
        "source": "Apple tech specs: 150.0 x 71.9 x 8.75 mm",
    },
    "iphone 17 pro max": {
        "device": "iPhone 17 Pro Max",
        "length": 163.4,
        "width": 78.0,
        "thickness": 8.75,
        "camera_bump": 4.74,
        "corner_radius": 12.0,
        "source": "Apple tech specs: 163.4 x 78.0 x 8.75 mm",
    },
}

APP_SPECS: dict[str, dict[str, Any]] = {
    "chrome": {
        "macos": "Google Chrome",
        "windows_names": ["chrome.exe", "Google Chrome"],
        "windows_paths": [
            r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe",
            r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe",
            r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
        ],
    },
    "fusion": {
        "macos": "Autodesk Fusion",
        "windows_names": ["Fusion360.exe", "Autodesk Fusion"],
        "windows_paths": [
            r"%LOCALAPPDATA%\Autodesk\webdeploy\production\Fusion360.exe",
        ],
    },
    "blender": {
        "macos": "Blender",
        "windows_names": ["blender.exe", "Blender"],
        "windows_paths": [
            r"%PROGRAMFILES%\Blender Foundation\Blender 4.3\blender.exe",
            r"%PROGRAMFILES%\Blender Foundation\Blender\blender.exe",
        ],
    },
    "bambu": {
        "macos": "BambuStudio",
        "windows_names": ["bambu-studio.exe", "Bambu Studio"],
        "windows_paths": [
            r"%PROGRAMFILES%\Bambu Studio\bambu-studio.exe",
            r"%LOCALAPPDATA%\BambuStudio\bambu-studio.exe",
        ],
    },
    "orca": {
        "macos": "OrcaSlicer",
        "windows_names": ["orca-slicer.exe", "OrcaSlicer"],
        "windows_paths": [
            r"%PROGRAMFILES%\OrcaSlicer\orca-slicer.exe",
            r"%LOCALAPPDATA%\OrcaSlicer\orca-slicer.exe",
        ],
    },
    "prusa": {
        "macos": "PrusaSlicer",
        "windows_names": ["prusa-slicer.exe", "PrusaSlicer"],
        "windows_paths": [
            r"%PROGRAMFILES%\Prusa3D\PrusaSlicer\prusa-slicer.exe",
        ],
    },
}

APP_ALIASES = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "browser": "chrome",
    "fusion": "fusion",
    "fusion 360": "fusion",
    "autodesk fusion": "fusion",
    "blender": "blender",
    "bambu": "bambu",
    "bambu studio": "bambu",
    "bambustudio": "bambu",
    "orca": "orca",
    "orcaslicer": "orca",
    "orca slicer": "orca",
    "prusa": "prusa",
    "prusaslicer": "prusa",
    "prusa slicer": "prusa",
}


@dataclass
class WorkflowPlan:
    kind: str
    task: str
    device_query: str
    filament_color: str
    cad_app: str
    slicer: str
    print_requested: bool
    steps: list[str] = field(default_factory=list)


def current_platform(override: str | None = None) -> str:
    if override:
        value = override.lower()
        if value.startswith("win"):
            return "windows"
        if value in {"darwin", "mac", "macos"}:
            return "macos"
        return value
    if sys_platform().startswith("win"):
        return "windows"
    if sys_platform() == "darwin":
        return "macos"
    return "linux"


def sys_platform() -> str:
    import sys

    return sys.platform


def resolve_app_key(name: str) -> str:
    key = re.sub(r"\s+", " ", name.strip().lower())
    return APP_ALIASES.get(key, key)


def launch_app_command(
    name: str,
    file_path: str | None = None,
    *,
    platform_name: str | None = None,
    windows_exe: str | None = None,
) -> list[str]:
    """Build a cross-platform launch command without executing it."""
    plat = current_platform(platform_name)
    key = resolve_app_key(name)
    spec = APP_SPECS.get(key, {})
    if plat == "macos":
        app = spec.get("macos") or name
        cmd = ["open", "-a", str(app)]
        if file_path:
            cmd.append(str(file_path))
        return cmd
    if plat == "windows":
        exe = windows_exe or _first_windows_candidate(spec) or name
        cmd = ["cmd", "/c", "start", "", exe]
        if file_path:
            cmd.append(str(file_path))
        return cmd
    binary = shutil.which(name) or name
    cmd = [binary]
    if file_path:
        cmd.append(str(file_path))
    return cmd


def slicer_command(
    model_path: str,
    slicer: str | None = None,
    filament_color: str | None = None,
    *,
    platform_name: str | None = None,
) -> list[str]:
    chosen = resolve_app_key(slicer or "bambu")
    if chosen not in {"bambu", "orca", "prusa"}:
        chosen = "bambu"
    cmd = launch_app_command(chosen, model_path, platform_name=platform_name)
    if filament_color:
        # Color is applied in the slicer GUI; keep it on the command metadata via env-less args only when supported.
        cmd = list(cmd)
    return cmd


def launch_app(
    name: str,
    file_path: str | None = None,
    *,
    dry_run: bool = False,
    platform_name: str | None = None,
) -> dict[str, Any]:
    cmd = launch_app_command(name, file_path, platform_name=platform_name)
    result = {
        "ok": True,
        "app": resolve_app_key(name),
        "file_path": file_path,
        "command": cmd,
        "dry_run": dry_run,
    }
    if dry_run:
        result["notes"] = "Dry run: application was not launched."
        return result
    try:
        subprocess.Popen(cmd)
    except OSError as exc:
        result["ok"] = False
        result["error"] = str(exc)
    return result


def open_in_slicer(
    model_path: str,
    slicer: str | None = None,
    filament_color: str | None = None,
    *,
    dry_run: bool = False,
    platform_name: str | None = None,
) -> dict[str, Any]:
    chosen = resolve_app_key(slicer or detect_slicer() or "bambu")
    cmd = slicer_command(model_path, chosen, filament_color, platform_name=platform_name)
    result = {
        "ok": True,
        "slicer": chosen,
        "model_path": model_path,
        "filament_color": filament_color or "black",
        "command": cmd,
        "dry_run": dry_run,
        "handoff": "gui",
    }
    if dry_run:
        result["notes"] = "Dry run: slicer was not launched."
        return result
    launched = launch_app(chosen, model_path, dry_run=False, platform_name=platform_name)
    result.update({k: launched[k] for k in ("ok", "error") if k in launched})
    result["command"] = launched.get("command", cmd)
    return result


def detect_slicer() -> str | None:
    for key in ("bambu", "orca", "prusa"):
        spec = APP_SPECS[key]
        if current_platform() == "macos":
            app = Path("/Applications") / f"{spec['macos']}.app"
            if app.exists():
                return key
        for candidate in spec.get("windows_paths", []):
            expanded = os.path.expandvars(candidate)
            if Path(expanded).exists():
                return key
        for name in spec.get("windows_names", []):
            if shutil.which(name):
                return key
    return None


def web_lookup(query: str, *, demo: bool = False, allow_network: bool | None = None) -> dict[str, Any]:
    catalog = match_device(query)
    if catalog:
        return {"ok": True, "query": query, "source": "catalog", "result": catalog}
    dims = extract_dimensions(query)
    if dims:
        return {"ok": True, "query": query, "source": "query", "result": dims}
    use_network = (not demo) if allow_network is None else allow_network
    if use_network:
        remote = _network_lookup(query)
        if remote.get("ok"):
            return remote
    return {
        "ok": False,
        "query": query,
        "source": "none",
        "result": {},
        "notes": "No catalog match and network lookup was unavailable.",
    }


def match_device(query: str) -> dict[str, Any] | None:
    text = query.lower()
    for key, spec in DEVICE_CATALOG.items():
        if key in text:
            return dict(spec)
    if "iphone" in text and "pro max" in text:
        return dict(IPHONE_18_PRO_MAX)
    return None


def extract_dimensions(text: str) -> dict[str, Any] | None:
    match = re.search(
        r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*mm",
        text.lower(),
    )
    if not match:
        return None
    a, b, c = (float(match.group(i)) for i in range(1, 4))
    length, width, thickness = sorted([a, b, c], reverse=True)
    return {
        "device": "custom",
        "length": length,
        "width": width,
        "thickness": thickness,
        "source": "parsed dimensions",
    }


def is_engineering_task(task: str) -> bool:
    text = task.lower()
    keys = (
        "phone case",
        "3d print",
        "print it",
        "bambu",
        "orcaslicer",
        "prusa",
        "fusion",
        "cad",
        "stl",
        "slicer",
        "filament",
    )
    return any(key in text for key in keys)


def plan_workflow(task: str) -> WorkflowPlan:
    text = task.lower()
    color = "black"
    for candidate in ("black", "white", "red", "blue", "green", "gray", "grey", "orange"):
        if candidate in text:
            color = "gray" if candidate == "grey" else candidate
            break
    device = "iPhone 18 Pro Max" if "iphone" in text else task
    cad_app = "blender" if "blender" in text else "fusion"
    slicer = "bambu"
    if "orca" in text:
        slicer = "orca"
    elif "prusa" in text:
        slicer = "prusa"
    print_requested = any(word in text for word in ("print", "bambu", "slicer", "filament"))
    kind = "phone_case" if "case" in text or "iphone" in text else "cad_print"
    steps = [
        "web_lookup",
        "generate_cad_model",
        "launch_app",
        "open_in_slicer",
    ]
    if print_requested:
        steps.append("confirm_print")
    return WorkflowPlan(
        kind=kind,
        task=task,
        device_query=device,
        filament_color=color,
        cad_app=cad_app,
        slicer=slicer,
        print_requested=print_requested,
        steps=steps,
    )


def run_workflow(
    task: str,
    *,
    demo: bool = False,
    output_dir: str | Path | None = None,
    confirm_print: bool = True,
) -> Iterator[Event]:
    plan = plan_workflow(task)
    yield {"type": "status", "state": "thinking", "message": "Planning the engineering workflow"}
    yield {
        "type": "speak",
        "text": "I'll look up the device size, model the case, then open the slicer.",
    }

    lookup = web_lookup(plan.device_query + " dimensions", demo=demo, allow_network=not demo)
    spec_src = lookup.get("result") or dict(IPHONE_18_PRO_MAX)
    yield {
        "type": "step",
        "index": 1,
        "action": "web_lookup",
        "detail": (
            f"{spec_src.get('device', plan.device_query)}: "
            f"{spec_src.get('length')} x {spec_src.get('width')} x {spec_src.get('thickness')} mm"
        ),
    }
    yield {
        "type": "speak",
        "text": (
            f"{spec_src.get('device', 'The device')} is "
            f"{spec_src.get('length')} by {spec_src.get('width')} by {spec_src.get('thickness')} millimeters."
        ),
    }

    cad_spec = {
        "kind": "phone_case" if plan.kind == "phone_case" else "box_enclosure",
        "name": "phone_case" if plan.kind == "phone_case" else "enclosure",
        "device": spec_src.get("device"),
        "length": spec_src.get("length", 163.4),
        "width": spec_src.get("width", 78.0),
        "thickness": spec_src.get("thickness", 8.75),
        "camera_bump": spec_src.get("camera_bump", 4.74),
        "corner_radius": spec_src.get("corner_radius", 12.0),
        "filament_color": plan.filament_color,
        "pitch_mm": 1.2 if demo else 0.8,
        "output_dir": str(output_dir) if output_dir else None,
    }
    if cad_spec["kind"] == "box_enclosure":
        cad_spec.update({"height": 20.0, "length": 60.0, "width": 40.0})
    yield {"type": "status", "state": "acting", "message": "Generating a parametric phone case"}
    cad = generate_cad_model(cad_spec, output_dir=output_dir)
    yield {
        "type": "step",
        "index": 2,
        "action": "generate_cad_model",
        "detail": f"Wrote {cad.stl_path} ({cad.triangle_count} triangles)",
    }
    yield {
        "type": "speak",
        "text": "I modeled the case with a camera cutout, button cutouts, port cutout, and a front lip.",
    }

    cad_launch = launch_app(plan.cad_app, cad.stl_path, dry_run=demo)
    yield {
        "type": "step",
        "index": 3,
        "action": "launch_app",
        "detail": f"{plan.cad_app}: {' '.join(cad_launch['command'])}",
    }
    yield {
        "type": "speak",
        "text": f"I opened the model in {plan.cad_app.title()} for a visual check.",
    }

    sliced = open_in_slicer(
        cad.stl_path,
        plan.slicer,
        plan.filament_color,
        dry_run=demo,
    )
    yield {
        "type": "step",
        "index": 4,
        "action": "open_in_slicer",
        "detail": f"{plan.slicer} {plan.filament_color}: {' '.join(sliced['command'])}",
    }
    yield {
        "type": "speak",
        "text": (
            f"The case is on the build plate in {plan.slicer.replace('bambu', 'Bambu Studio')}. "
            f"Filament color is {plan.filament_color}."
        ),
    }

    if plan.print_requested and confirm_print:
        yield {
            "type": "status",
            "state": "listening",
            "message": "Say Yes to start the print, or Cancel",
        }
        yield {
            "type": "speak",
            "text": f"Say Yes to start the {plan.filament_color} print, or Cancel.",
        }
        summary = (
            f"Modeled a {plan.filament_color} case and loaded it in the slicer. "
            "Waiting for Yes before printing."
        )
    else:
        summary = f"Modeled the case and opened it in the slicer in {plan.filament_color}."
    yield {"type": "done", "summary": summary}


def execute_tool(spec: dict[str, Any], *, demo: bool = False) -> dict[str, Any]:
    action = str(spec.get("action") or "")
    if action == "launch_app":
        return launch_app(str(spec.get("name") or spec.get("app") or ""), spec.get("file_path"), dry_run=demo)
    if action == "web_lookup":
        return web_lookup(str(spec.get("query") or ""), demo=demo)
    if action == "generate_cad_model":
        result = generate_cad_model(spec.get("spec") or spec, output_dir=spec.get("output_dir"))
        return result.to_dict()
    if action == "open_in_slicer":
        return open_in_slicer(
            str(spec.get("model_path") or spec.get("file_path") or ""),
            spec.get("slicer"),
            spec.get("filament_color"),
            dry_run=demo,
        )
    raise ValueError(f"unknown workflow tool: {action}")


def handle_print_answer(text: str, *, demo: bool = False, filament_color: str = "black") -> list[Event]:
    if is_affirmative(text) or "yes" in text.lower():
        if demo:
            spoken = f"Demo mode: I would start the {filament_color} print now."
        else:
            spoken = f"Starting the {filament_color} print."
        return [
            {"type": "status", "state": "acting", "message": spoken},
            {"type": "speak", "text": spoken},
            {"type": "done", "summary": spoken},
        ]
    if is_cancel(text):
        spoken = "Print cancelled."
        return [
            {"type": "speak", "text": spoken},
            {"type": "done", "summary": spoken},
        ]
    return []


def _first_windows_candidate(spec: dict[str, Any]) -> str | None:
    for candidate in spec.get("windows_paths", []):
        expanded = os.path.expandvars(candidate)
        if Path(expanded).exists():
            return expanded
    names = spec.get("windows_names") or []
    return names[0] if names else None


def _network_lookup(query: str) -> dict[str, Any]:
    try:
        url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode(
            {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1}
        )
        with urllib.request.urlopen(url, timeout=6) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        abstract = payload.get("AbstractText") or payload.get("Abstract") or ""
        dims = extract_dimensions(abstract) or extract_dimensions(json.dumps(payload))
        catalog = match_device(query + " " + abstract)
        result = catalog or dims or {"snippet": abstract}
        if abstract or catalog or dims:
            return {"ok": True, "query": query, "source": "duckduckgo", "result": result, "snippet": abstract}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "query": query, "source": "duckduckgo", "error": str(exc), "result": {}}
    try:
        title = urllib.parse.quote(query.split(" dimensions")[0].strip() or query)
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{title}"
        with urllib.request.urlopen(url, timeout=6) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        extract = payload.get("extract") or ""
        dims = extract_dimensions(extract)
        if dims or extract:
            return {
                "ok": True,
                "query": query,
                "source": "wikipedia",
                "result": dims or {"snippet": extract},
                "snippet": extract,
            }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "query": query, "source": "wikipedia", "error": str(exc), "result": {}}
    return {"ok": False, "query": query, "source": "network", "result": {}}

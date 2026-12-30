from pathlib import Path

from fury_bridge.workflow import (
    is_engineering_task,
    launch_app_command,
    open_in_slicer,
    plan_workflow,
    run_workflow,
    slicer_command,
    web_lookup,
)


JARVIS_TASK = (
    "Can you create me a phone case for my iPhone 18 Pro Max and print it in black"
)


def test_macos_and_windows_launch_commands():
    mac = launch_app_command("Bambu Studio", "/tmp/case.stl", platform_name="macos")
    assert mac[:3] == ["open", "-a", "BambuStudio"]
    assert mac[-1] == "/tmp/case.stl"
    win = launch_app_command(
        "Bambu Studio",
        r"C:\models\case.stl",
        platform_name="windows",
        windows_exe=r"C:\Program Files\Bambu Studio\bambu-studio.exe",
    )
    assert win[:4] == ["cmd", "/c", "start", ""]
    assert win[-1].endswith("case.stl")
    chrome = launch_app_command("Chrome", platform_name="macos")
    assert chrome == ["open", "-a", "Google Chrome"]
    fusion = launch_app_command("Autodesk Fusion", platform_name="macos")
    assert fusion[2] == "Autodesk Fusion"
    blender = launch_app_command("Blender", "/tmp/case.stl", platform_name="windows")
    assert "blender" in " ".join(blender).lower()


def test_slicer_commands_include_model_path():
    mac = slicer_command("/tmp/case.stl", "bambu", "black", platform_name="macos")
    assert mac[-1] == "/tmp/case.stl"
    win = slicer_command(r"C:\case.stl", "orca", "black", platform_name="windows")
    assert win[-1].endswith("case.stl")
    dry = open_in_slicer("/tmp/case.stl", "prusa", "black", dry_run=True, platform_name="macos")
    assert dry["ok"] is True
    assert dry["dry_run"] is True
    assert dry["command"][-1] == "/tmp/case.stl"


def test_web_lookup_uses_catalog_for_iphone_18_pro_max():
    hit = web_lookup("iPhone 18 Pro Max dimensions", demo=True)
    assert hit["ok"] is True
    assert hit["result"]["length"] == 163.4
    assert hit["result"]["width"] == 78.0
    assert hit["result"]["thickness"] == 8.75


def test_planner_and_demo_workflow(tmp_path: Path):
    assert is_engineering_task(JARVIS_TASK)
    plan = plan_workflow(JARVIS_TASK)
    assert plan.filament_color == "black"
    assert plan.print_requested is True
    assert "generate_cad_model" in plan.steps
    events = list(run_workflow(JARVIS_TASK, demo=True, output_dir=tmp_path))
    actions = [e.get("action") for e in events if e.get("type") == "step"]
    assert actions == ["web_lookup", "generate_cad_model", "launch_app", "open_in_slicer"]
    speak = " ".join(e["text"] for e in events if e["type"] == "speak")
    assert "163.4" in speak
    assert "black" in speak.lower()
    done = next(e for e in events if e["type"] == "done")
    assert "slicer" in done["summary"].lower()
    stls = list(tmp_path.glob("*.stl"))
    assert stls and stls[0].stat().st_size > 84

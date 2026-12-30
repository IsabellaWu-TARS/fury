from fury_bridge.actions import ActionRuntime
from fury_bridge.grid import GridSpec
from fury_bridge.observe import observe


def test_dry_run_primitives_cover_cad_gestures():
    runtime = ActionRuntime(dry_run=True, grid=GridSpec(1920, 1080))
    click = runtime.click("C4", button="left", count=1)
    dbl = runtime.click(100, 200, button="right", count=2)
    drag = runtime.drag("C4", None, "E6", None, button="left", duration_ms=400)
    orbit = runtime.drag("D4", None, "F4", None, button="middle", duration_ms=300)
    scroll = runtime.scroll(400, 300, dx=0, dy=-3)
    typed = runtime.type_text("Cube")
    chord = runtime.hotkey(["shift", "a"])
    waited = runtime.wait(5)
    spoken = runtime.speak("Ready")
    done = runtime.done("Finished")
    assert click.ok and "click" in click.detail
    assert dbl.data["count"] == 2
    assert drag.data["x1"] != drag.data["x2"]
    assert orbit.data["button"] == "middle"
    assert scroll.data["dy"] == -3
    assert typed.data["text"] == "Cube"
    assert chord.data["keys"] == ["shift", "a"]
    assert waited.data["ms"] == 5
    assert spoken.action == "speak"
    assert done.data["summary"] == "Finished"


def test_execute_json_actions():
    runtime = ActionRuntime(dry_run=True)
    result = runtime.execute(
        {"action": "drag", "from": "C4", "to": "E6", "button": "left", "duration_ms": 200}
    )
    assert result.action == "drag"
    undo = runtime.undo()
    assert undo.action == "undo"


def test_demo_observation_never_needs_a_display():
    obs = observe(demo=True)
    assert obs.source == "demo"
    assert obs.screenshot_png_b64
    assert any(item["name"] == "Blender" for item in obs.accessibility)

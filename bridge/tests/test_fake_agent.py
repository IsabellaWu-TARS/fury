from fury_bridge.config import FuryConfig
from fury_bridge.fake_agent import FakeAgent
from fury_bridge.protocol import encode, parse_line


def test_blender_demo_task_is_deterministic():
    agent = FakeAgent(FuryConfig(demo=True))
    events = agent.handle({"type": "start", "task": "Open Blender and add a cube"})
    types = [e["type"] for e in events]
    assert "step" in types
    assert "speak" in types
    assert types[-2] == "done" or "done" in types
    speak = [e["text"] for e in events if e["type"] == "speak"]
    assert any("Blender" in text and "cube" in text for text in speak)
    done = next(e for e in events if e["type"] == "done")
    assert "cube" in done["summary"].lower()
    for event in events:
        parse_line(encode(event))


def test_grid_drag_and_controls():
    agent = FakeAgent()
    shown = agent.handle({"type": "toggle_grid", "visible": True})
    assert shown[0] == {"type": "grid", "visible": True}
    drag = agent.handle({"type": "start", "task": "Middle-drag from D4 to F4 to orbit"})
    steps = [e for e in drag if e["type"] == "step" and e["action"] == "drag"]
    assert steps
    assert "middle-drag" in steps[0]["detail"]
    paused = agent.handle({"type": "pause"})
    assert paused[0]["state"] == "paused"
    resumed = agent.handle({"type": "resume"})
    assert resumed[0]["state"] == "acting"
    hidden = agent.handle({"type": "toggle_grid", "visible": False})
    assert hidden[0]["visible"] is False
    stopped = agent.handle({"type": "stop"})
    assert any(e["type"] == "failed" for e in stopped)


def test_jarvis_phone_case_demo_workflow(tmp_path, monkeypatch):
    monkeypatch.setenv("FURY_OUTPUT_DIR", str(tmp_path))
    agent = FakeAgent(FuryConfig(demo=True))
    events = agent.handle(
        {
            "type": "start",
            "task": "Can you create me a phone case for my iPhone 18 Pro Max and print it in black",
        }
    )
    actions = [e.get("action") for e in events if e.get("type") == "step"]
    assert "web_lookup" in actions
    assert "generate_cad_model" in actions
    assert "open_in_slicer" in actions
    speak = " ".join(e["text"] for e in events if e["type"] == "speak")
    assert "163.4" in speak
    assert "black" in speak.lower()
    assert any(e["type"] == "done" for e in events)
    confirm = agent.handle({"type": "answer", "text": "Yes"})
    assert any("print" in str(e).lower() for e in confirm)


def test_set_config_changes_wake_word():
    agent = FakeAgent()
    events = agent.handle({"type": "set_config", "config": {"wake_word": "Hey Dragon"}})
    assert agent.config.wake_word == "Hey Dragon"
    assert "Hey Dragon" in events[0]["message"]

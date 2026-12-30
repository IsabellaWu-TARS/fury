import io
import json
import subprocess
import sys
from pathlib import Path

from fury_bridge.ipc import run_loop
from fury_bridge.protocol import parse_line

ROOT = Path(__file__).resolve().parents[2]


def test_demo_ipc_roundtrip():
    stdin = io.StringIO(
        "\n".join(
            [
                json.dumps({"type": "set_config", "config": {"wake_word": "Hey Fury"}}),
                json.dumps({"type": "toggle_grid", "visible": True}),
                json.dumps({"type": "start", "task": "Open Blender and add a cube"}),
                json.dumps({"type": "stop"}),
            ]
        )
        + "\n"
    )
    stdout = io.StringIO()
    assert run_loop(demo=True, stdin=stdin, stdout=stdout) == 0
    lines = [parse_line(line) for line in stdout.getvalue().splitlines() if line.strip()]
    types = [m["type"] for m in lines]
    assert "status" in types
    assert "grid" in types
    assert "done" in types or "speak" in types


def test_module_health_and_demo_flag():
    proc = subprocess.run(
        [sys.executable, "-m", "fury_bridge", "--demo", "--health"],
        cwd=ROOT / "bridge",
        check=True,
        capture_output=True,
        text=True,
    )
    assert "fury-bridge ok (demo)" in proc.stdout

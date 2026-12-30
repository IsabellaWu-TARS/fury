from pathlib import Path

import pytest

from fury_bridge.protocol import ProtocolError, encode, load_fixtures, parse_line

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "protocol" / "fixtures.jsonl"


def test_fixtures_parse_and_roundtrip():
    messages = load_fixtures(str(FIXTURES))
    assert len(messages) >= 20
    types = {m["type"] for m in messages}
    for required in (
        "start",
        "pause",
        "resume",
        "stop",
        "answer",
        "toggle_grid",
        "set_config",
        "status",
        "transcript",
        "step",
        "speak",
        "grid",
        "done",
        "failed",
    ):
        assert required in types
    for msg in messages:
        again = parse_line(encode(msg))
        assert again["type"] == msg["type"]


def test_rejects_unknown_and_empty_start():
    with pytest.raises(ProtocolError):
        parse_line('{"type":"explode"}')
    with pytest.raises(ProtocolError):
        parse_line('{"type":"start","task":""}')
    with pytest.raises(ProtocolError):
        parse_line("not-json")

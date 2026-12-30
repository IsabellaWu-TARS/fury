from fury_bridge.brain import parse_action_json
from fury_bridge.config import FuryConfig


def test_parse_action_json_from_fenced_model_output():
    spec = parse_action_json('```json\n{"action":"click","x":"C4"}\n```')
    assert spec["action"] == "click"
    assert spec["x"] == "C4"


def test_config_redacts_api_key():
    cfg = FuryConfig()
    cfg.apply({"brain": {"api_key": "sk-secret", "provider": "openai"}})
    dumped = cfg.to_dict()
    assert dumped["brain"]["api_key"] == "***"
    assert cfg.brain.api_key == "sk-secret"

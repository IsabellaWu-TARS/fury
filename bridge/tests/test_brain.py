import json
from pathlib import Path

from fury_bridge.brain import (
    build_anthropic_messages,
    build_openai_messages,
    is_real_screenshot,
    parse_action_json,
)
from fury_bridge.config import FuryConfig
from fury_bridge.observe import _placeholder_png
from fury_bridge.stt import whisper_status


def test_parse_action_json_from_fenced_model_output():
    spec = parse_action_json('```json\n{"action":"click","x":"C4"}\n```')
    assert spec["action"] == "click"
    assert spec["x"] == "C4"


def test_config_redacts_api_key():
    cfg = FuryConfig()
    cfg.apply({"brain": {"api_key": "sk-secret", "provider": "openai"}, "voice": {"api_key": "sk-voice"}})
    dumped = cfg.to_dict()
    assert dumped["brain"]["api_key"] == "***"
    assert dumped["voice"]["api_key"] == "***"
    assert cfg.brain.api_key == "sk-secret"
    assert cfg.voice.api_key == "sk-voice"


def test_multimodal_payload_skips_placeholder_and_includes_real_screenshot():
    placeholder = _placeholder_png(1920, 1080)
    assert is_real_screenshot(placeholder) is False
    assert is_real_screenshot(None) is False

    fake_real_png = "A" * 256
    assert is_real_screenshot(fake_real_png) is True

    oai_text_only = build_openai_messages("hello", placeholder)
    assert isinstance(oai_text_only[1]["content"], str)

    oai_vision = build_openai_messages("hello", fake_real_png)
    assert isinstance(oai_vision[1]["content"], list)
    assert oai_vision[1]["content"][1]["type"] == "image_url"
    assert oai_vision[1]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")

    anth_text_only = build_anthropic_messages("hello", placeholder)
    assert isinstance(anth_text_only[0]["content"], str)

    anth_vision = build_anthropic_messages("hello", fake_real_png)
    assert isinstance(anth_vision[0]["content"], list)
    assert anth_vision[0]["content"][0]["type"] == "image"
    assert anth_vision[0]["content"][0]["source"]["data"] == fake_real_png


def test_gemini_provider_uses_openai_compat_url():
    providers_path = Path(__file__).resolve().parents[2] / "providers.json"
    data = json.loads(providers_path.read_text(encoding="utf-8"))
    gemini = next(p for p in data["brain"] if p["id"] == "gemini")
    assert gemini["base_url"] == "https://generativelanguage.googleapis.com/v1beta/openai"


def test_whisper_status_is_honest():
    info = whisper_status("base")
    assert "installed" in info
    assert isinstance(info["message"], str) and info["message"]

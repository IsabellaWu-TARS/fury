from fury_bridge.voice import contains_wake_word, match_control, strip_wake_word


def test_default_and_custom_wake_words():
    assert contains_wake_word("Hey Fury, open Blender")
    assert contains_wake_word("hey dragon please", "Hey Dragon")
    assert not contains_wake_word("hello there")
    assert strip_wake_word("Hey Fury open Blender") == "open blender"


def test_control_commands_prefer_longer_phrases():
    assert match_control("Stop Fury").command == "stop"
    assert match_control("please pause").command == "pause"
    assert match_control("Resume").command == "resume"
    assert match_control("Undo").command == "undo"
    assert match_control("Show grid").command == "show_grid"
    assert match_control("Hide grid").command == "hide_grid"
    assert match_control("Settings").command == "settings"
    assert match_control("open blender") is None

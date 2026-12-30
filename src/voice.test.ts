import { describe, expect, it } from "vitest";
import { containsWakeWord, matchControl, stripWakeWord } from "./voice";

describe("voice", () => {
  it("matches default and custom wake words", () => {
    expect(containsWakeWord("Hey Fury, open Blender")).toBe(true);
    expect(containsWakeWord("hey dragon please", "Hey Dragon")).toBe(true);
    expect(containsWakeWord("hello there")).toBe(false);
    expect(stripWakeWord("Hey Fury open Blender")).toBe("open blender");
  });

  it("matches always-on control commands", () => {
    expect(matchControl("Stop Fury")).toBe("stop");
    expect(matchControl("please pause")).toBe("pause");
    expect(matchControl("Resume")).toBe("resume");
    expect(matchControl("Undo")).toBe("undo");
    expect(matchControl("Show grid")).toBe("show_grid");
    expect(matchControl("Hide grid")).toBe("hide_grid");
    expect(matchControl("Settings")).toBe("settings");
    expect(matchControl("open blender")).toBeNull();
  });
});

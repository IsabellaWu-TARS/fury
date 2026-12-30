import { describe, expect, it } from "vitest";
import { initialState, mascotMood, reduceEvent } from "./state";

describe("state", () => {
  it("tracks listen, act, speak, and grid events", () => {
    let state = initialState;
    state = reduceEvent(state, { type: "status", state: "listening", message: "I'm listening" });
    expect(state.agent).toBe("listening");
    expect(mascotMood(state.agent)).toBe("ears-up");
    state = reduceEvent(state, {
      type: "step",
      index: 1,
      action: "drag",
      detail: "Drag from C4 to E6",
    });
    expect(state.step).toContain("C4");
    state = reduceEvent(state, { type: "speak", text: "I opened Blender and added a cube. What next?" });
    expect(state.agent).toBe("speaking");
    state = reduceEvent(state, { type: "grid", visible: true });
    expect(state.gridVisible).toBe(true);
    state = reduceEvent(state, { type: "done", summary: "Opened Blender and added a cube" });
    expect(state.agent).toBe("idle");
    state = reduceEvent(state, { type: "status", state: "idle", message: "Say “Hey Fury”" });
    expect(state.caption).toBe("Opened Blender and added a cube");
  });
});

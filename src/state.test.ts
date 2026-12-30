import { describe, expect, it } from "vitest";
import {
  applyConfig,
  initialState,
  mascotMood,
  reduceEvent,
  shouldBarSpeakEvent,
} from "./state";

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
    expect(state.agent).toBe("acting");
    state = reduceEvent(state, { type: "grid", visible: true });
    expect(state.gridVisible).toBe(true);
    state = reduceEvent(state, { type: "speak", text: "Done." });
    expect(state.agent).toBe("speaking");
    state = reduceEvent(state, { type: "done", summary: "Finished" });
    expect(state.agent).toBe("idle");
    expect(state.caption).toBe("Finished");
  });

  it("syncs custom wake word into state and idle caption", () => {
    const updated = applyConfig(initialState, { wake_word: "Hey Nova" });
    expect(updated.wakeWord).toBe("Hey Nova");
    expect(updated.caption).toBe("Say “Hey Nova”");
  });

  it("does not double-speak bridge speak events in the bar", () => {
    expect(shouldBarSpeakEvent({ type: "speak", text: "Hello" }, true)).toBe(false);
    expect(shouldBarSpeakEvent({ type: "speak", text: "Hello" }, false)).toBe(false);
  });
});

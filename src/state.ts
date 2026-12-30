import type { AgentState, FuryEvent } from "./protocol";

export type FuryUiState = {
  agent: AgentState;
  caption: string;
  step: string;
  transcript: string;
  gridVisible: boolean;
  wakeWord: string;
  panel: "none" | "settings" | "onboarding";
  lastError: string | null;
};

export const initialState: FuryUiState = {
  agent: "idle",
  caption: "Say “Hey Fury”",
  step: "Always listening",
  transcript: "",
  gridVisible: false,
  wakeWord: "Hey Fury",
  panel: "none",
  lastError: null,
};

export function reduceEvent(state: FuryUiState, event: FuryEvent): FuryUiState {
  switch (event.type) {
    case "status": {
      const message = event.message || state.caption;
      const keepSummary =
        event.state === "idle" &&
        Boolean(state.caption) &&
        state.caption !== initialState.caption &&
        !state.caption.toLowerCase().startsWith("say") &&
        (message.toLowerCase().startsWith("say") || message === "Stopped");
      return {
        ...state,
        agent: event.state,
        caption: keepSummary ? state.caption : message,
        step: event.state === "idle" ? message : state.step,
        lastError: event.state === "idle" ? state.lastError : state.lastError,
      };
    }
    case "transcript":
      return {
        ...state,
        transcript: event.text,
        caption: event.text,
      };
    case "step":
      return {
        ...state,
        agent: state.agent === "paused" ? "paused" : "acting",
        step: event.detail || event.action,
      };
    case "speak":
      return {
        ...state,
        agent: "speaking",
        caption: event.text,
        step: "Speaking",
      };
    case "grid":
      return {
        ...state,
        gridVisible: event.visible,
        step: event.visible ? "Grid A1–H8" : state.step,
      };
    case "done":
      return {
        ...state,
        agent: "idle",
        caption: event.summary,
        step: `Say “${state.wakeWord}”`,
        lastError: null,
      };
    case "failed":
      return {
        ...state,
        agent: "idle",
        caption: event.error,
        step: "Stopped",
        lastError: event.error,
      };
    default:
      return state;
  }
}

export function mascotMood(state: AgentState): string {
  switch (state) {
    case "listening":
      return "ears-up";
    case "thinking":
      return "focused";
    case "acting":
      return "working";
    case "speaking":
      return "talking";
    case "paused":
      return "paused";
    default:
      return "idle";
  }
}

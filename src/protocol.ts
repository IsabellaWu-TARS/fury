export const COMMAND_TYPES = [
  "start",
  "pause",
  "resume",
  "stop",
  "answer",
  "toggle_grid",
  "set_config",
  "undo",
] as const;

export const EVENT_TYPES = [
  "status",
  "transcript",
  "step",
  "speak",
  "grid",
  "done",
  "failed",
] as const;

export const STATES = [
  "idle",
  "listening",
  "thinking",
  "acting",
  "speaking",
  "paused",
  "onboarding",
] as const;

export type CommandType = (typeof COMMAND_TYPES)[number];
export type EventType = (typeof EVENT_TYPES)[number];
export type AgentState = (typeof STATES)[number];

export type BrainConfig = {
  provider: string;
  model: string;
  base_url: string;
};

export type VoiceConfig = {
  stt: string;
  tts: string;
  whisper_model: string;
};

export type FuryConfig = {
  wake_word?: string;
  confirm_destructive?: boolean;
  brain?: Partial<BrainConfig>;
  voice?: Partial<VoiceConfig>;
};

export type Command =
  | { type: "start"; task: string }
  | { type: "pause" }
  | { type: "resume" }
  | { type: "stop" }
  | { type: "answer"; text: string }
  | { type: "toggle_grid"; visible?: boolean }
  | { type: "set_config"; config: FuryConfig }
  | { type: "undo" }
  | { type: "transcribe_audio"; audio_b64: string; mime?: string }
  | { type: "check_whisper"; model?: string };

export type FuryEvent =
  | { type: "status"; state: AgentState; message?: string }
  | { type: "transcript"; text: string; final?: boolean; role?: "user" | "fury" }
  | { type: "step"; index: number; action: string; detail?: string }
  | { type: "speak"; text: string }
  | { type: "grid"; visible: boolean }
  | { type: "done"; summary: string }
  | { type: "failed"; error: string };

export class ProtocolError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ProtocolError";
  }
}

export function parseLine(line: string): Command | FuryEvent {
  const text = line.trim();
  if (!text) throw new ProtocolError("empty line");
  let payload: unknown;
  try {
    payload = JSON.parse(text);
  } catch (err) {
    throw new ProtocolError(`invalid JSON: ${(err as Error).message}`);
  }
  if (!payload || typeof payload !== "object" || !("type" in payload)) {
    throw new ProtocolError("message must be an object with a type");
  }
  const msg = payload as Record<string, unknown>;
  const kind = String(msg.type);
  if ((COMMAND_TYPES as readonly string[]).includes(kind)) {
    validateCommand(msg);
    return msg as Command;
  }
  if ((EVENT_TYPES as readonly string[]).includes(kind)) {
    validateEvent(msg);
    return msg as FuryEvent;
  }
  throw new ProtocolError(`unknown type: ${kind}`);
}

export function encode(msg: Command | FuryEvent): string {
  parseLine(JSON.stringify(msg));
  return JSON.stringify(msg);
}

export function loadFixtures(text: string): Array<Command | FuryEvent> {
  return text
    .split(/\r?\n/)
    .map((line, index) => ({ line, index }))
    .filter(({ line }) => line.trim())
    .map(({ line, index }) => {
      try {
        return parseLine(line);
      } catch (err) {
        throw new ProtocolError(`fixtures:${index + 1}: ${(err as Error).message}`);
      }
    });
}

function validateCommand(msg: Record<string, unknown>): void {
  switch (msg.type) {
    case "start":
      if (typeof msg.task !== "string" || !msg.task.trim()) {
        throw new ProtocolError("start requires a non-empty task");
      }
      break;
    case "answer":
      if (typeof msg.text !== "string" || !msg.text.trim()) {
        throw new ProtocolError("answer requires text");
      }
      break;
    case "toggle_grid":
      if ("visible" in msg && typeof msg.visible !== "boolean") {
        throw new ProtocolError("toggle_grid.visible must be a boolean");
      }
      break;
    case "set_config":
      if (!msg.config || typeof msg.config !== "object") {
        throw new ProtocolError("set_config requires a config object");
      }
      break;
    default:
      break;
  }
}

function validateEvent(msg: Record<string, unknown>): void {
  switch (msg.type) {
    case "status":
      if (!(STATES as readonly string[]).includes(String(msg.state))) {
        throw new ProtocolError(`invalid status state: ${String(msg.state)}`);
      }
      break;
    case "transcript":
      if (typeof msg.text !== "string") throw new ProtocolError("transcript requires text");
      if ("final" in msg && typeof msg.final !== "boolean") {
        throw new ProtocolError("transcript.final must be a boolean");
      }
      if ("role" in msg && msg.role !== "user" && msg.role !== "fury") {
        throw new ProtocolError("transcript.role must be user or fury");
      }
      break;
    case "step":
      if (typeof msg.index !== "number" || msg.index < 1) {
        throw new ProtocolError("step.index must be a positive integer");
      }
      if (typeof msg.action !== "string" || !msg.action) {
        throw new ProtocolError("step.action is required");
      }
      break;
    case "speak":
      if (typeof msg.text !== "string" || !msg.text.trim()) {
        throw new ProtocolError("speak requires text");
      }
      break;
    case "grid":
      if (typeof msg.visible !== "boolean") {
        throw new ProtocolError("grid.visible must be a boolean");
      }
      break;
    case "done":
      if (typeof msg.summary !== "string") throw new ProtocolError("done requires summary");
      break;
    case "failed":
      if (typeof msg.error !== "string") throw new ProtocolError("failed requires error");
      break;
    default:
      break;
  }
}

export function isCommand(msg: Command | FuryEvent): msg is Command {
  return (COMMAND_TYPES as readonly string[]).includes(msg.type);
}

export function isEvent(msg: Command | FuryEvent): msg is FuryEvent {
  return (EVENT_TYPES as readonly string[]).includes(msg.type);
}

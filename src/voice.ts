export type ControlCommand =
  | "stop"
  | "pause"
  | "resume"
  | "undo"
  | "show_grid"
  | "hide_grid"
  | "settings";

const CONTROL_COMMANDS: Array<{ command: ControlCommand; phrases: string[] }> = [
  { command: "stop", phrases: ["stop fury", "stop"] },
  { command: "pause", phrases: ["pause fury", "pause"] },
  { command: "resume", phrases: ["resume fury", "resume", "continue"] },
  { command: "undo", phrases: ["undo that", "undo"] },
  { command: "show_grid", phrases: ["show grid", "show the grid"] },
  { command: "hide_grid", phrases: ["hide grid", "hide the grid"] },
  { command: "settings", phrases: ["open settings", "settings"] },
];

export function normalize(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function containsWakeWord(transcript: string, wakeWord = "Hey Fury"): boolean {
  const haystack = normalize(transcript);
  const needle = normalize(wakeWord);
  return Boolean(needle) && haystack.includes(needle);
}

export function stripWakeWord(transcript: string, wakeWord = "Hey Fury"): string {
  const haystack = normalize(transcript);
  const needle = normalize(wakeWord);
  if (haystack.startsWith(needle)) return haystack.slice(needle.length).trim();
  const idx = haystack.indexOf(needle);
  if (idx >= 0) {
    return `${haystack.slice(0, idx)} ${haystack.slice(idx + needle.length)}`.replace(/\s+/g, " ").trim();
  }
  return haystack;
}

export function matchControl(transcript: string): ControlCommand | null {
  const text = normalize(transcript);
  if (!text) return null;
  const ranked = CONTROL_COMMANDS.flatMap(({ command, phrases }) =>
    phrases.map((phrase) => ({ command, phrase, length: phrase.length })),
  ).sort((a, b) => b.length - a.length);
  for (const item of ranked) {
    if (
      text === item.phrase ||
      text.startsWith(`${item.phrase} `) ||
      text.endsWith(` ${item.phrase}`) ||
      ` ${text} `.includes(` ${item.phrase} `)
    ) {
      return item.command;
    }
  }
  return null;
}

export function isAffirmative(transcript: string): boolean {
  return ["yes", "yeah", "yep", "confirm", "do it", "ok", "okay"].includes(normalize(transcript));
}

export function isCancel(transcript: string): boolean {
  return ["no", "cancel", "never mind", "nevermind", "dont", "do not"].includes(normalize(transcript));
}

export const ONBOARDING_PHRASES = [
  "next",
  "back",
  "local model",
  "api key",
  "skip",
  "done",
] as const;

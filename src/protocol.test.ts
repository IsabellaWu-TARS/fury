import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { encode, loadFixtures, parseLine, ProtocolError } from "./protocol";

const fixtures = readFileSync(
  resolve(dirname(fileURLToPath(import.meta.url)), "../protocol/fixtures.jsonl"),
  "utf8",
);

describe("protocol", () => {
  it("parses shared fixtures used by Python and Rust", () => {
    const messages = loadFixtures(fixtures);
    expect(messages.length).toBeGreaterThan(20);
    const types = new Set(messages.map((m) => m.type));
    for (const required of [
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
    ]) {
      expect(types.has(required as never)).toBe(true);
    }
    for (const msg of messages) {
      expect(parseLine(encode(msg)).type).toBe(msg.type);
    }
  });

  it("rejects invalid lines", () => {
    expect(() => parseLine('{"type":"explode"}')).toThrow(ProtocolError);
    expect(() => parseLine('{"type":"start","task":""}')).toThrow(ProtocolError);
  });
});

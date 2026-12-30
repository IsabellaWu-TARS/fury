import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { findBrain, validateProviders, type ProvidersFile } from "./providers";

const data = JSON.parse(
  readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), "../providers.json"), "utf8"),
) as ProvidersFile;

describe("providers", () => {
  it("includes online APIs and local downloadable models", () => {
    const providers = validateProviders(data);
    expect(findBrain(providers, "ollama")?.base_url).toBe("http://localhost:11434");
    expect(findBrain(providers, "lmstudio")?.base_url).toContain("1234");
    expect(providers.voice.stt.map((p) => p.id)).toContain("openai-whisper");
    expect(providers.voice.tts.map((p) => p.id)).toContain("elevenlabs");
  });
});

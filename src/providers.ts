export type BrainProvider = {
  id: string;
  name: string;
  kind: "online" | "local";
  base_url: string;
  default_model: string;
  needs_key?: boolean;
  keychain_account?: string;
  health_url?: string;
};

export type VoiceProvider = {
  id: string;
  name: string;
  kind: "online" | "local";
  models?: string[];
  default_model?: string;
  needs_key?: boolean;
  keychain_account?: string;
};

export type ProvidersFile = {
  brain: BrainProvider[];
  voice: {
    stt: VoiceProvider[];
    tts: VoiceProvider[];
  };
};

export function validateProviders(data: ProvidersFile): ProvidersFile {
  if (!Array.isArray(data.brain) || data.brain.length < 6) {
    throw new Error("providers.json must list online and local brain providers");
  }
  const ids = new Set(data.brain.map((p) => p.id));
  for (const required of ["openai", "anthropic", "gemini", "deepseek", "openrouter", "ollama", "lmstudio"]) {
    if (!ids.has(required)) throw new Error(`missing brain provider ${required}`);
  }
  if (!data.voice?.stt?.some((p) => p.id === "local-whisper")) {
    throw new Error("local Whisper STT is required");
  }
  if (!data.voice?.tts?.some((p) => p.id === "os")) {
    throw new Error("OS TTS is required");
  }
  return data;
}

export function findBrain(data: ProvidersFile, id: string): BrainProvider | undefined {
  return data.brain.find((p) => p.id === id);
}

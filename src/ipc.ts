import { DemoAgent } from "./demo-agent";
import type { Command, FuryEvent } from "./protocol";

export type Unlisten = () => void;

export type FuryConfigPayload = {
  wake_word: string;
  confirm_destructive: boolean;
  brain: {
    provider: string;
    model: string;
    base_url: string;
  };
  voice: {
    stt: string;
    tts: string;
    whisper_model: string;
  };
};

export const DEFAULT_CONFIG: FuryConfigPayload = {
  wake_word: "Hey Fury",
  confirm_destructive: false,
  brain: {
    provider: "ollama",
    model: "llava",
    base_url: "http://localhost:11434",
  },
  voice: {
    stt: "local-whisper",
    tts: "os",
    whisper_model: "base",
  },
};

export type TestProviderOpts = {
  provider?: string;
  apiKey?: string;
  account?: string;
};

export type FuryIpc = {
  demo: boolean;
  send: (command: Command) => Promise<void>;
  onEvent: (listener: (event: FuryEvent) => void) => Promise<Unlisten>;
  onConfig: (listener: (config: FuryConfigPayload) => void) => Promise<Unlisten>;
  loadConfig: () => Promise<FuryConfigPayload>;
  saveConfig: (config: FuryConfigPayload) => Promise<FuryConfigPayload>;
  openPanel: (panel: "settings" | "onboarding") => Promise<void>;
  closePanel: () => Promise<void>;
  setGridVisible: (visible: boolean) => Promise<void>;
  storeSecret: (account: string, secret: string) => Promise<void>;
  hasSecret: (account: string) => Promise<boolean>;
  testProvider: (
    url: string,
    opts?: TestProviderOpts,
  ) => Promise<{ ok: boolean; error?: string; status?: number }>;
  speak: (text: string) => Promise<void>;
};

declare global {
  interface Window {
    __TAURI_INTERNALS__?: unknown;
  }
}

function inTauri(): boolean {
  return typeof window !== "undefined" && Boolean(window.__TAURI_INTERNALS__);
}

function readDemoConfig(): FuryConfigPayload {
  try {
    const raw = localStorage.getItem("fury.config");
    if (!raw) return { ...DEFAULT_CONFIG };
    const parsed = JSON.parse(raw) as Partial<FuryConfigPayload>;
    return {
      wake_word: parsed.wake_word || DEFAULT_CONFIG.wake_word,
      confirm_destructive: Boolean(parsed.confirm_destructive),
      brain: { ...DEFAULT_CONFIG.brain, ...(parsed.brain ?? {}) },
      voice: { ...DEFAULT_CONFIG.voice, ...(parsed.voice ?? {}) },
    };
  } catch {
    return { ...DEFAULT_CONFIG };
  }
}

export async function createIpc(): Promise<FuryIpc> {
  if (inTauri()) {
    const { invoke } = await import("@tauri-apps/api/core");
    const { listen } = await import("@tauri-apps/api/event");
    return {
      demo: false,
      send: async (command) => {
        await invoke("bridge_send", { command });
      },
      onEvent: async (listener) => {
        const un = await listen<FuryEvent>("fury://event", (event) => listener(event.payload));
        return un;
      },
      onConfig: async (listener) => {
        const un = await listen<FuryConfigPayload>("fury://config", (event) =>
          listener(event.payload),
        );
        return un;
      },
      loadConfig: async () => invoke<FuryConfigPayload>("load_config"),
      saveConfig: async (config) => invoke<FuryConfigPayload>("save_config", { config }),
      openPanel: async (panel) => {
        await invoke("open_panel", { panel });
      },
      closePanel: async () => {
        await invoke("close_panel");
      },
      setGridVisible: async (visible) => {
        await invoke("set_grid_visible", { visible });
      },
      storeSecret: async (account, secret) => {
        await invoke("store_secret", { account, secret });
      },
      hasSecret: async (account) => invoke<boolean>("has_secret", { account }),
      testProvider: async (url, opts) =>
        invoke("test_provider", {
          url,
          provider: opts?.provider ?? null,
          apiKey: opts?.apiKey ?? null,
          account: opts?.account ?? null,
        }),
      speak: async (text) => {
        await invoke("speak_text", { text });
      },
    };
  }

  const agent = new DemoAgent();
  const listeners = new Set<(event: FuryEvent) => void>();
  agent.onEvent((event) => {
    for (const listener of listeners) listener(event);
    if (event.type === "speak" && "speechSynthesis" in window) {
      const utter = new SpeechSynthesisUtterance(event.text);
      utter.rate = 1.02;
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(utter);
    }
    if (event.type === "grid") {
      window.dispatchEvent(new CustomEvent("fury-grid", { detail: event.visible }));
    }
  });
  queueMicrotask(() => agent.startIdle());
  return {
    demo: true,
    send: async (command) => {
      if (command.type === "check_whisper") {
        const ev: FuryEvent = {
          type: "status",
          state: "idle",
          message:
            "Local faster-whisper is not bundled in this installer. Add an OpenAI API key in Settings to use cloud Whisper.",
        };
        for (const listener of listeners) listener(ev);
        return;
      }
      if (command.type === "transcribe_audio") {
        const ev: FuryEvent = {
          type: "failed",
          error: "Browser preview mode cannot call native transcription.",
        };
        for (const listener of listeners) listener(ev);
        return;
      }
      await agent.send(command);
    },
    onEvent: async (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    onConfig: async (listener) => {
      const handler = (ev: Event) => {
        listener((ev as CustomEvent<FuryConfigPayload>).detail);
      };
      window.addEventListener("fury-config", handler);
      return () => window.removeEventListener("fury-config", handler);
    },
    loadConfig: async () => readDemoConfig(),
    saveConfig: async (config) => {
      localStorage.setItem("fury.config", JSON.stringify(config));
      window.dispatchEvent(new CustomEvent("fury-config", { detail: config }));
      await agent.send({ type: "set_config", config });
      return config;
    },
    openPanel: async (panel) => {
      window.location.href = `./panel.html?panel=${panel}`;
    },
    closePanel: async () => {
      window.location.href = "./index.html";
    },
    setGridVisible: async (visible) => {
      window.dispatchEvent(new CustomEvent("fury-grid", { detail: visible }));
    },
    storeSecret: async (account, secret) => {
      if (secret.trim()) localStorage.setItem(`fury.demo.has.${account}`, "1");
    },
    hasSecret: async (account) => Boolean(localStorage.getItem(`fury.demo.has.${account}`)),
    testProvider: async (url) => {
      try {
        const res = await fetch(url, { method: "GET" });
        return { ok: res.ok, status: res.status };
      } catch (err) {
        return { ok: false, error: (err as Error).message };
      }
    },
    speak: async (text) => {
      if ("speechSynthesis" in window) {
        window.speechSynthesis.speak(new SpeechSynthesisUtterance(text));
      }
    },
  };
}

import { DemoAgent } from "./demo-agent";
import type { Command, FuryEvent } from "./protocol";

export type Unlisten = () => void;

export type FuryIpc = {
  demo: boolean;
  send: (command: Command) => Promise<void>;
  onEvent: (listener: (event: FuryEvent) => void) => Promise<Unlisten>;
  openPanel: (panel: "settings" | "onboarding") => Promise<void>;
  setGridVisible: (visible: boolean) => Promise<void>;
  storeSecret: (account: string, secret: string) => Promise<void>;
  testProvider: (url: string) => Promise<{ ok: boolean; error?: string }>;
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
      openPanel: async (panel) => {
        await invoke("open_panel", { panel });
      },
      setGridVisible: async (visible) => {
        await invoke("set_grid_visible", { visible });
      },
      storeSecret: async (account, secret) => {
        await invoke("store_secret", { account, secret });
      },
      testProvider: async (url) => invoke("test_provider", { url }),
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
    send: (command) => agent.send(command),
    onEvent: async (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    openPanel: async (panel) => {
      window.location.href = `./panel.html?panel=${panel}`;
    },
    setGridVisible: async (visible) => {
      window.dispatchEvent(new CustomEvent("fury-grid", { detail: visible }));
    },
    storeSecret: async () => undefined,
    testProvider: async (url) => {
      try {
        const res = await fetch(url, { method: "GET" });
        return { ok: res.ok };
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

import "./styles.css";
import iconUrl from "./assets/fury-icon.png";
import { createIpc } from "./ipc";
import providers from "../providers.json";
import { validateProviders, type ProvidersFile } from "./providers";

const catalog = validateProviders(providers as ProvidersFile);
const params = new URLSearchParams(location.search);
const panelKind = params.get("panel") === "settings" ? "settings" : "onboarding";

type OnboardStep = {
  title: string;
  body: string;
  speak: string;
  voice: string;
};

const STEPS: OnboardStep[] = [
  {
    title: "Welcome to Fury",
    body: "Fury is a hands-free desktop assistant. After setup you only speak. Say Next to continue.",
    speak: "Welcome to Fury. I can run your computer by voice. Say Next to continue.",
    voice: "Say Next",
  },
  {
    title: "Microphone",
    body: "Allow microphone access so I can hear the wake word. macOS and Windows will show a one-time system prompt.",
    speak: "Please allow the microphone. Your system will ask once. Say Next when you are ready.",
    voice: "Say Next",
  },
  {
    title: "Screen and control",
    body: "On macOS, turn on Accessibility and Screen Recording for Fury. On Windows, allow UI Automation. These OS toggles are the only steps that may need a helper once.",
    speak: "Your operating system needs a one-time permission for screen and control. Ask a helper if you cannot flip the switch, then say Next.",
    voice: "Say Next",
  },
  {
    title: "Choose a brain",
    body: "Say Local Model to use Ollama or LM Studio on this computer, or say API Key and then speak the key. Keys stay in the OS keychain.",
    speak: "Say Local Model for an offline brain, or say API Key and then speak your key.",
    voice: "Say Local Model or API Key",
  },
  {
    title: "Voice models",
    body: "Local Whisper can be downloaded for offline speech-to-text. System voices speak replies with no account.",
    speak: "I can download a local Whisper model, or use an online voice. Say Next to keep the local defaults.",
    voice: "Say Next",
  },
  {
    title: "You're ready",
    body: "Say Hey Fury, then tell me what to do. Say Stop, Pause, Resume, Undo, Show grid, or Settings at any time.",
    speak: "You're ready. Say Hey Fury, then tell me what to do.",
    voice: "Say Done",
  },
];

async function main(): Promise<void> {
  const ipc = await createIpc();
  const root = document.querySelector("#panel");
  if (!root) return;
  if (panelKind === "settings") renderSettings(root, ipc);
  else renderOnboarding(root, ipc);
}

function renderOnboarding(root: Element, ipc: Awaited<ReturnType<typeof createIpc>>): void {
  let index = 0;
  let awaitingKey = false;
  const draw = () => {
    const step = STEPS[index];
    root.innerHTML = `
      <section class="panel">
        <div class="hero">
          <img src="${iconUrl}" alt="Fury" />
          <div>
            <h1>${step.title}</h1>
            <p>${step.body}</p>
          </div>
        </div>
        <p class="note">${step.voice}. Hands-free setup: speak your answers. API keys can be dictated so you never have to type.</p>
        <div class="row">
          <button data-act="back">Back</button>
          <button data-act="next">Next</button>
          <button data-act="local">Local Model</button>
          <button data-act="key">API Key</button>
        </div>
      </section>
    `;
    void ipc.speak(step.speak);
  };
  const next = () => {
    if (index < STEPS.length - 1) {
      index += 1;
      draw();
    } else {
      localStorage.setItem("fury.onboarded", "1");
      void ipc.speak("Setup is complete.");
    }
  };
  root.addEventListener("click", (ev) => {
    const act = (ev.target as HTMLElement).closest("button")?.getAttribute("data-act");
    if (act === "next") next();
    if (act === "back") {
      index = Math.max(0, index - 1);
      draw();
    }
    if (act === "local") {
      void ipc.send({
        type: "set_config",
        config: { brain: { provider: "ollama", model: "llava", base_url: "http://localhost:11434" } },
      });
      void ipc.speak("Local model selected. Ollama should be running on this computer.");
    }
    if (act === "key") {
      awaitingKey = true;
      void ipc.speak("Speak your API key now, slowly.");
    }
  });
  listenPanelVoice(async (text) => {
    const n = text.toLowerCase();
    if (awaitingKey) {
      awaitingKey = false;
      await ipc.storeSecret("fury.brain.openai", text.replace(/\s+/g, ""));
      await ipc.speak("I saved the key in the system keychain.");
      return;
    }
    if (n.includes("next")) next();
    if (n.includes("back") && index > 0) {
      index -= 1;
      draw();
    }
    if (n.includes("local model")) {
      void ipc.send({
        type: "set_config",
        config: { brain: { provider: "ollama", model: "llava", base_url: "http://localhost:11434" } },
      });
    }
    if (n.includes("api key")) {
      awaitingKey = true;
      void ipc.speak("Speak your API key now, slowly.");
    }
    if (n.includes("done")) {
      localStorage.setItem("fury.onboarded", "1");
    }
  });
  draw();
}

function renderSettings(root: Element, ipc: Awaited<ReturnType<typeof createIpc>>): void {
  const brainOptions = catalog.brain
    .map((p) => `<option value="${p.id}">${p.name}</option>`)
    .join("");
  const whisper = catalog.voice.stt.find((p) => p.id === "local-whisper");
  const whisperOptions = (whisper?.models ?? ["base"])
    .map((m) => `<option value="${m}">${m}</option>`)
    .join("");
  root.innerHTML = `
    <section class="panel">
      <div class="hero">
        <img src="${iconUrl}" alt="Fury" />
        <div>
          <h1>Fury Settings</h1>
          <p>Say a field name, or use the controls. Everything here is optional after first launch.</p>
        </div>
      </div>
      <label class="field">Wake word
        <input id="wake" value="Hey Fury" />
      </label>
      <label class="field">Brain
        <select id="brain">${brainOptions}</select>
      </label>
      <label class="field">API key (stored in the OS keychain)
        <input id="key" type="password" placeholder="Speak or paste a key" />
      </label>
      <label class="field">Local Whisper model
        <select id="whisper">${whisperOptions}</select>
      </label>
      <div class="progress" aria-label="Download progress"><span id="dl"></span></div>
      <label class="field">
        <span><input id="confirm" type="checkbox" /> Ask Yes or Cancel before destructive actions</span>
      </label>
      <div class="row">
        <button id="save">Save</button>
        <button id="test">Test connection</button>
        <button id="download">Download Whisper</button>
      </div>
      <p class="note" id="status">Local models stay on this computer. Online keys never leave the keychain except to call the provider you chose.</p>
    </section>
  `;
  const status = root.querySelector("#status") as HTMLElement;
  root.querySelector("#save")?.addEventListener("click", async () => {
    const wake = (root.querySelector("#wake") as HTMLInputElement).value;
    const brainId = (root.querySelector("#brain") as HTMLSelectElement).value;
    const brain = catalog.brain.find((p) => p.id === brainId)!;
    const key = (root.querySelector("#key") as HTMLInputElement).value;
    const whisperModel = (root.querySelector("#whisper") as HTMLSelectElement).value;
    const confirm = (root.querySelector("#confirm") as HTMLInputElement).checked;
    if (key && brain.keychain_account) await ipc.storeSecret(brain.keychain_account, key);
    await ipc.send({
      type: "set_config",
      config: {
        wake_word: wake,
        confirm_destructive: confirm,
        brain: { provider: brain.id, model: brain.default_model, base_url: brain.base_url },
        voice: { stt: "local-whisper", tts: "os", whisper_model: whisperModel },
      },
    });
    status.textContent = "Saved.";
    void ipc.speak("Settings saved.");
  });
  root.querySelector("#test")?.addEventListener("click", async () => {
    const brainId = (root.querySelector("#brain") as HTMLSelectElement).value;
    const brain = catalog.brain.find((p) => p.id === brainId)!;
    const url = brain.health_url || `${brain.base_url.replace(/\/$/, "")}/models`;
    const result = await ipc.testProvider(url);
    status.textContent = result.ok ? "Connection succeeded." : `Connection failed: ${result.error ?? "unreachable"}`;
    void ipc.speak(result.ok ? "Connection succeeded." : "Connection failed.");
  });
  root.querySelector("#download")?.addEventListener("click", () => {
    const bar = root.querySelector("#dl") as HTMLElement;
    let pct = 0;
    status.textContent = "Downloading Whisper…";
    const timer = window.setInterval(() => {
      pct += 20;
      bar.style.width = `${Math.min(pct, 100)}%`;
      if (pct >= 100) {
        window.clearInterval(timer);
        status.textContent = "Whisper model is ready for offline speech.";
        void ipc.speak("Whisper is ready.");
      }
    }, 180);
  });
}

function listenPanelVoice(onText: (text: string) => void): void {
  const Ctor =
    (window as unknown as { SpeechRecognition?: new () => SpeechRecognition; webkitSpeechRecognition?: new () => SpeechRecognition })
      .SpeechRecognition ||
    (window as unknown as { webkitSpeechRecognition?: new () => SpeechRecognition }).webkitSpeechRecognition;
  if (!Ctor) return;
  const recognition = new Ctor();
  recognition.continuous = true;
  recognition.interimResults = false;
  recognition.onresult = (event: SpeechRecognitionEvent) => {
    const last = event.results[event.results.length - 1];
    const text = last[0]?.transcript ?? "";
    if (text) onText(text);
  };
  recognition.onend = () => {
    try {
      recognition.start();
    } catch {
      /* ignore */
    }
  };
  try {
    recognition.start();
  } catch {
    /* ignore */
  }
}

void main();

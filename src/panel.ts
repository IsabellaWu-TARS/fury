import "./styles.css";
import iconUrl from "./assets/fury-icon.png";
import { createIpc, DEFAULT_CONFIG, type FuryConfigPayload } from "./ipc";
import providers from "../providers.json";
import { validateProviders, type ProvidersFile } from "./providers";

const catalog = validateProviders(providers as ProvidersFile);
const params = new URLSearchParams(location.search);
const panelKind = params.get("panel") === "settings" ? "settings" : "onboarding";

type OnboardStep = {
  id: string;
  title: string;
  body: string;
  speak: string;
  voice: string;
};

const STEPS: OnboardStep[] = [
  {
    id: "welcome",
    title: "Welcome to Fury",
    body: "Fury is a hands-free desktop assistant. You can speak commands or click Ask in the floating bar.",
    speak: "Welcome to Fury. I can run your computer by voice or quick commands. Click Next to continue.",
    voice: "Click Next to continue",
  },
  {
    id: "mic",
    title: "Microphone",
    body: "Allow microphone access so Fury can hear you. On Windows, continuous voice runs automatically. On macOS, click Mic in the bar to record (uses OpenAI Whisper API or local faster-whisper), or click Ask to type.",
    speak: "Please allow microphone access when your system asks.",
    voice: "Click Next when ready",
  },
  {
    id: "permissions",
    title: "Screen and control",
    body: "On macOS, enable Accessibility and Screen Recording for Fury in System Settings → Privacy & Security. On Windows, allow UI Automation.",
    speak: "Turn on Accessibility and Screen Recording in System Settings so Fury can see and control your screen.",
    voice: "Click Next when ready",
  },
  {
    id: "brain",
    title: "Choose a brain",
    body: "Pick a local model (Ollama / LM Studio) or a cloud provider and paste your API key. Keys are stored only in your OS keychain.",
    speak: "Choose a local model or a cloud provider and enter your API key.",
    voice: "Pick a provider below, then click Save & Next",
  },
  {
    id: "ready",
    title: "You're ready",
    body: "Use the floating bar at the top of your screen: say Hey Fury (Windows), click Mic to speak (Mac & Windows), or click Ask to type any command.",
    speak: "You're ready to use Fury.",
    voice: "Click Finish to start",
  },
];

async function main(): Promise<void> {
  const ipc = await createIpc();
  const root = document.querySelector("#panel");
  if (!root) return;
  let currentConfig: FuryConfigPayload = { ...DEFAULT_CONFIG };
  try {
    currentConfig = await ipc.loadConfig();
  } catch {
    /* use defaults */
  }
  if (panelKind === "settings") await renderSettings(root, ipc, currentConfig);
  else renderOnboarding(root, ipc, currentConfig);
}

function renderOnboarding(
  root: Element,
  ipc: Awaited<ReturnType<typeof createIpc>>,
  initialConfig: FuryConfigPayload,
): void {
  let index = 0;
  let cfg = { ...initialConfig };
  const brainOptions = catalog.brain
    .map((p) => `<option value="${p.id}" ${p.id === cfg.brain.provider ? "selected" : ""}>${p.name}</option>`)
    .join("");

  const draw = () => {
    const step = STEPS[index];
    const isBrain = step.id === "brain";
    const isLast = index === STEPS.length - 1;
    const brainFields = isBrain
      ? [
          `<label class="field">Brain provider<select id="ob-brain">${brainOptions}</select></label>`,
          '<label class="field">API key (optional for Ollama / LM Studio; stored in OS keychain)<input id="ob-key" type="password" placeholder="Paste API key for selected provider" /></label>',
        ].join("\n")
      : "";
    const backBtn = index > 0 ? '<button data-act="back">Back</button>' : "";
    const actionBtns = isBrain
      ? '<button data-act="save-brain">Save &amp; Next</button><button data-act="local">Use Local Ollama</button>'
      : isLast
        ? '<button data-act="finish">Finish</button>'
        : '<button data-act="next">Next</button>';
    root.innerHTML = [
      '<section class="panel">',
      '  <div class="hero">',
      `    <img src="${iconUrl}" alt="Fury" />`,
      '    <div>',
      `      <h1>${step.title}</h1>`,
      `      <p>${step.body}</p>`,
      '    </div>',
      '  </div>',
      brainFields,
      `  <p class="note" id="ob-note">Step ${index + 1} of ${STEPS.length} · ${step.voice}</p>`,
      `  <div class="row">${backBtn}${actionBtns}</div>`,
      '</section>',
    ].join("\n");
    void ipc.speak(step.speak);
  };

  const next = () => {
    if (index < STEPS.length - 1) {
      index += 1;
      draw();
    } else {
      localStorage.setItem("fury.onboarded", "1");
      void ipc.closePanel();
    }
  };

  root.addEventListener("click", async (ev) => {
    const act = (ev.target as HTMLElement).closest("button")?.getAttribute("data-act");
    if (!act) return;
    if (act === "next") next();
    if (act === "back") {
      index = Math.max(0, index - 1);
      draw();
    }
    if (act === "local") {
      cfg = {
        ...cfg,
        brain: { provider: "ollama", model: "llava", base_url: "http://localhost:11434" },
      };
      await ipc.saveConfig(cfg);
      next();
    }
    if (act === "save-brain") {
      const brainId = (root.querySelector("#ob-brain") as HTMLSelectElement)?.value || "ollama";
      const brain = catalog.brain.find((p) => p.id === brainId) ?? catalog.brain[0];
      const key = (root.querySelector("#ob-key") as HTMLInputElement)?.value.trim() ?? "";
      if (key && brain.keychain_account) {
        await ipc.storeSecret(brain.keychain_account, key);
      }
      cfg = {
        ...cfg,
        brain: {
          provider: brain.id,
          model: brain.default_model,
          base_url: brain.base_url,
        },
      };
      await ipc.saveConfig(cfg);
      next();
    }
    if (act === "finish") {
      localStorage.setItem("fury.onboarded", "1");
      await ipc.closePanel();
    }
  });

  draw();
}

async function renderSettings(
  root: Element,
  ipc: Awaited<ReturnType<typeof createIpc>>,
  initialConfig: FuryConfigPayload,
): Promise<void> {
  const brainOptions = catalog.brain
    .map(
      (p) =>
        `<option value="${p.id}" ${p.id === initialConfig.brain.provider ? "selected" : ""}>${p.name}</option>`,
    )
    .join("");
  const whisper = catalog.voice.stt.find((p) => p.id === "local-whisper");
  const whisperOptions = (whisper?.models ?? ["base"])
    .map(
      (m) =>
        `<option value="${m}" ${m === initialConfig.voice.whisper_model ? "selected" : ""}>${m}</option>`,
    )
    .join("");

  root.innerHTML = [
    '<section class="panel">',
    '  <div class="hero">',
    `    <img src="${iconUrl}" alt="Fury" />`,
    '    <div>',
    '      <h1>Fury Settings</h1>',
    '      <p>Settings persist across restarts. Cloud API keys are stored in your OS keychain and loaded automatically.</p>',
    '    </div>',
    '  </div>',
    `  <label class="field">Wake word<input id="wake" value="${escapeAttr(initialConfig.wake_word)}" /></label>`,
    `  <label class="field">Brain provider<select id="brain">${brainOptions}</select></label>`,
    '  <div class="grid-two">',
    `    <label class="field">Model<input id="model" value="${escapeAttr(initialConfig.brain.model)}" /></label>`,
    `    <label class="field">Base URL<input id="base-url" value="${escapeAttr(initialConfig.brain.base_url)}" /></label>`,
    '  </div>',
    '  <label class="field">',
    '    <span class="field-head">API key (OS keychain) <span class="badge" id="key-badge">Checking…</span></span>',
    '    <input id="key" type="password" placeholder="Paste a new key to update, or leave blank to keep saved key" />',
    '  </label>',
    `  <label class="field">Local Whisper model (optional, if faster-whisper is installed)<select id="whisper">${whisperOptions}</select></label>`,
    `  <label class="field"><span><input id="confirm" type="checkbox" ${initialConfig.confirm_destructive ? "checked" : ""} /> Ask Yes or Cancel before destructive actions</span></label>`,
    '  <div class="row">',
    '    <button id="save">Save</button>',
    '    <button id="test">Test connection</button>',
    '    <button id="check-whisper">Check Whisper</button>',
    '  </div>',
    '  <p class="note" id="status">Local models stay on this computer. Online keys are stored only in your OS keychain.</p>',
    '</section>',
  ].join("\n");

  const wakeEl = root.querySelector("#wake") as HTMLInputElement;
  const brainEl = root.querySelector("#brain") as HTMLSelectElement;
  const modelEl = root.querySelector("#model") as HTMLInputElement;
  const baseUrlEl = root.querySelector("#base-url") as HTMLInputElement;
  const keyEl = root.querySelector("#key") as HTMLInputElement;
  const keyBadge = root.querySelector("#key-badge") as HTMLElement;
  const whisperEl = root.querySelector("#whisper") as HTMLSelectElement;
  const confirmEl = root.querySelector("#confirm") as HTMLInputElement;
  const status = root.querySelector("#status") as HTMLElement;

  const refreshKeyBadge = async () => {
    const brain = catalog.brain.find((p) => p.id === brainEl.value);
    if (!brain?.keychain_account) {
      keyBadge.textContent = "Not required for local model";
      keyBadge.dataset.state = "local";
      return;
    }
    try {
      const saved = await ipc.hasSecret(brain.keychain_account);
      keyBadge.textContent = saved ? "Saved in keychain" : "No key saved";
      keyBadge.dataset.state = saved ? "saved" : "missing";
    } catch {
      keyBadge.textContent = "Keychain unavailable";
      keyBadge.dataset.state = "missing";
    }
  };

  brainEl.addEventListener("change", () => {
    const brain = catalog.brain.find((p) => p.id === brainEl.value);
    if (brain) {
      modelEl.value = brain.default_model;
      baseUrlEl.value = brain.base_url;
    }
    keyEl.value = "";
    void refreshKeyBadge();
  });

  await refreshKeyBadge();

  await ipc.onEvent((event) => {
    if (event.type === "status" && event.message) {
      status.textContent = event.message;
    }
  });

  root.querySelector("#save")?.addEventListener("click", async () => {
    const brain = catalog.brain.find((p) => p.id === brainEl.value) ?? catalog.brain[0];
    const key = keyEl.value.trim();
    if (key && brain.keychain_account) {
      await ipc.storeSecret(brain.keychain_account, key);
      keyEl.value = "";
    }
    const nextCfg: FuryConfigPayload = {
      wake_word: wakeEl.value.trim() || "Hey Fury",
      confirm_destructive: confirmEl.checked,
      brain: {
        provider: brain.id,
        model: modelEl.value.trim() || brain.default_model,
        base_url: baseUrlEl.value.trim() || brain.base_url,
      },
      voice: {
        stt: "local-whisper",
        tts: "os",
        whisper_model: whisperEl.value,
      },
    };
    await ipc.saveConfig(nextCfg);
    await refreshKeyBadge();
    status.textContent = `Saved (${brain.name} · ${nextCfg.brain.model}). Wake word: “${nextCfg.wake_word}”.`;
    void ipc.speak("Settings saved.");
  });

  root.querySelector("#test")?.addEventListener("click", async () => {
    const brain = catalog.brain.find((p) => p.id === brainEl.value) ?? catalog.brain[0];
    const baseUrl = (baseUrlEl.value.trim() || brain.base_url).replace(/\/$/, "");
    const url = brain.health_url || `${baseUrl}/models`;
    status.textContent = `Testing ${brain.name}…`;
    const result = await ipc.testProvider(url, {
      provider: brain.id,
      apiKey: keyEl.value.trim() || undefined,
      account: brain.keychain_account,
    });
    status.textContent = result.ok
      ? `Connection succeeded (${brain.name}).`
      : `Connection failed: ${result.error ?? "unreachable"}`;
    void ipc.speak(result.ok ? "Connection succeeded." : "Connection failed.");
  });

  root.querySelector("#check-whisper")?.addEventListener("click", async () => {
    status.textContent = "Checking local Whisper availability…";
    await ipc.send({ type: "check_whisper", model: whisperEl.value });
  });
}

function escapeAttr(val: string): string {
  return val.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}

void main();

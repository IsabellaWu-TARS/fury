import "./styles.css";
import iconUrl from "./assets/fury-icon-128.png";
import { createIpc } from "./ipc";
import type { FuryEvent } from "./protocol";
import { initialState, reduceEvent, type FuryUiState } from "./state";
import { containsWakeWord, matchControl, stripWakeWord } from "./voice";

const DEMO_HINT =
  new URLSearchParams(location.search).has("demo") || import.meta.env.MODE === "demo";

async function main(): Promise<void> {
  if (DEMO_HINT) document.body.classList.add("demo-body");
  const ipc = await createIpc();
  let state: FuryUiState = { ...initialState };
  const root = document.querySelector("#app");
  if (!root) return;

  root.innerHTML = `
    <div class="island" data-state="idle" id="island">
      <div class="mascot-wrap">
        <div class="ring"></div>
        <img class="mascot" alt="Fury" src="${iconUrl}" />
      </div>
      <div class="copy">
        <div class="caption" id="caption">${state.caption}</div>
        <div class="step" id="step">${state.step}</div>
      </div>
      <div class="wave" aria-hidden="true"><span></span><span></span><span></span><span></span></div>
      <div class="controls">
        <button data-cmd="grid" title="Show grid">Grid</button>
        <button data-cmd="pause" title="Pause">Pause</button>
        <button data-cmd="stop" class="danger" title="Stop">Stop</button>
        <button data-cmd="settings" title="Settings">Settings</button>
      </div>
    </div>
  `;

  const island = document.querySelector("#island") as HTMLElement;
  const caption = document.querySelector("#caption") as HTMLElement;
  const step = document.querySelector("#step") as HTMLElement;

  const render = () => {
    island.dataset.state = state.agent;
    caption.textContent = state.caption;
    step.textContent = state.step;
  };

  const apply = (event: FuryEvent) => {
    state = reduceEvent(state, event);
    render();
    if (event.type === "grid") void ipc.setGridVisible(event.visible);
    if (event.type === "speak") void ipc.speak(event.text);
  };

  await ipc.onEvent(apply);

  root.addEventListener("click", (ev) => {
    const btn = (ev.target as HTMLElement).closest("button");
    if (!btn) return;
    const cmd = btn.getAttribute("data-cmd");
    if (cmd === "grid") void ipc.send({ type: "toggle_grid" });
    if (cmd === "pause") void ipc.send({ type: state.agent === "paused" ? "resume" : "pause" });
    if (cmd === "stop") void ipc.send({ type: "stop" });
    if (cmd === "settings") void ipc.openPanel("settings");
  });

  startVoiceLoop({
    getWakeWord: () => state.wakeWord,
    onPartial: (text) => apply({ type: "transcript", text, final: false, role: "user" }),
    onFinal: async (text) => {
      apply({ type: "transcript", text, final: true, role: "user" });
      const control = matchControl(text);
      if (control === "stop") return ipc.send({ type: "stop" });
      if (control === "pause") return ipc.send({ type: "pause" });
      if (control === "resume") return ipc.send({ type: "resume" });
      if (control === "undo") return ipc.send({ type: "undo" });
      if (control === "show_grid") return ipc.send({ type: "toggle_grid", visible: true });
      if (control === "hide_grid") return ipc.send({ type: "toggle_grid", visible: false });
      if (control === "settings") return ipc.openPanel("settings");
      if (containsWakeWord(text, state.wakeWord)) {
        const rest = stripWakeWord(text, state.wakeWord);
        apply({ type: "status", state: "listening", message: "I'm listening" });
        await ipc.speak("I'm listening.");
        if (rest) await ipc.send({ type: "start", task: rest });
        return;
      }
      if (state.agent === "listening" && text.trim()) {
        await ipc.send({ type: "start", task: text });
      }
    },
  });

  if (!DEMO_HINT && !ipc.demo && !localStorage.getItem("fury.onboarded")) {
    void ipc.openPanel("onboarding");
  }

  if (ipc.demo || DEMO_HINT) {
    // Deterministic hands-free preview: wake, run a Blender task, then show the grid.
    window.setTimeout(() => {
      void (async () => {
        apply({ type: "status", state: "listening", message: "I'm listening" });
        await ipc.send({
          type: "start",
          task: "Can you create me a phone case for my iPhone 18 Pro Max and print it in black",
        });
      })();
    }, 700);
  }
}

type VoiceHandlers = {
  getWakeWord: () => string;
  onPartial: (text: string) => void;
  onFinal: (text: string) => void | Promise<void>;
};

function startVoiceLoop(handlers: VoiceHandlers): void {
  const SpeechRecognitionCtor =
    (window as unknown as { SpeechRecognition?: new () => SpeechRecognition; webkitSpeechRecognition?: new () => SpeechRecognition })
      .SpeechRecognition ||
    (window as unknown as { webkitSpeechRecognition?: new () => SpeechRecognition }).webkitSpeechRecognition;
  if (!SpeechRecognitionCtor) return;
  const recognition = new SpeechRecognitionCtor();
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.lang = "en-US";
  recognition.onresult = (event: SpeechRecognitionEvent) => {
    const last = event.results[event.results.length - 1];
    const text = last[0]?.transcript ?? "";
    if (!text) return;
    if (last.isFinal) void handlers.onFinal(text);
    else handlers.onPartial(text);
  };
  recognition.onend = () => {
    try {
      recognition.start();
    } catch {
      /* already started */
    }
  };
  try {
    recognition.start();
  } catch {
    /* microphone permission may be pending */
  }
}

void main();

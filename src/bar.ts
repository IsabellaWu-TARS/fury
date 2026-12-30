import "./styles.css";
import iconUrl from "./assets/fury-icon-128.png";
import { createIpc } from "./ipc";
import type { FuryEvent } from "./protocol";
import {
  applyConfig,
  initialState,
  reduceEvent,
  shouldBarSpeakEvent,
  type FuryUiState,
} from "./state";
import { containsWakeWord, matchControl, stripWakeWord } from "./voice";

const DEMO_HINT =
  new URLSearchParams(location.search).has("demo") || import.meta.env.MODE === "demo";

type SpeechCtor = new () => SpeechRecognition;

function getSpeechRecognitionCtor(): SpeechCtor | undefined {
  const win = window as unknown as {
    SpeechRecognition?: SpeechCtor;
    webkitSpeechRecognition?: SpeechCtor;
  };
  return win.SpeechRecognition || win.webkitSpeechRecognition;
}

async function main(): Promise<void> {
  if (DEMO_HINT) document.body.classList.add("demo-body");
  const ipc = await createIpc();
  const hasWebSpeech = Boolean(getSpeechRecognitionCtor());
  let state: FuryUiState = {
    ...initialState,
    step: hasWebSpeech ? "Mic live · Always listening" : "Click Mic to speak, or Ask to type",
  };

  try {
    const saved = await ipc.loadConfig();
    state = applyConfig(state, saved);
  } catch {
    /* keep defaults */
  }

  const root = document.querySelector("#app");
  if (!root) return;

  const micClass = hasWebSpeech ? "live" : "ptt";
  const micTitle = hasWebSpeech ? "Continuous speech active" : "Click to record a voice command";
  const micText = hasWebSpeech ? "Live" : "Mic";

  root.innerHTML = [
    '<div class="bar-shell">',
    '  <div class="island" data-state="idle" id="island">',
    '    <div class="mascot-wrap">',
    '      <div class="ring"></div>',
    `      <img class="mascot" alt="Fury" src="${iconUrl}" />`,
    '    </div>',
    '    <div class="copy">',
    `      <div class="caption" id="caption">${state.caption}</div>`,
    `      <div class="step" id="step">${state.step}</div>`,
    '    </div>',
    '    <div class="wave" aria-hidden="true"><span></span><span></span><span></span><span></span></div>',
    '    <div class="controls">',
    `      <button data-cmd="mic" id="mic-btn" class="mic-btn ${micClass}" title="${micTitle}"><span class="mic-dot"></span><span id="mic-label">${micText}</span></button>`,
    '      <button data-cmd="ask" id="ask-btn" title="Type a command">Ask</button>',
    '      <button data-cmd="grid" title="Show grid">Grid</button>',
    '      <button data-cmd="pause" title="Pause">Pause</button>',
    '      <button data-cmd="stop" class="danger" title="Stop">Stop</button>',
    '      <button data-cmd="settings" title="Settings">Settings</button>',
    '    </div>',
    '  </div>',
    '  <form class="ask-drawer" id="ask-drawer" hidden>',
    '    <input id="ask-input" type="text" placeholder="Tell Fury what to do… (press Enter)" autocomplete="off" />',
    '    <button type="submit">Run</button>',
    '  </form>',
    '</div>',
  ].join("\n");

  const island = document.querySelector("#island") as HTMLElement;
  const caption = document.querySelector("#caption") as HTMLElement;
  const step = document.querySelector("#step") as HTMLElement;
  const micBtn = document.querySelector("#mic-btn") as HTMLButtonElement;
  const micLabel = document.querySelector("#mic-label") as HTMLElement;
  const askDrawer = document.querySelector("#ask-drawer") as HTMLFormElement;
  const askInput = document.querySelector("#ask-input") as HTMLInputElement;

  const render = () => {
    island.dataset.state = state.agent;
    caption.textContent = state.caption;
    step.textContent = state.step;
  };

  let pttTriggered = false;

  const handleVoiceText = async (text: string, directTask = false): Promise<void> => {
    const cleaned = text.trim();
    if (!cleaned) return;
    const control = matchControl(cleaned);
    if (control === "stop") return ipc.send({ type: "stop" });
    if (control === "pause") return ipc.send({ type: "pause" });
    if (control === "resume") return ipc.send({ type: "resume" });
    if (control === "undo") return ipc.send({ type: "undo" });
    if (control === "show_grid") return ipc.send({ type: "toggle_grid", visible: true });
    if (control === "hide_grid") return ipc.send({ type: "toggle_grid", visible: false });
    if (control === "settings") return ipc.openPanel("settings");
    if (containsWakeWord(cleaned, state.wakeWord)) {
      const rest = stripWakeWord(cleaned, state.wakeWord);
      apply({ type: "status", state: "listening", message: "I'm listening" });
      await ipc.speak("I'm listening.");
      if (rest) await ipc.send({ type: "start", task: rest });
      return;
    }
    if (directTask || state.agent === "listening") {
      await ipc.send({ type: "start", task: cleaned });
    }
  };

  const apply = (event: FuryEvent) => {
    state = reduceEvent(state, event);
    render();
    if (event.type === "grid") void ipc.setGridVisible(event.visible);
    if (shouldBarSpeakEvent(event, !ipc.demo) && event.type === "speak") {
      void ipc.speak(event.text);
    }
    if (event.type === "transcript" && event.final && pttTriggered) {
      pttTriggered = false;
      void handleVoiceText(event.text, true);
    }
  };

  await ipc.onEvent(apply);
  await ipc.onConfig((cfg) => {
    state = applyConfig(state, cfg);
    render();
  });

  let pttRecorder: PushToTalkRecorder | null = null;
  const togglePushToTalk = async () => {
    if (pttRecorder) {
      const rec = pttRecorder;
      pttRecorder = null;
      micBtn.classList.remove("recording");
      micLabel.textContent = "Mic";
      apply({ type: "status", state: "thinking", message: "Transcribing…" });
      try {
        const audioB64 = await rec.stop();
        pttTriggered = true;
        await ipc.send({ type: "transcribe_audio", audio_b64: audioB64, mime: "audio/wav" });
      } catch (err) {
        pttTriggered = false;
        apply({ type: "failed", error: (err as Error).message || "Microphone capture failed" });
      }
      return;
    }
    try {
      pttRecorder = await startPushToTalk(() => {
        if (pttRecorder) void togglePushToTalk();
      });
      micBtn.classList.add("recording");
      micLabel.textContent = "Stop";
      apply({ type: "status", state: "listening", message: "Recording… click Stop when done" });
    } catch (err) {
      apply({
        type: "failed",
        error: (err as Error).message || "Microphone permission denied",
      });
    }
  };

  root.addEventListener("click", (ev) => {
    const btn = (ev.target as HTMLElement).closest("button");
    if (!btn) return;
    const cmd = btn.getAttribute("data-cmd");
    if (cmd === "mic") {
      if (!hasWebSpeech) {
        void togglePushToTalk();
      } else {
        apply({ type: "status", state: "listening", message: `Say “${state.wakeWord}”` });
      }
    }
    if (cmd === "ask") {
      askDrawer.hidden = !askDrawer.hidden;
      if (!askDrawer.hidden) askInput.focus();
    }
    if (cmd === "grid") void ipc.send({ type: "toggle_grid" });
    if (cmd === "pause") void ipc.send({ type: state.agent === "paused" ? "resume" : "pause" });
    if (cmd === "stop") void ipc.send({ type: "stop" });
    if (cmd === "settings") void ipc.openPanel("settings");
  });

  askDrawer.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const task = askInput.value.trim();
    if (!task) return;
    askInput.value = "";
    askDrawer.hidden = true;
    await handleVoiceText(task, true);
  });

  askInput.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") askDrawer.hidden = true;
  });

  if (hasWebSpeech) {
    startVoiceLoop({
      getWakeWord: () => state.wakeWord,
      onPartial: (text) => apply({ type: "transcript", text, final: false, role: "user" }),
      onFinal: async (text) => {
        apply({ type: "transcript", text, final: true, role: "user" });
        await handleVoiceText(text, false);
      },
    });
  }

  if (!DEMO_HINT && !ipc.demo && !localStorage.getItem("fury.onboarded")) {
    void ipc.openPanel("onboarding");
  }

  if (ipc.demo || DEMO_HINT) {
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
  const SpeechRecognitionCtor = getSpeechRecognitionCtor();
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

type PushToTalkRecorder = { stop: () => Promise<string> };

async function startPushToTalk(onAutoStop: () => void): Promise<PushToTalkRecorder> {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error("Microphone API unavailable in this window. Use Ask to type a command.");
  }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const AudioCtx =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const ctx = new AudioCtx();
  const source = ctx.createMediaStreamSource(stream);
  const processor = ctx.createScriptProcessor(4096, 1, 1);
  const chunks: Float32Array[] = [];
  processor.onaudioprocess = (ev) => {
    chunks.push(new Float32Array(ev.inputBuffer.getChannelData(0)));
  };
  source.connect(processor);
  processor.connect(ctx.destination);
  const timer = window.setTimeout(onAutoStop, 8000);
  return {
    stop: async () => {
      window.clearTimeout(timer);
      processor.disconnect();
      source.disconnect();
      stream.getTracks().forEach((t) => t.stop());
      const sampleRate = ctx.sampleRate;
      await ctx.close();
      return bytesToBase64(encodeWav16k(chunks, sampleRate));
    },
  };
}

function encodeWav16k(chunks: Float32Array[], inputRate: number): Uint8Array {
  const totalLen = chunks.reduce((acc, c) => acc + c.length, 0);
  const merged = new Float32Array(totalLen);
  let offset = 0;
  for (const c of chunks) {
    merged.set(c, offset);
    offset += c.length;
  }
  const targetRate = 16000;
  const ratio = inputRate / targetRate;
  const outLen = Math.max(1, Math.floor(merged.length / ratio));
  const buffer = new ArrayBuffer(44 + outLen * 2);
  const view = new DataView(buffer);
  const writeStr = (pos: number, s: string) => {
    for (let i = 0; i < s.length; i++) view.setUint8(pos + i, s.charCodeAt(i));
  };
  writeStr(0, "RIFF");
  view.setUint32(4, 36 + outLen * 2, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, targetRate, true);
  view.setUint32(28, targetRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, outLen * 2, true);
  for (let i = 0; i < outLen; i++) {
    const sample = Math.max(-1, Math.min(1, merged[Math.floor(i * ratio)] ?? 0));
    view.setInt16(44 + i * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
  }
  return new Uint8Array(buffer);
}

function bytesToBase64(bytes: Uint8Array): string {
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

void main();

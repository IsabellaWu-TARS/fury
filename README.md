# Fury

Fury is a cross-platform (macOS + Windows) hands-free desktop AI assistant for people who cannot use a mouse or keyboard. A small always-on-top bar sits at the top center of the screen. You speak; Fury listens, acts, and talks back.

The mascot is a cute black dragon with emerald-mint eyes.

## What you can say

- Wake word (default): **Hey Fury** — change it in Settings, for example to **Hey Dragon**
- Always-on controls, even mid-task: **Stop**, **Stop Fury**, **Pause**, **Resume**, **Undo**, **Show grid**, **Hide grid**, **Settings**
- Tasks: “Open Blender and add a cube”, “Drag from C4 to E6”, “Middle-drag from D4 to F4 to orbit”
- Engineering workflows: “Can you create me a phone case for my iPhone 18 Pro Max and print it in black”

Fury can chain native tools with GUI control: look up device dimensions, generate a millimeter-accurate phone-case STL, open Fusion or Blender, then load Bambu Studio / OrcaSlicer / PrusaSlicer. It asks **Yes** before starting a physical print.

Fury speaks back: “I opened Blender and added a cube. What next?”

## Download and self-setup

1. Download the installer for your computer:
   - macOS Apple Silicon or Intel: `.dmg`
   - Windows x64: `.exe` (NSIS) or `.msi`
2. Open Fury. The first-launch wizard talks you through setup. Say **Next**, **Local Model**, or **API Key**.
3. Grant the one-time OS permissions below. These system switches are the only steps that may need a helper if you cannot click.
4. After that, Fury is hands-free. Optional: turn on “Ask Yes or Cancel before destructive actions” in Settings.

Installers are built by GitHub Actions (see **Build installers**) and bundle the standalone `fury-bridge` engine — no separate Python install is required.

**macOS note (`v0.1.3`):**
- Because the macOS build is ad-hoc signed (not yet Apple-notarized), clear the download quarantine once after dragging `Fury.app` to Applications:
  `xattr -dr com.apple.quarantine /Applications/Fury.app && open /Applications/Fury.app`
- macOS `WKWebView` does not provide the Web Speech API, so the floating bar provides a **Mic** push-to-talk button (transcribed via OpenAI Whisper API or optional local `faster-whisper`) and an **Ask** quick-command input.

### One-time permissions

**macOS**

1. Microphone — allow when Fury asks.
2. System Settings → Privacy & Security → **Accessibility** → enable Fury.
3. System Settings → Privacy & Security → **Screen Recording** → enable Fury.

**Windows**

1. Microphone — allow desktop apps to use the microphone.
2. UI Automation is used to read controls. If a prompt appears, allow it.

API keys are stored in the OS keychain. During setup you can **speak** an API key so you do not have to type it.

## Local models (offline)

**Brain**

- [Ollama](https://ollama.com): `ollama serve` then pull a vision model such as `llava`. Fury talks to `http://localhost:11434`.
- [LM Studio](https://lmstudio.ai): start the local server on `http://localhost:1234`.

Use **Test connection** in Settings.

**Voice**

- Speech-to-text: built-in Web Speech on Windows, or click **Mic** push-to-talk (OpenAI Whisper API if an OpenAI key is saved, or optional local `faster-whisper`).
- Spoken replies: macOS `say` and Windows SAPI (system voices).

**Online APIs** (optional): OpenAI, Anthropic, Google Gemini, DeepSeek, OpenRouter, or any OpenAI-compatible endpoint. Voice: OpenAI Whisper/Realtime/TTS, Gemini Live, ElevenLabs.

## Demo mode (no real screen, no API credits)

From the repo root, with Node and Python installed:

```bash
python3 -m pip install pytest
cd bridge && python3 -m fury_bridge --demo --health
# interactive protocol demo:
python3 -m fury_bridge --demo
```

Then type a command line such as:

```json
{"type":"start","task":"Can you create me a phone case for my iPhone 18 Pro Max and print it in black"}
```

UI preview without the native shell:

```bash
npm install
npm run demo
```

Open the printed local URL. The floating bar runs the scripted phone-case workflow.

Native demo (Tauri + fake agent):

```bash
FURY_DEMO=1 npm run tauri dev -- -- --demo
```

## Development

```bash
npm install
python3 -m pip install pytest
npm run tauri dev
```

### Tests

```bash
npx tsc --noEmit
npx vitest run
cargo test --manifest-path src-tauri/Cargo.toml
python3 -m pytest bridge/tests
```

The shared protocol lives in `protocol/fixtures.jsonl` and is tested from TypeScript, Rust, and Python.

## Build installers

GitHub Actions:

- **CI** (`.github/workflows/ci.yml`) runs TypeScript, Rust, and Python tests on push/PR.
- **Release** (`.github/workflows/release.yml`) runs those tests, then builds:
  - macOS `.dmg` for Apple Silicon (`macos-15`) and Intel (`macos-15-intel`)
  - Windows `.exe` and `.msi` for x64

Trigger a build:

1. Push a tag: `git tag v0.1.0 && git push origin v0.1.0`
2. Or open the **Release** workflow and click **Run workflow** (`workflow_dispatch`).

Download the artifacts from the workflow run: `fury-macos-arm64`, `fury-macos-x64`, `fury-windows-x64`.

## Project layout

```
brand/fury-icon.png          1024×1024 app icon
src/                          TypeScript/Vite floating bar, grid, setup
src-tauri/                    Tauri 2 / Rust core, icons, tray
bridge/fury_bridge/           Python computer-use bridge
bridge/fury_bridge/cad_engine.py
bridge/fury_bridge/workflow.py
bridge/fury_bridge/fake_agent.py
protocol/fixtures.jsonl       Shared IPC fixtures
providers.json                Brain and voice providers
```

IPC is newline-delimited JSON. Commands: `start`, `pause`, `resume`, `stop`, `answer`, `toggle_grid`, `set_config`, `undo`. Events: `status`, `transcript`, `step`, `speak`, `grid`, `done`, `failed`.

## Privacy

The floating bar is excluded from screenshots where the OS supports it (`contentProtected`) so Fury does not confuse its own UI with your apps. Observation uses the accessibility tree plus a screenshot only while a task is running.

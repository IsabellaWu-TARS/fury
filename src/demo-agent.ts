import type { Command, FuryEvent } from "./protocol";

type Listener = (event: FuryEvent) => void;

export class DemoAgent {
  private listeners = new Set<Listener>();
  private gridVisible = false;
  private wakeWord = "Hey Fury";

  onEvent(listener: Listener): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  startIdle(): void {
    this.emit({ type: "status", state: "idle", message: `Say “${this.wakeWord}”` });
  }

  async send(command: Command): Promise<void> {
    if (command.type === "set_config") {
      if (command.config.wake_word) this.wakeWord = command.config.wake_word;
      this.emit({
        type: "status",
        state: "idle",
        message: `Wake word updated to ${this.wakeWord}`,
      });
      return;
    }
    if (command.type === "toggle_grid") {
      this.gridVisible = command.visible ?? !this.gridVisible;
      this.emit({ type: "grid", visible: this.gridVisible });
      this.emit({
        type: "speak",
        text: this.gridVisible ? "Grid is on. You can say a cell like C4." : "Grid is hidden.",
      });
      return;
    }
    if (command.type === "pause") {
      this.emit({ type: "status", state: "paused", message: "Paused" });
      this.emit({ type: "speak", text: "Paused. Say Resume when you want me to continue." });
      return;
    }
    if (command.type === "resume") {
      this.emit({ type: "status", state: "acting", message: "Resuming" });
      return;
    }
    if (command.type === "stop") {
      this.emit({ type: "status", state: "idle", message: "Stopped" });
      this.emit({ type: "failed", error: "Stopped by voice command" });
      return;
    }
    if (command.type === "undo") {
      this.emit({ type: "step", index: 1, action: "hotkey", detail: "Undo last action" });
      this.emit({ type: "speak", text: "Undid the last action." });
      return;
    }
    const task = command.type === "start" ? command.task : command.type === "answer" ? command.text : "";
    if (!task) return;
    await this.runTask(task);
  }

  private async runTask(task: string): Promise<void> {
    this.emit({ type: "transcript", text: task, final: true, role: "user" });
    this.emit({ type: "status", state: "thinking", message: "Planning the next step" });
    this.emit({ type: "speak", text: "On it." });
    await wait(420);
    this.emit({
      type: "step",
      index: 1,
      action: "observe",
      detail: "Demo observation of the desktop",
    });
    const steps = plan(task);
    for (const [i, step] of steps.entries()) {
      await wait(480);
      this.emit({ type: "status", state: "acting", message: step.detail });
      this.emit({ type: "step", index: i + 2, action: step.action, detail: step.detail });
    }
    const summary = summarize(task);
    this.emit({ type: "status", state: "speaking", message: "Reporting progress" });
    this.emit({ type: "speak", text: summary });
    await wait(2200);
    this.emit({ type: "done", summary });
    this.emit({ type: "status", state: "idle", message: `Say “${this.wakeWord}”` });
  }

  private emit(event: FuryEvent): void {
    for (const listener of this.listeners) listener(event);
  }
}

function plan(task: string): Array<{ action: string; detail: string }> {
  const lower = task.toLowerCase();
  if (lower.includes("drag")) {
    return [{ action: "drag", detail: task }];
  }
  if (
    lower.includes("phone case") ||
    lower.includes("iphone") ||
    lower.includes("print it") ||
    lower.includes("bambu")
  ) {
    return [
      { action: "web_lookup", detail: "iPhone 18 Pro Max: 163.4 x 78.0 x 8.75 mm" },
      { action: "generate_cad_model", detail: "Wrote parametric phone case STL" },
      { action: "launch_app", detail: "Open the STL in Fusion / Blender" },
      { action: "open_in_slicer", detail: "Load the case in Bambu Studio, black filament" },
    ];
  }
  if (lower.includes("blender") || lower.includes("cube")) {
    return [
      { action: "click", detail: "Click the Blender icon" },
      { action: "hotkey", detail: "Shift+A to open the Add menu" },
      { action: "click", detail: "Add a mesh cube" },
    ];
  }
  return [{ action: "click", detail: `Work on: ${task}` }];
}

function summarize(task: string): string {
  const lower = task.toLowerCase();
  if (lower.includes("phone case") || lower.includes("iphone") || lower.includes("print it")) {
    return "Modeled a black case and loaded it in the slicer. Say Yes to start the print, or Cancel.";
  }
  if (lower.includes("blender") || lower.includes("cube")) {
    return "I opened Blender and added a cube. What next?";
  }
  return `I finished: ${task}. What next?`;
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

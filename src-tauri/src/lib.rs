mod protocol;

use protocol::{encode, parse_line};
use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::Mutex;
use tauri::menu::{Menu, MenuItem};
use tauri::tray::TrayIconBuilder;
use tauri::window::Monitor;
use tauri::{AppHandle, Emitter, LogicalPosition, Manager};

struct BridgeState {
    child: Mutex<Option<Child>>,
    stdin: Mutex<Option<ChildStdin>>,
}

impl Default for BridgeState {
    fn default() -> Self {
        Self {
            child: Mutex::new(None),
            stdin: Mutex::new(None),
        }
    }
}

#[tauri::command]
fn bridge_send(state: tauri::State<BridgeState>, command: Value) -> Result<(), String> {
    parse_line(&command.to_string()).map_err(|err| err.to_string())?;
    let line = encode(&command).map_err(|err| err.to_string())?;
    let mut stdin = state.stdin.lock().map_err(|err| err.to_string())?;
    if let Some(stream) = stdin.as_mut() {
        writeln!(stream, "{line}").map_err(|err| err.to_string())?;
        stream.flush().map_err(|err| err.to_string())?;
        Ok(())
    } else {
        Err("Fury bridge is not running".into())
    }
}

#[tauri::command]
fn open_panel(app: AppHandle, panel: String) -> Result<(), String> {
    let window = app
        .get_webview_window("panel")
        .ok_or_else(|| "panel window missing".to_string())?;
    let url = format!("panel.html?panel={panel}");
    window
        .eval(&format!("window.location.replace('{url}')"))
        .map_err(|err| err.to_string())?;
    window.show().map_err(|err| err.to_string())?;
    window.set_focus().map_err(|err| err.to_string())?;
    Ok(())
}

#[tauri::command]
fn set_grid_visible(app: AppHandle, visible: bool) -> Result<(), String> {
    let window = app
        .get_webview_window("grid")
        .ok_or_else(|| "grid window missing".to_string())?;
    if visible {
        window.show().map_err(|err| err.to_string())?;
        let _ = window.set_ignore_cursor_events(true);
        let _ = window.set_always_on_top(true);
    } else {
        window.hide().map_err(|err| err.to_string())?;
    }
    Ok(())
}

#[tauri::command]
fn store_secret(account: String, secret: String) -> Result<(), String> {
    let entry = keyring::Entry::new("fury", &account).map_err(|err| err.to_string())?;
    entry.set_password(&secret).map_err(|err| err.to_string())
}

#[tauri::command]
fn read_secret(account: String) -> Result<String, String> {
    let entry = keyring::Entry::new("fury", &account).map_err(|err| err.to_string())?;
    entry.get_password().map_err(|err| err.to_string())
}

#[tauri::command]
fn test_provider(url: String) -> Result<Value, String> {
    match ureq::get(&url).timeout(std::time::Duration::from_secs(3)).call() {
        Ok(resp) => Ok(json!({ "ok": resp.status() < 400, "status": resp.status() })),
        Err(err) => Ok(json!({ "ok": false, "error": err.to_string() })),
    }
}

#[tauri::command]
fn speak_text(text: String) -> Result<(), String> {
    speak_os(&text);
    Ok(())
}

pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .manage(BridgeState::default())
        .invoke_handler(tauri::generate_handler![
            bridge_send,
            open_panel,
            set_grid_visible,
            store_secret,
            read_secret,
            test_provider,
            speak_text
        ])
        .setup(|app| {
            position_bar(app.handle())?;
            if let Some(grid) = app.get_webview_window("grid") {
                let _ = grid.set_ignore_cursor_events(true);
                let _ = grid.set_content_protected(true);
            }
            if let Some(bar) = app.get_webview_window("bar") {
                let _ = bar.set_content_protected(true);
                let _ = bar.set_always_on_top(true);
            }
            build_tray(app.handle())?;
            start_bridge(app.handle().clone())?;
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running Fury");
}

fn position_bar(app: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    let bar = app.get_webview_window("bar").ok_or("bar window missing")?;
    if let Some(monitor) = bar.current_monitor()? {
        place_on_monitor(&bar, &monitor)?;
    }
    Ok(())
}

fn place_on_monitor(
    bar: &tauri::WebviewWindow,
    monitor: &Monitor,
) -> Result<(), Box<dyn std::error::Error>> {
    let size = monitor.size();
    let scale = monitor.scale_factor();
    let screen_w = size.width as f64 / scale;
    let win = bar.outer_size()?;
    let win_w = win.width as f64 / scale;
    let x = ((screen_w - win_w) / 2.0).max(0.0);
    // Sit just under the MacBook camera notch / at the top center on Windows.
    let y = if cfg!(target_os = "macos") { 8.0 } else { 12.0 };
    bar.set_position(LogicalPosition::new(x, y))?;
    Ok(())
}

fn build_tray(app: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    let show = MenuItem::with_id(app, "show", "Show Fury", true, None::<&str>)?;
    let settings = MenuItem::with_id(app, "settings", "Settings", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit Fury", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&show, &settings, &quit])?;
    let icon = app.default_window_icon().cloned();
    let mut builder = TrayIconBuilder::new().menu(&menu).tooltip("Fury");
    if let Some(icon) = icon {
        builder = builder.icon(icon);
    }
    builder
        .on_menu_event(|app, event| match event.id.as_ref() {
            "show" => {
                if let Some(bar) = app.get_webview_window("bar") {
                    let _ = bar.show();
                }
            }
            "settings" => {
                let _ = open_panel(app.clone(), "settings".into());
            }
            "quit" => {
                app.exit(0);
            }
            _ => {}
        })
        .build(app)?;
    Ok(())
}

fn start_bridge(app: AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    let demo = std::env::var("FURY_DEMO").ok().as_deref() == Some("1")
        || std::env::args().any(|arg| arg == "--demo");
    let python = find_python();
    let bridge_dir = find_bridge_dir();
    let mut cmd = Command::new(&python);
    cmd.arg("-m")
        .arg("fury_bridge")
        .current_dir(&bridge_dir)
        .env("PYTHONPATH", &bridge_dir)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit());
    if demo {
        cmd.arg("--demo").env("FURY_DEMO", "1");
    }
    let mut child = match cmd.spawn() {
        Ok(child) => child,
        Err(err) => {
            let _ = app.emit(
                "fury://event",
                json!({"type":"failed","error": format!("Could not start Python bridge: {err}")}),
            );
            return Ok(());
        }
    };
    let stdout = child.stdout.take().ok_or("bridge stdout missing")?;
    let stdin = child.stdin.take().ok_or("bridge stdin missing")?;
    {
        let state = app.state::<BridgeState>();
        *state.stdin.lock().unwrap() = Some(stdin);
        *state.child.lock().unwrap() = Some(child);
    }
    std::thread::spawn(move || {
        let reader = BufReader::new(stdout);
        for line in reader.lines().flatten() {
            if let Ok(value) = parse_line(&line) {
                let _ = app.emit("fury://event", value.clone());
                if value.get("type").and_then(Value::as_str) == Some("speak") {
                    if let Some(text) = value.get("text").and_then(Value::as_str) {
                        speak_os(text);
                    }
                }
                if value.get("type").and_then(Value::as_str) == Some("grid") {
                    if let Some(visible) = value.get("visible").and_then(Value::as_bool) {
                        let _ = set_grid_visible(app.clone(), visible);
                    }
                }
            }
        }
    });
    Ok(())
}

fn find_python() -> String {
    if let Ok(custom) = std::env::var("FURY_PYTHON") {
        return custom;
    }
    for candidate in ["python3", "python"] {
        if Command::new(candidate)
            .arg("--version")
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
            .map(|s| s.success())
            .unwrap_or(false)
        {
            return candidate.to_string();
        }
    }
    "python3".into()
}

fn find_bridge_dir() -> PathBuf {
    if let Ok(custom) = std::env::var("FURY_BRIDGE_DIR") {
        return PathBuf::from(custom);
    }
    let manifest = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let dev = manifest.join("../bridge");
    if dev.exists() {
        return dev;
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let bundled = dir.join("bridge");
            if bundled.exists() {
                return bundled;
            }
        }
    }
    PathBuf::from("bridge")
}

fn speak_os(text: &str) {
    let text = text.trim();
    if text.is_empty() {
        return;
    }
    #[cfg(target_os = "macos")]
    {
        let _ = Command::new("say").arg(text).spawn();
    }
    #[cfg(target_os = "windows")]
    {
        let escaped = text.replace('\'', "''");
        let script = format!(
            "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{escaped}')"
        );
        let _ = Command::new("powershell")
            .args(["-NoProfile", "-Command", &script])
            .spawn();
    }
    #[cfg(all(not(target_os = "macos"), not(target_os = "windows")))]
    {
        let _ = Command::new("espeak").arg(text).spawn();
    }
}

use serde_json::Value;

pub const COMMAND_TYPES: &[&str] = &[
    "start",
    "pause",
    "resume",
    "stop",
    "answer",
    "toggle_grid",
    "set_config",
    "undo",
    "transcribe_audio",
    "check_whisper",
];

pub const EVENT_TYPES: &[&str] = &[
    "status",
    "transcript",
    "step",
    "speak",
    "grid",
    "done",
    "failed",
];

pub const STATES: &[&str] = &[
    "idle",
    "listening",
    "thinking",
    "acting",
    "speaking",
    "paused",
    "onboarding",
];

#[derive(Debug, thiserror::Error)]
pub enum ProtocolError {
    #[error("{0}")]
    Message(String),
}

pub fn parse_line(line: &str) -> Result<Value, ProtocolError> {
    let text = line.trim();
    if text.is_empty() {
        return Err(ProtocolError::Message("empty line".into()));
    }
    let value: Value = serde_json::from_str(text)
        .map_err(|err| ProtocolError::Message(format!("invalid JSON: {err}")))?;
    validate(&value)?;
    Ok(value)
}

pub fn encode(value: &Value) -> Result<String, ProtocolError> {
    validate(value)?;
    serde_json::to_string(value).map_err(|err| ProtocolError::Message(err.to_string()))
}

pub fn validate(value: &Value) -> Result<(), ProtocolError> {
    let obj = value
        .as_object()
        .ok_or_else(|| ProtocolError::Message("message must be an object with a type".into()))?;
    let kind = obj
        .get("type")
        .and_then(Value::as_str)
        .ok_or_else(|| ProtocolError::Message("message must be an object with a type".into()))?;
    if COMMAND_TYPES.contains(&kind) {
        validate_command(kind, obj)
    } else if EVENT_TYPES.contains(&kind) {
        validate_event(kind, obj)
    } else {
        Err(ProtocolError::Message(format!("unknown type: {kind}")))
    }
}

fn validate_command(kind: &str, obj: &serde_json::Map<String, Value>) -> Result<(), ProtocolError> {
    match kind {
        "start" => {
            let task = obj.get("task").and_then(Value::as_str).unwrap_or("");
            if task.trim().is_empty() {
                return Err(ProtocolError::Message("start requires a non-empty task".into()));
            }
        }
        "answer" => {
            let text = obj.get("text").and_then(Value::as_str).unwrap_or("");
            if text.trim().is_empty() {
                return Err(ProtocolError::Message("answer requires text".into()));
            }
        }
        "toggle_grid" => {
            if let Some(visible) = obj.get("visible") {
                if !visible.is_boolean() {
                    return Err(ProtocolError::Message(
                        "toggle_grid.visible must be a boolean".into(),
                    ));
                }
            }
        }
        "set_config" => {
            if !obj.get("config").map(Value::is_object).unwrap_or(false) {
                return Err(ProtocolError::Message(
                    "set_config requires a config object".into(),
                ));
            }
        }
        "transcribe_audio" => {
            let audio = obj.get("audio_b64").and_then(Value::as_str).unwrap_or("");
            if audio.trim().is_empty() {
                return Err(ProtocolError::Message(
                    "transcribe_audio requires audio_b64".into(),
                ));
            }
        }
        "check_whisper" => {}
        _ => {}
    }
    Ok(())
}

fn validate_event(kind: &str, obj: &serde_json::Map<String, Value>) -> Result<(), ProtocolError> {
    match kind {
        "status" => {
            let state = obj.get("state").and_then(Value::as_str).unwrap_or("");
            if !STATES.contains(&state) {
                return Err(ProtocolError::Message(format!("invalid status state: {state}")));
            }
        }
        "transcript" => {
            if !obj.get("text").map(Value::is_string).unwrap_or(false) {
                return Err(ProtocolError::Message("transcript requires text".into()));
            }
        }
        "step" => {
            let index_ok = obj
                .get("index")
                .and_then(Value::as_i64)
                .map(|n| n >= 1)
                .unwrap_or(false);
            let action_ok = obj
                .get("action")
                .and_then(Value::as_str)
                .map(|s| !s.is_empty())
                .unwrap_or(false);
            if !index_ok {
                return Err(ProtocolError::Message(
                    "step.index must be a positive integer".into(),
                ));
            }
            if !action_ok {
                return Err(ProtocolError::Message("step.action is required".into()));
            }
        }
        "speak" => {
            let text = obj.get("text").and_then(Value::as_str).unwrap_or("");
            if text.trim().is_empty() {
                return Err(ProtocolError::Message("speak requires text".into()));
            }
        }
        "grid" => {
            if !obj.get("visible").map(Value::is_boolean).unwrap_or(false) {
                return Err(ProtocolError::Message("grid.visible must be a boolean".into()));
            }
        }
        "done" => {
            if !obj.get("summary").map(Value::is_string).unwrap_or(false) {
                return Err(ProtocolError::Message("done requires summary".into()));
            }
        }
        "failed" => {
            if !obj.get("error").map(Value::is_string).unwrap_or(false) {
                return Err(ProtocolError::Message("failed requires error".into()));
            }
        }
        _ => {}
    }
    Ok(())
}

#[cfg(test)]
pub fn load_fixtures(path: &std::path::Path) -> Result<Vec<Value>, ProtocolError> {
    let text =
        std::fs::read_to_string(path).map_err(|err| ProtocolError::Message(err.to_string()))?;
    let mut out = Vec::new();
    for (idx, line) in text.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }
        match parse_line(line) {
            Ok(value) => out.push(value),
            Err(err) => {
                return Err(ProtocolError::Message(format!(
                    "{}:{}: {err}",
                    path.display(),
                    idx + 1
                )))
            }
        }
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    fn fixtures_path() -> PathBuf {
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../protocol/fixtures.jsonl")
    }

    #[test]
    fn fixtures_parse_and_roundtrip() {
        let messages = load_fixtures(&fixtures_path()).expect("fixtures");
        assert!(messages.len() >= 20);
        let mut types = std::collections::BTreeSet::new();
        for msg in &messages {
            types.insert(msg.get("type").and_then(Value::as_str).unwrap().to_string());
            let encoded = encode(msg).unwrap();
            let again = parse_line(&encoded).unwrap();
            assert_eq!(again.get("type"), msg.get("type"));
        }
        for required in [
            "start",
            "pause",
            "resume",
            "stop",
            "answer",
            "toggle_grid",
            "set_config",
            "status",
            "transcript",
            "step",
            "speak",
            "grid",
            "done",
            "failed",
        ] {
            assert!(types.contains(required), "missing {required}");
        }
    }

    #[test]
    fn rejects_invalid_messages() {
        assert!(parse_line(r#"{"type":"explode"}"#).is_err());
        assert!(parse_line(r#"{"type":"start","task":""}"#).is_err());
        assert!(parse_line("not-json").is_err());
    }
}

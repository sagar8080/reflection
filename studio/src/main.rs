use serde_json::Value;
use std::{
    io::Write,
    path::{Path, PathBuf},
    process::{Command, Stdio},
    sync::Mutex,
};
use tauri::{DragDropEvent, Emitter, Manager, WindowEvent};
use tempfile::TempDir;

#[derive(Default)]
struct Session {
    pending: Mutex<Option<PathBuf>>,
    active: Mutex<Option<TempDir>>,
}

fn python(script: &str) -> Command {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    let root = dir.parent().unwrap();
    let local = root.join(".venv/bin/python3");
    let interpreter = std::env::var_os("REFLECTION_PYTHON")
        .map(PathBuf::from)
        .unwrap_or_else(|| {
            if local.exists() {
                local
            } else {
                root.join("../pulse-venv/bin/python3")
            }
        });
    let mut cmd = Command::new(interpreter);
    cmd.env("PYTHONPATH", root.join(".local/python"))
        .env("PYTHONNOUSERSITE", "1")
        .arg(dir.join(script));
    cmd
}

fn output(cmd: &mut Command, input: &str) -> Result<Vec<u8>, String> {
    let mut child = cmd
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| format!("Could not start the Python worker. Check REFLECTION_PYTHON. {e}"))?;
    child
        .stdin
        .take()
        .unwrap()
        .write_all(input.as_bytes())
        .map_err(|e| e.to_string())?;
    let out = child.wait_with_output().map_err(|e| e.to_string())?;
    if !out.status.success() {
        let error = String::from_utf8_lossy(&out.stderr);
        return Err(if error.is_empty() {
            "The observation worker stopped.".into()
        } else {
            error.trim().to_owned()
        });
    }
    Ok(out.stdout)
}

#[tauri::command]
fn choose_video(state: tauri::State<Session>) -> bool {
    let file = rfd::FileDialog::new()
        .add_filter("Movie", &["mp4", "mov", "m4v"])
        .pick_file();
    let selected = file.is_some();
    *state.pending.lock().unwrap() = file;
    selected
}

#[tauri::command]
async fn load_clip(app: tauri::AppHandle, sample: bool) -> Result<Value, String> {
    // Only accept native drops and picker selections, never a webview-provided path.
    let selection = app.state::<Session>().pending.lock().unwrap().take();
    tauri::async_runtime::spawn_blocking(move || {
        let dir = tempfile::tempdir().map_err(|e| e.to_string())?;
        let path = if sample {
            let movie = dir.path().join("Daybreak.mp4");
            output(python("sample.py").arg(&movie), "")?;
            movie
        } else {
            selection.ok_or("Drop a single video file or choose Open video.")?
        };
        let ext = path
            .extension()
            .unwrap_or_default()
            .to_string_lossy()
            .to_lowercase();
        if !path.is_file() || !matches!(ext.as_str(), "mp4" | "mov" | "m4v") {
            return Err("Choose a local MP4, MOV or M4V video.".into());
        }
        let db = dir.path().join("observations.duckdb");
        let bytes = output(python("observe.py").arg("index").arg(db).arg(&path), "")?;
        let mut data: Value = serde_json::from_slice(&bytes).map_err(|e| e.to_string())?;
        data["examples"] =
            serde_json::from_str(include_str!("../presets.json")).map_err(|e| e.to_string())?;
        app.asset_protocol_scope()
            .allow_file(&path)
            .map_err(|e| e.to_string())?;
        data["path"] = Value::from(path.to_string_lossy().to_string());
        *app.state::<Session>().active.lock().unwrap() = Some(dir);
        Ok(data)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn query(app: tauri::AppHandle, sql: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let session = app.state::<Session>();
        let active = session.active.lock().unwrap();
        let dir = active.as_ref().ok_or("Open a video first.")?;
        let db = dir.path().join("observations.duckdb");
        let bytes = output(python("observe.py").arg("query").arg(db), &sql)?;
        serde_json::from_slice(&bytes).map_err(|e| e.to_string())
    })
    .await
    .map_err(|e| e.to_string())?
}

fn main() {
    tauri::Builder::default()
        .manage(Session::default())
        .on_window_event(|window, event| match event {
            WindowEvent::DragDrop(DragDropEvent::Drop { paths, .. }) => {
                let file = if paths.len() == 1 {
                    Some(paths[0].clone())
                } else {
                    None
                };
                *window.state::<Session>().pending.lock().unwrap() = file;
                let _ = window.emit("movie-drop", ());
            }
            WindowEvent::Destroyed => {
                window.state::<Session>().active.lock().unwrap().take();
            }
            _ => {}
        })
        .invoke_handler(tauri::generate_handler![choose_video, load_clip, query])
        .run(tauri::generate_context!())
        .expect("Could not run Reflection Studio");
}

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
    imported: Mutex<Option<PathBuf>>,
    active: Mutex<Option<TempDir>>,
}

fn resources() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    let folder = exe.parent()?;
    if !folder.ends_with("MacOS") {
        return None;
    }
    let resources = folder.parent()?.join("Resources");
    resources
        .join("reflection-worker")
        .is_dir()
        .then_some(resources)
}

fn worker() -> Command {
    if let Some(dir) = resources() {
        return Command::new(dir.join("reflection-worker/reflection-worker"));
    }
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
        .arg(dir.join("observe.py"));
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
async fn load_clip(app: tauri::AppHandle, source: String) -> Result<Value, String> {
    // Only accept native drops and picker selections, never a webview-provided path.
    let state = app.state::<Session>();
    let selection = match source.as_str() {
        "import" => state.pending.lock().unwrap().take(),
        "recent" => state.imported.lock().unwrap().clone(),
        "sample" | "robot" => None,
        _ => return Err("Unknown recording.".into()),
    };
    tauri::async_runtime::spawn_blocking(move || {
        let dir = tempfile::tempdir().map_err(|e| e.to_string())?;
        let root = Path::new(env!("CARGO_MANIFEST_DIR")).parent().unwrap();
        let mut cmd = worker();
        let (action, path) = match source.as_str() {
            "sample" => ("sample", dir.path().join("Daybreak.mp4")),
            "robot" => {
                let (folder, engine) = match resources() {
                    Some(r) => (r.join("robot"), r.join("motion")),
                    None => (root.join("local-data/studio"), root.join("kernel/build/motion")),
                };
                if !folder.join("robot.json").is_file() || !engine.is_file() {
                    return Err("Robot demo unavailable. Follow the Robot demo setup in docs/studio.md to prepare the recording and build the motion kernel.".into());
                }
                cmd.arg("--engine").arg(engine);
                ("robot", folder.join("Robot arm.mp4"))
            }
            _ => ("index", selection.ok_or("Drop a single video file or choose Open video.")?),
        };
        let ext = path
            .extension()
            .unwrap_or_default()
            .to_string_lossy()
            .to_lowercase();
        if action != "sample" && (!path.is_file() || !matches!(ext.as_str(), "mp4" | "mov" | "m4v")) {
            return Err("Choose a local MP4, MOV or M4V video.".into());
        }
        let db = dir.path().join("observations.duckdb");
        let bytes = output(cmd.arg(action).arg(db).arg(&path), "")?;
        let mut data: Value = serde_json::from_slice(&bytes).map_err(|e| e.to_string())?;
        data["examples"] =
            serde_json::from_str(include_str!("../presets.json")).map_err(|e| e.to_string())?;
        app.asset_protocol_scope()
            .allow_file(&path)
            .map_err(|e| e.to_string())?;
        data["path"] = Value::from(path.to_string_lossy().to_string());
        if source == "import" {
            *app.state::<Session>().imported.lock().unwrap() = Some(path);
        }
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
        let bytes = output(worker().arg("query").arg(db), &sql)?;
        serde_json::from_slice(&bytes).map_err(|e| e.to_string())
    })
    .await
    .map_err(|e| e.to_string())?
}

fn main() {
    tauri::Builder::default()
        .manage(Session::default())
        .on_window_event(|window, event| match event {
            WindowEvent::DragDrop(DragDropEvent::Enter { .. }) => {
                let _ = window.emit("drag-state", true);
            }
            WindowEvent::DragDrop(DragDropEvent::Leave) => {
                let _ = window.emit("drag-state", false);
            }
            WindowEvent::DragDrop(DragDropEvent::Drop { paths, .. }) => {
                let _ = window.emit("drag-state", false);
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

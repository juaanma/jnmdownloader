use std::io::{BufRead, BufReader, Write};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::Mutex;
use tauri::{Emitter, Manager};

/// The Python engine process; requests go to its stdin, replies come back as "engine" events.
struct Engine {
    child: Mutex<Child>,
    stdin: Mutex<ChildStdin>,
}

fn engine_command(_resources: std::path::PathBuf) -> Command {
    // Dev: run the engine from its venv. Release: the PyInstaller build shipped in resources/engine
    // (with ffmpeg, ffprobe and deno next to it).
    #[cfg(debug_assertions)]
    let mut cmd = {
        let engine = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../engine");
        #[cfg(windows)]
        let python = engine.join(".venv/Scripts/python.exe");
        #[cfg(not(windows))]
        let python = engine.join(".venv/bin/python");
        let mut c = Command::new(python);
        c.args(["-m", "djdl"]).current_dir(engine);
        c
    };
    #[cfg(not(debug_assertions))]
    let mut cmd = Command::new(_resources.join("engine").join(if cfg!(windows) {
        "djdl-engine.exe"
    } else {
        "djdl-engine"
    }));
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW: no black console window
    }
    cmd.env("PYTHONIOENCODING", "utf-8");
    cmd
}

#[tauri::command]
fn engine_send(engine: tauri::State<Engine>, message: String) -> Result<(), String> {
    let mut stdin = engine.stdin.lock().unwrap();
    writeln!(stdin, "{message}")
        .and_then(|_| stdin.flush())
        .map_err(|e| format!("Motor no disponible: {e}"))
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            let mut child = engine_command(app.path().resource_dir()?)
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .spawn()
                .map_err(|e| format!("No se pudo iniciar el motor: {e}"))?;
            let stdout = child.stdout.take().unwrap();
            let stdin = child.stdin.take().unwrap();
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                    if let Ok(msg) = serde_json::from_str::<serde_json::Value>(&line) {
                        let _ = handle.emit("engine", msg);
                    }
                }
                let _ = handle.emit("engine-exit", ());
            });
            app.manage(Engine {
                child: Mutex::new(child),
                stdin: Mutex::new(stdin),
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![engine_send])
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app, event| {
            if let tauri::RunEvent::Exit = event {
                let _ = app.state::<Engine>().child.lock().unwrap().kill();
            }
        });
}

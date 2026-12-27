// Prevents additional console window on Windows in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

const BACKEND_ADDR: &str = "127.0.0.1:8420";
const CREATE_NO_WINDOW: u32 = 0x08000000;

struct BackendHandle(Mutex<Option<Child>>);

fn backend_ready() -> bool {
    TcpStream::connect_timeout(
        &BACKEND_ADDR.parse().unwrap(),
        Duration::from_millis(250),
    )
    .is_ok()
}

fn find_repo_root() -> Option<PathBuf> {
    let mut candidates = Vec::new();
    if let Ok(cwd) = std::env::current_dir() {
        candidates.push(cwd);
    }
    if let Ok(exe) = std::env::current_exe() {
        let mut cur = exe.parent().map(PathBuf::from);
        for _ in 0..5 {
            if let Some(p) = cur {
                candidates.push(p.clone());
                cur = p.parent().map(PathBuf::from);
            }
        }
    }
    candidates
        .into_iter()
        .find(|p| p.join("backend").join("app").join("main.py").exists())
}

fn spawn_backend() -> Option<Child> {
    let root = find_repo_root()?;
    let backend_dir = root.join("backend");
    let venv_win = backend_dir.join(".venv").join("Scripts").join("python.exe");
    let venv_unix = backend_dir.join(".venv").join("bin").join("python");

    let python = if venv_win.exists() {
        venv_win
    } else if venv_unix.exists() {
        venv_unix
    } else {
        PathBuf::from(if cfg!(target_os = "windows") {
            "python"
        } else {
            "python3"
        })
    };

    let mut cmd = Command::new(python);
    cmd.args([
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8420",
    ])
    .current_dir(&backend_dir)
    .stdout(Stdio::null())
    .stderr(Stdio::null());

    #[cfg(target_os = "windows")]
    cmd.creation_flags(CREATE_NO_WINDOW);

    cmd.spawn().ok()
}

fn main() {
    let spawned = if backend_ready() {
        None
    } else {
        let child = spawn_backend();
        let deadline = Instant::now() + Duration::from_secs(15);
        while Instant::now() < deadline && !backend_ready() {
            thread::sleep(Duration::from_millis(250));
        }
        child
    };

    let app = tauri::Builder::default()
        .manage(BackendHandle(Mutex::new(spawned)))
        .build(tauri::generate_context!())
        .expect("error while building LocalMatrix desktop application");

    app.run(|app_handle, event| {
        if let tauri::RunEvent::Exit = event {
            use tauri::Manager;
            if let Some(state) = app_handle.try_state::<BackendHandle>() {
                if let Ok(mut guard) = state.0.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                    }
                }
            }
        }
    });
}

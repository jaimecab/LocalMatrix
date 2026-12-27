// Prevents additional console window on Windows in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{Read, Write};
use std::net::TcpStream;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;
use std::time::{Duration, Instant};
use tauri::Manager;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

const BACKEND_ADDR: &str = "127.0.0.1:8420";
const BACKEND_URL: &str = "http://127.0.0.1:8420";
const CREATE_NO_WINDOW: u32 = 0x08000000;

const SETUP_HTML_DATA_URL: &str = "data:text/html;charset=utf-8,%3C!doctype%20html%3E%3Chtml%3E%3Chead%3E%3Cmeta%20charset='utf-8'%3E%3Ctitle%3ELocalMatrix%20Launcher%20Setup%3C/title%3E%3Cstyle%3Ebody{margin:0;background:%23020617;color:%23e2e8f0;font-family:system-ui,-apple-system,sans-serif;display:flex;align-items:center;justify-content:center;height:100vh}main{max-width:640px;padding:32px;border:1px%20solid%20%23334155;border-radius:16px;background:%230f172a}h1{margin:0%200%208px;font-size:22px;color:%23fbbf24}p{font-size:14px;line-height:1.6;color:%23cbd5e1}pre{background:%23020617;border:1px%20solid%20%231e293b;border-radius:8px;padding:12px;overflow:auto;color:%2334d399;font-size:13px}.tag{display:inline-block;padding:3px%208px;border-radius:99px;font-size:11px;font-weight:600;background:%23451a03;color:%23fde68a;margin-bottom:12px}%3C/style%3E%3C/head%3E%3Cbody%3E%3Cmain%3E%3Cspan%20class='tag'%3EWINDOWS%20DESKTOP%20LAUNCHER%3C/span%3E%3Ch1%3ELocalMatrix%20Backend%20Not%20Found%3C/h1%3E%3Cp%3EThis%20lightweight%20launcher%20requires%20the%20LocalMatrix%20repository%20and%20local%20Python%20environment%20next%20to%20it%20(it%20does%20not%20bundle%20Python%20yet).%3C/p%3E%3Cpre%3Egit%20clone%20https://github.com/jaimecab/LocalMatrix.git%0Acd%20LocalMatrix%0A.%5Cstart.ps1%3C/pre%3E%3Cp%3EOnce%20installed%2C%20place%20this%20executable%20in%20the%20%3Ccode%3ELocalMatrix%3C/code%3E%20folder%20and%20launch%20it%20again.%20Ensure%20Ollama%20is%20installed%20with%20%3Ccode%3Eollama%20pull%20gemma3:4b%3C/code%3E.%3C/p%3E%3C/main%3E%3C/body%3E%3C/html%3E";

struct BackendHandle(Mutex<Option<Child>>);

fn backend_ready() -> bool {
    let addr = match BACKEND_ADDR.parse() {
        Ok(a) => a,
        Err(_) => return false,
    };
    let mut stream = match TcpStream::connect_timeout(&addr, Duration::from_millis(300)) {
        Ok(s) => s,
        Err(_) => return false,
    };
    let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
    let _ = stream.set_write_timeout(Some(Duration::from_millis(500)));
    let req = format!(
        "GET /api/health HTTP/1.1\r\nHost: {}\r\nConnection: close\r\n\r\n",
        BACKEND_ADDR
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut buf = [0u8; 2048];
    let n = match stream.read(&mut buf) {
        Ok(n) if n > 0 => n,
        _ => return false,
    };
    let resp = String::from_utf8_lossy(&buf[..n]);
    (resp.contains("200 OK") || resp.contains("200 ok"))
        && (resp.contains("\"status\":\"ok\"") || resp.contains("\"status\": \"ok\""))
        && resp.contains("\"air_gap_mode\"")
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
        return None;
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

fn kill_child_tree(mut child: Child) {
    #[cfg(target_os = "windows")]
    {
        let pid = child.id().to_string();
        let mut tk = Command::new("taskkill");
        tk.args(["/PID", &pid, "/T", "/F"])
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(CREATE_NO_WINDOW);
        let _ = tk.status();
    }
    let _ = child.kill();
    let _ = child.wait();
}

fn main() {
    let mut ready = backend_ready();
    let spawned = if ready {
        None
    } else {
        match spawn_backend() {
            Some(child) => {
                let deadline = Instant::now() + Duration::from_secs(12);
                while Instant::now() < deadline {
                    if backend_ready() {
                        ready = true;
                        break;
                    }
                    thread::sleep(Duration::from_millis(250));
                }
                if !ready {
                    kill_child_tree(child);
                    None
                } else {
                    Some(child)
                }
            }
            None => None,
        }
    };

    let target_url = if ready { BACKEND_URL } else { SETUP_HTML_DATA_URL };

    let app = tauri::Builder::default()
        .manage(BackendHandle(Mutex::new(spawned)))
        .setup(move |app| {
            if let Some(window) = app.get_webview_window("main") {
                if let Ok(parsed) = target_url.parse() {
                    let _ = window.navigate(parsed);
                }
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building LocalMatrix desktop application");

    app.run(|app_handle, event| {
        if let tauri::RunEvent::Exit = event {
            if let Some(state) = app_handle.try_state::<BackendHandle>() {
                if let Ok(mut guard) = state.0.lock() {
                    if let Some(child) = guard.take() {
                        kill_child_tree(child);
                    }
                }
            }
        }
    });
}
